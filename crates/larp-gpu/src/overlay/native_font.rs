//! The default VODKA UI uses the same Windows font stack as the launcher and
//! ViceHook. Query grayscale coverage only on a glyph cache miss. No font is
//! installed and no GDI objects are shared between the HUD and game threads.
use super::Glyph;
use std::ptr::null_mut;
use windows_sys::{Win32::Graphics::Gdi::*, core::w};

pub(super) fn render(ch: char, size: usize, bold: bool) -> Option<Glyph> {
    let code = u16::try_from(ch as u32).ok()?;
    let family = if ch.is_ascii() {
        w!("Segoe UI")
    } else {
        w!("Microsoft YaHei UI")
    };
    let weight = if bold { FW_BOLD } else { FW_SEMIBOLD };
    // SAFETY: the DC and font are local, never borrowed past this call. The
    // original font is selected again before destroying either object.
    unsafe {
        let dc = CreateCompatibleDC(null_mut());
        if dc.is_null() {
            return None;
        }
        let face = CreateFontW(
            -(size as i32),
            0,
            0,
            0,
            weight as i32,
            0,
            0,
            0,
            DEFAULT_CHARSET.into(),
            OUT_TT_PRECIS.into(),
            CLIP_DEFAULT_PRECIS.into(),
            ANTIALIASED_QUALITY.into(),
            DEFAULT_PITCH.into(),
            family,
        );
        if face.is_null() {
            DeleteDC(dc);
            return None;
        }
        let old = SelectObject(dc, face);
        let result = if old.is_null() {
            None
        } else {
            let glyph = read(dc, code, size);
            SelectObject(dc, old);
            glyph
        };
        DeleteObject(face);
        DeleteDC(dc);
        result
    }
}

unsafe fn read(dc: HDC, code: u16, size: usize) -> Option<Glyph> {
    let mut index = 0;
    let identity = FIXED { value: 1, fract: 0 };
    let transform = MAT2 {
        eM11: identity,
        eM22: identity,
        ..Default::default()
    };
    let mut metrics = GLYPHMETRICS::default();
    let mode = GGO_GRAY8_BITMAP | GGO_GLYPH_INDEX;
    // SAFETY: one UTF-16 code unit and one output index. Query the size
    // first, reject missing glyphs, then give GDI exactly that many bytes.
    unsafe {
        if GetGlyphIndicesW(dc, &code, 1, &mut index, GGI_MARK_NONEXISTING_GLYPHS) != 1
            || index == 0xffff
        {
            return None;
        }
        let len = GetGlyphOutlineW(
            dc,
            index.into(),
            mode,
            &mut metrics,
            0,
            null_mut(),
            &transform,
        );
        if len > 256 * 1024 || metrics.gmCellIncX <= 0 || (len == 0 && code != 32) {
            return None;
        }
        let mut mask = vec![0u8; len as usize];
        if len > 0
            && GetGlyphOutlineW(
                dc,
                index.into(),
                mode,
                &mut metrics,
                len,
                mask.as_mut_ptr().cast(),
                &transform,
            ) != len
        {
            return None;
        }
        for alpha in &mut mask {
            *alpha = alpha.saturating_mul(4);
        }
        // DWORD-aligned rows. Strip padding so it can never draw as ink.
        let width = (metrics.gmBlackBoxX as usize).max(1);
        let stride = width.next_multiple_of(4);
        if mask.len() != stride * metrics.gmBlackBoxY as usize {
            return None;
        }
        if stride != width {
            for y in 0..metrics.gmBlackBoxY as usize {
                mask.copy_within(y * stride..y * stride + width, y * width);
            }
            mask.truncate(width * metrics.gmBlackBoxY as usize);
        }
        Some(Glyph {
            advance: f32::from(metrics.gmCellIncX),
            width,
            mask,
            left: metrics.gmptGlyphOrigin.x,
            top: (size as f32 * 0.35).round() as i32 - metrics.gmptGlyphOrigin.y,
        })
    }
}
