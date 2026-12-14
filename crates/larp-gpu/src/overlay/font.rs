//! Use the launcher's Windows UI fonts. The VODKA wordmark and offline
//! fallbacks use the bundled Archivo and Noto Sans SC coverage masks.
#[cfg(windows)]
#[path = "native_font.rs"]
mod native_font;
use super::Picture;
use std::sync::OnceLock;

const ATLAS: &[u8] = include_bytes!("archivo.bin");
const ASCII: usize = 95;
const LOGO: usize = 2 * ASCII;
const COUNT: usize = LOGO + 1;
const CHINESE: &[u8] = include_bytes!("chinese.bin");
const CJK_COUNT: usize = CHINESE.len() / (4 + 36 * 36);
const MAX_SIZE: usize = 96; // 24px heading at the maximum HUD scale.

struct Glyph {
    advance: f32,
    width: usize,
    mask: Vec<u8>,
    left: i32,
    top: i32,
}

fn chinese_index(ch: char) -> Option<usize> {
    static CODES: OnceLock<Vec<u32>> = OnceLock::new();
    let codes = CODES.get_or_init(|| {
        CHINESE[..CJK_COUNT * 4]
            .chunks_exact(4)
            .map(|b| u32::from_le_bytes(b.try_into().unwrap()))
            .collect()
    });
    codes.binary_search(&(ch as u32)).ok()
}

fn glyph(ch: char, face: Face, size: usize) -> &'static Glyph {
    static SIZES: [OnceLock<Vec<OnceLock<Glyph>>>; MAX_SIZE + 1] =
        [const { OnceLock::new() }; MAX_SIZE + 1];
    let size = size.clamp(1, MAX_SIZE);
    let (ch, index) = if matches!(face, Face::Logo) {
        (ch, LOGO)
    } else if let Some(i) = (!ch.is_ascii()).then(|| chinese_index(ch)).flatten() {
        (ch, COUNT + i)
    } else {
        let ch = if (' '..='~').contains(&ch) { ch } else { '?' };
        (ch, ch as usize - 32)
    };
    let cache = SIZES[size].get_or_init(|| {
        (0..COUNT + CJK_COUNT)
            .map(|_| OnceLock::new())
            .collect()
    });
    cache[index].get_or_init(|| {
        #[cfg(windows)]
        if index != LOGO
            && let Some(rendered) = native_font::render(ch, size)
        {
            return rendered;
        }
        #[cfg(not(windows))]
        let _ = ch;
        let (source, advance) = if index >= COUNT {
            let offset = (index - COUNT) % CJK_COUNT * 36 * 36;
            (&CHINESE[CJK_COUNT * 4 + offset..], 32.0)
        } else {
            let record = &ATLAS[index * 6..];
            let offset = u32::from_le_bytes(record[..4].try_into().unwrap()) as usize;
            let advance = f32::from(u16::from_le_bytes([record[4], record[5]])) / 16.0;
            (&ATLAS[COUNT * 6 + offset..], advance)
        };
        let stride = advance.ceil() as usize + 4;
        let scale = size as f32 / 32.0;
        let width = (stride as f32 * scale).ceil() as usize;
        let height = (36.0 * scale).ceil() as usize;
        let mut mask = Vec::with_capacity(width * height);
        // Area sampling keeps fine strokes in small HUD text.
        for y in 0..height {
            let (t, b) = (y as f32 / scale, (y + 1) as f32 / scale);
            for x in 0..width {
                let (l, r) = (x as f32 / scale, (x + 1) as f32 / scale);
                let mut cover = 0.0;
                for sy in t as usize..36.min(b.ceil() as usize) {
                    let h = b.min(sy as f32 + 1.0) - t.max(sy as f32);
                    for sx in l as usize..stride.min(r.ceil() as usize) {
                        let w = r.min(sx as f32 + 1.0) - l.max(sx as f32);
                        cover += f32::from(source[sy * stride + sx]) * w * h;
                    }
                }
                mask.push((cover * scale * scale).round() as u8);
            }
        }
        Glyph {
            advance: advance * scale,
            width,
            mask,
            left: -(size as f32 / 16.0).round() as i32,
            top: -(height as i32 / 2),
        }
    })
}

#[derive(Clone, Copy)]
pub(super) enum Face {
    Body,
    Logo,
}

#[derive(Clone, Copy)]
pub(super) enum Align {
    Left,
    Right,
    Center,
}

#[derive(Clone, Copy)]
pub(super) struct Font(pub Face, pub u32);

impl Font {
    fn letters(self, text: &str) -> impl Iterator<Item = &'static Glyph> + '_ {
        text.chars()
            .take(if matches!(self.0, Face::Logo) {
                1
            } else {
                usize::MAX
            })
            .map(move |c| glyph(c, self.0, self.1 as usize))
    }

    pub(super) fn width(self, text: &str) -> u32 {
        self.letters(text).map(|g| g.advance).sum::<f32>().round() as u32
    }

    /// Span bounds in physical pixels: left, right, vertical centre.
    pub(super) fn draw(
        self,
        pic: &mut Picture,
        text: &str,
        [left, right, mid]: [u32; 3],
        align: Align,
        ink: [u8; 3],
    ) {
        let width = self.width(text);
        let room = right.saturating_sub(left);
        let spare = room.saturating_sub(width);
        let mut pen = (left
            + match align {
                Align::Left => 0,
                Align::Right => spare,
                Align::Center => spare / 2,
            }) as f32;
        let clipped = width > room;
        let end = if clipped {
            right.saturating_sub(self.width("..."))
        } else {
            right
        };
        let letters = self.letters(text).scan(0.0f32, |total, g| {
            *total += g.advance;
            (total.round() as u32 <= end.saturating_sub(left)).then_some(g)
        });
        for g in letters.chain(self.letters(if clipped { "..." } else { "" })) {
            let x = pen.round() as i32 + g.left;
            let y = mid as i32 + g.top;
            for (j, row) in g.mask.chunks_exact(g.width).enumerate() {
                let py = (y + j as i32) as u32;
                if py >= pic.height {
                    continue;
                }
                for (i, &alpha) in row.iter().enumerate() {
                    let px = (x + i as i32) as u32;
                    if alpha == 0 || px < left || px >= right.min(pic.width) {
                        continue;
                    }
                    let dst = &mut pic.pixels[(py * pic.width + px) as usize];
                    let a = u16::from(alpha);
                    for k in 0..3 {
                        dst[k] = ((u16::from(ink[k]) * a + u16::from(dst[k]) * (255 - a) + 127)
                            / 255) as u8;
                    }
                }
            }
            pen += g.advance;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn chinese_labels_have_distinct_ink_and_stable_metrics() {
        for ch in "设置画面性能".chars() {
            assert!(chinese_index(ch).is_some());
            let g = glyph(ch, Face::Body, 16);
            assert_ne!(g.mask, glyph('?', Face::Body, 16).mask);
            assert!(g.mask.iter().any(|&a| a != 0));
            assert!((12.0..=20.0).contains(&g.advance));
        }
        assert_ne!(
            glyph('设', Face::Body, 16).mask,
            glyph('置', Face::Body, 16).mask
        );
    }

    #[cfg(windows)]
    #[test]
    fn windows_ui_font_produces_visible_grayscale_ink() {
        for size in [9, 14, 16, 24, 32] {
            let g = native_font::render('A', size).unwrap();
            assert!(g.mask.iter().any(|&a| a > 0 && a < 255));
            let space = native_font::render(' ', size).unwrap();
            assert!(space.advance > 0.0 && space.advance < g.advance);
            assert!(space.mask.is_empty());

            // The crossbar of a T must be at the top regardless of DIB
            // orientation, with its cap height centred on the logical row.
            let t = native_font::render('T', size).unwrap();
            let rows = t.mask.len() / t.width;
            let ink = |y| t.mask[y * t.width..(y + 1) * t.width].iter().map(|&v| u32::from(v)).sum::<u32>();
            assert!(ink(0).max(ink(1)) > ink(rows - 2).max(ink(rows - 1)));
            assert!((t.top + rows as i32 / 2).abs() <= 2);
        }
    }
}
