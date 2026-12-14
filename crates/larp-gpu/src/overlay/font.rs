//! Archivo coverage masks baked from the launcher's web fonts by bake_font.py.
//! SIL Open Font License 1.1, see launcher/src/fonts/OFL.txt. Cache only the
//! glyph sizes we actually use, including the fractional DPI steps of F9.
use super::Picture;
use std::sync::OnceLock;

const ATLAS: &[u8] = include_bytes!("archivo.bin");
const ASCII: usize = 95;
const LOGO: usize = 2 * ASCII;
const COUNT: usize = LOGO + 1;
const MAX_SIZE: usize = 144; // 36px display face at the maximum HUD scale.

struct Glyph {
    advance: f32,
    width: usize,
    mask: Vec<u8>,
}

fn glyph(index: usize, size: usize) -> &'static Glyph {
    static SIZES: [OnceLock<Vec<OnceLock<Glyph>>>; MAX_SIZE + 1] =
        [const { OnceLock::new() }; MAX_SIZE + 1];
    let size = size.clamp(1, MAX_SIZE);
    let cache = SIZES[size].get_or_init(|| (0..COUNT).map(|_| OnceLock::new()).collect());
    cache[index].get_or_init(|| {
        let record = &ATLAS[index * 6..];
        let offset = u32::from_le_bytes(record[..4].try_into().unwrap()) as usize;
        let advance = f32::from(u16::from_le_bytes([record[4], record[5]])) / 16.0;
        let source = &ATLAS[COUNT * 6 + offset..];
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
        }
    })
}

#[derive(Clone, Copy)]
pub(super) enum Face {
    Body,
    Bold,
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
            .map(move |c| {
                let c = if (' '..='~').contains(&c) { c } else { '?' };
                let i = c as usize - 32;
                glyph(
                    match self.0 {
                        Face::Body => i,
                        Face::Bold => i + ASCII,
                        Face::Logo => LOGO,
                    },
                    self.1 as usize,
                )
            })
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
            let x = (pen - self.1 as f32 / 16.0).round() as i32;
            let y = mid as i32 - (g.mask.len() / g.width / 2) as i32;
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
