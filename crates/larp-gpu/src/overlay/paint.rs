//! Host-side version of launcher/src/shell.css. Keep the outside rectangular:
//! the D3D12 copy path replaces opaque pixels and cannot blend with the game.
use super::font::{Align::*, Face::*, Font};
use super::{
    Band, CELL_W, Look, Panel, Picture, Tone, blend, palette, row_height, size, tone, top,
};

type Rgb = [u8; 3];

impl Picture {
    /// Half-open pixel bounds. Round only the inner surfaces.
    fn rect(&mut self, [l, t, r, b]: [u32; 4], radius: u32, ink: Rgb) {
        let r = r.min(self.width);
        let b = b.min(self.height);
        if l >= r || t >= b {
            return;
        }
        let radius = radius.min((r - l) / 2).min((b - t) / 2);
        for y in t..b {
            let dy = radius.saturating_sub((y - t).min(b - y - 1));
            let inset = if dy == 0 {
                0
            } else {
                let d = dy as f32 - 0.5;
                radius - ((radius * radius) as f32 - d * d).sqrt().round() as u32
            };
            let start = y * self.width;
            self.pixels[(start + l + inset) as usize..(start + r - inset) as usize].fill(ink);
        }
    }
}

pub(super) fn raster(panel: &Panel, look: Look) -> Picture {
    let p = palette();
    let px = |n| look.px(n);
    let (w, h) = size(panel, &look);
    let (width, height) = (px(w).max(1), px(h).max(1));
    let one = px(1).max(1);
    let mut pic = Picture {
        width,
        height,
        pixels: vec![p.bg; (width * height) as usize],
    };
    let line = blend(p.page(), p.fg, 0.09);
    let (left, right) = (px(look.margin), px(w - look.margin));
    let edge = |col: u16| px(look.margin + u32::from(col) * CELL_W);
    let body = Font(Body, px(16));
    let small = Font(Body, px(14));
    let title = Font(Body, px(24));
    let menu = panel.rows.first().is_some_and(|r| r.band == Band::Title);
    let mut y = top(panel, &look);
    pic.rect([one, one, width - one, height - one], 0, p.page());
    for row in &panel.rows {
        let rh = row_height(&row.band, &look);
        let (t, b) = (px(y), px(y + rh));
        let mid = (t + b) / 2;
        let spans = &row.spans;
        match &row.band {
            Band::Title => {
                pic.rect([0, 0, width, b], 0, p.bg);
                Font(Logo, px(30)).draw(&mut pic, "VODKA", [left, edge(13), mid], Left, p.fg);
                pic.rect(
                    [edge(13), t + px(16), edge(13) + one, b - px(16)],
                    0,
                    p.border_strong,
                );
                if let Some(name) = spans.first() {
                    title.draw(
                        &mut pic,
                        &name.text,
                        [edge(15), edge(40), mid],
                        Left,
                        p.fg,
                    );
                }
                for tab in spans.iter().skip(1) {
                    let l = edge(tab.column);
                    let r = edge(tab.column + 9);
                    let active = tab.tone == Tone::Value;
                    if active {
                        // Same text-width underline as the launcher's settings tabs.
                        let mark = body.width(&tab.text).min(r - l);
                        let start = l + (r - l - mark) / 2;
                        pic.rect([start, b - px(5), start + mark, b - px(2)], one, p.accent);
                    }
                    body.draw(
                        &mut pic,
                        &tab.text,
                        [l, r, mid],
                        Center,
                        if active { p.fg } else { p.fg_muted },
                    );
                }
            }
            Band::Hints => {
                let mid = (t + height) / 2;
                pic.rect([0, t, width, height], 0, p.bg);
                let total = spans.chunks_exact(2).map(|pair| {
                    small.width(&pair[0].text) + small.width(&pair[1].text) + px(23)
                }).sum::<u32>();
                let gaps = (spans.len() as u32 / 2).saturating_sub(1).max(1);
                let gap = ((right - left).saturating_sub(total) / gaps).min(px(32));
                let mut x = left;
                for pair in spans.chunks_exact(2) {
                    let key = &pair[0].text;
                    let action = &pair[1].text;
                    let end = x + small.width(key) + px(16);
                    pic.rect([x, mid - px(12), end, mid + px(12)], px(8), p.surface_hover);
                    small.draw(&mut pic, key, [x, end, mid], Center, p.fg);
                    let next = end + px(7);
                    small.draw(&mut pic, action, [next, right, mid], Left, p.fg_muted);
                    x = next + small.width(action) + gap;
                }
            }
            Band::Setting { selected, .. } | Band::Slider { selected, .. } => {
                if *selected {
                    pic.rect([left, t, right, b], px(8), p.selected_band());
                    pic.rect([left, t + px(6), left + px(3), b - px(6)], px(2), p.accent);
                } else if !spans.is_empty() {
                    pic.rect([edge(2), b - one, right - px(16), b], 0, line);
                }
                if let [name, value, when] = spans.as_slice() {
                    let editing = matches!(row.band, Band::Setting { editing: true, .. });
                    let (l, r) = (edge(value.column), edge(when.column - 3));
                    body.draw(
                        &mut pic,
                        &name.text,
                        [edge(name.column), l - px(10), mid],
                        Left,
                        p.fg,
                    );
                    let (bg, fg) = if editing {
                        (p.accent, p.accent_fg)
                    } else if value.tone == Tone::Fixed {
                        (p.surface, p.warn)
                    } else if *selected {
                        (p.surface_hover, p.fg)
                    } else {
                        (p.surface, p.fg)
                    };
                    if let Band::Setting {
                        toggle: Some(on), ..
                    } = row.band
                    {
                        // The switch, option box and slider share the same
                        // right edge. Derive the thumb from the scaled track
                        // so the three margins stay identical at any DPI.
                        let (width, height, inset) = (px(42), px(24), px(3));
                        let top = (t + b - height) / 2;
                        let track = [r - width, top, r, top + height];
                        let radius = height / 2;
                        if on {
                            pic.rect(track, radius, p.accent);
                        } else {
                            pic.rect(track, radius, blend(p.surface_hover, p.fg, 0.18));
                            pic.rect(
                                [track[0] + one, top + one, r - one, track[3] - one],
                                radius - one,
                                p.surface_hover,
                            );
                        }
                        let diameter = height - 2 * inset;
                        let x = if on { r - inset - diameter } else { track[0] + inset };
                        pic.rect(
                            [x, top + inset, x + diameter, track[3] - inset],
                            diameter / 2,
                            if on { p.accent_fg } else { p.fg_muted },
                        );
                        small.draw(
                            &mut pic,
                            &value.text,
                            [l, track[0] - px(12), mid],
                            Right,
                            if editing { p.accent } else { p.fg_muted },
                        );
                    } else {
                        pic.rect([l, t + px(3), r, b - px(3)], px(8), bg);
                        body.draw(
                            &mut pic,
                            &value.text,
                            [l + px(12), r - px(12), mid],
                            Left,
                            fg,
                        );
                    }
                    let ink = tone(when.tone);
                    let x = edge(when.column);
                    pic.rect([x, mid - px(3), x + px(6), mid + px(3)], px(3), ink);
                    small.draw(&mut pic, &when.text, [x + px(14), right, mid], Left, ink);
                }
                if let Band::Slider {
                    start, end, mark, ..
                } = row.band
                {
                    let (l, r) = (edge(start), edge(end));
                    let knob = px(7).min((r - l) / 2);
                    let travel = r - l - 2 * knob;
                    let x = l + knob + (u64::from(travel) * u64::from(mark) / u64::from(u16::MAX)) as u32;
                    pic.rect([l, mid - px(2), r, mid + px(2)], px(2), p.border_strong);
                    pic.rect([l, mid - px(2), x, mid + px(2)], px(2), p.accent);
                    pic.rect([x - knob, mid - knob, x + knob, mid + knob], knob, p.fg);
                    if let [name, value, reset, status] = spans.as_slice() {
                        body.draw(
                            &mut pic,
                            &name.text,
                            [edge(name.column), edge(value.column), mid],
                            Left,
                            p.fg,
                        );
                        body.draw(
                            &mut pic,
                            &value.text,
                            [edge(value.column), l - px(20), mid],
                            Right,
                            p.accent,
                        );
                        let (a, z) = (
                            edge(reset.column),
                            edge(reset.column + super::text_columns(&reset.text)),
                        );
                        pic.rect([a, t + px(3), z, b - px(3)], px(8), p.surface_hover);
                        small.draw(
                            &mut pic,
                            reset.text.trim_matches(['[', ']']),
                            [a, z, mid],
                            Center,
                            tone(reset.tone),
                        );
                        small.draw(
                            &mut pic,
                            &status.text,
                            [edge(status.column), right, mid],
                            Left,
                            tone(status.tone),
                        );
                    }
                }
            }
            Band::Rule => pic.rect([left, mid, right, mid + one], 0, line),
            Band::Head => {
                let mid = mid - px(4);
                let b = b - px(8);
                pic.rect(
                    [left - px(4), t - px(4), right + px(4), b + px(2)],
                    px(8),
                    p.selected_band(),
                );
                pic.rect(
                    [left - px(4), t + px(3), left - px(1), b - px(5)],
                    px(1),
                    p.accent,
                );
                let mut x = left + px(10);
                for (i, span) in spans.iter().enumerate() {
                    let rate = i == 0;
                    let time = i > 0 && i + 1 == spans.len() && span.tone == Tone::Value;
                    let font = if rate { title } else { body };
                    let ink = if time { p.fg } else { tone(span.tone) };
                    font.draw(
                        &mut pic,
                        &span.text,
                        [x, right - px(8), mid],
                        if time { Right } else { Left },
                        ink,
                    );
                    x += font.width(&span.text) + px(8);
                }
            }
            Band::Progress => {
                if let [name, count] = spans.as_slice() {
                    let x = right
                        .saturating_sub(body.width(&count.text) + px(22))
                        .max(left);
                    title.draw(&mut pic, &name.text, [left, x, mid], Left, p.fg);
                    pic.rect([x, t + px(6), right, b - px(6)], px(8), p.selected_band());
                    body.draw(&mut pic, &count.text, [x, right, mid], Center, p.accent);
                }
            }
            Band::Plain => {
                for (i, span) in spans.iter().enumerate() {
                    let last = i > 0 && i + 1 == spans.len();
                    let font = if menu && !last { small } else { body };
                    let mut x = if last { left } else { edge(span.column) };
                    let end = spans.get(i + 1).map_or(right, |next| {
                        right.saturating_sub(body.width(&next.text) + px(8))
                    });
                    // A swatch keeps the pool/graph association without
                    // using bright graph colours as text on light themes.
                    let ink = match span.tone {
                        Tone::Value if last => p.fg,
                        Tone::Rgb(colour) if !last => {
                            pic.rect([x, mid - px(4), x + px(8), mid + px(4)], px(2), colour);
                            x += px(14);
                            p.fg_muted
                        }
                        other => tone(other),
                    };
                    font.draw(
                        &mut pic,
                        &span.text,
                        [x, end, mid],
                        if last { Right } else { Left },
                        ink,
                    );
                }
            }
            Band::Bars(bars) => {
                let base = y + rh - 1;
                pic.rect([left, px(base), right, b], 0, p.border);
                let shown = bars.len().min(((w - 2 * look.margin) / 3) as usize);
                let mut x = w - look.margin - shown as u32 * 3;
                for &(tall, ink) in &bars[bars.len() - shown..] {
                    let bar = (u32::from(tall) * (rh - 2) / 255).max(u32::from(tall > 0));
                    pic.rect([px(x), px(base - bar), px(x + 2), px(base)], 0, tone(ink));
                    x += 3;
                }
            }
            Band::Meter { parts, mark, thick } => {
                let a = px(y + 1);
                let z = px(y + 1 + u32::from(*thick)).max(a + 1);
                let radius = if *thick > 4 { px(4) } else { 0 };
                pic.rect([left, a, right, z], radius, p.border_strong);
                let along =
                    |at: u64| left + (at * u64::from(right - left) / u64::from(u16::MAX)) as u32;
                let mut at = 0;
                for &(len, ink) in parts {
                    let next = (at + u64::from(len)).min(u64::from(u16::MAX));
                    pic.rect([along(at), a, along(next), z], radius, ink);
                    at = next;
                }
                if let Some(mark) = mark {
                    let x = along(u64::from(*mark)).min(right - one);
                    pic.rect([x, t, x + one, b], 0, p.fg);
                }
            }
        }
        y += rh;
    }
    pic
}
