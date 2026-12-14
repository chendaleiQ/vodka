//! Match ViceHook's DirectWrite layout and grayscale text. A cache miss
//! renders one character into a private software bitmap, without taking
//! ownership of a game device, a window DC, or the caller's COM apartment.
use super::Glyph;
use std::{ffi::c_void, sync::OnceLock};
use windows::Win32::{
    Foundation::{COLORREF, E_FAIL, E_NOTIMPL},
    Graphics::DirectWrite::*,
};
use windows_core::{BOOL, IUnknown, Interface, Ref, Result, implement, w};
use windows_sys::Win32::Graphics::Gdi::{
    BITMAP, BLACKNESS, GdiFlush, GetCurrentObject, GetObjectW, GetPixel, OBJ_BITMAP, PatBlt,
};

struct DirectWrite {
    factory: IDWriteFactory,
    interop: IDWriteGdiInterop,
    params: IDWriteRenderingParams,
}

impl DirectWrite {
    fn new() -> Result<Self> {
        // SAFETY: DirectWrite's shared factory and immutable rendering
        // parameters can be used concurrently by the F9 and F10 threads.
        unsafe {
            let factory: IDWriteFactory = DWriteCreateFactory(DWRITE_FACTORY_TYPE_SHARED)?;
            Ok(Self {
                interop: factory.GetGdiInterop()?,
                params: factory.CreateRenderingParams()?,
                factory,
            })
        }
    }
}

#[implement(IDWriteTextRenderer)]
struct Renderer {
    target: IDWriteBitmapRenderTarget1,
    params: IDWriteRenderingParams,
}

impl IDWritePixelSnapping_Impl for Renderer_Impl {
    fn IsPixelSnappingDisabled(&self, _: *const c_void) -> Result<BOOL> {
        Ok(false.into())
    }

    fn GetCurrentTransform(&self, _: *const c_void, transform: *mut DWRITE_MATRIX) -> Result<()> {
        // SAFETY: DirectWrite passes an output slot for the current matrix.
        unsafe {
            transform.write(DWRITE_MATRIX {
                m11: 1.0,
                m22: 1.0,
                ..Default::default()
            })
        };
        Ok(())
    }

    fn GetPixelsPerDip(&self, _: *const c_void) -> Result<f32> {
        Ok(1.0)
    }
}

impl IDWriteTextRenderer_Impl for Renderer_Impl {
    fn DrawGlyphRun(
        &self,
        _: *const c_void,
        x: f32,
        y: f32,
        mode: DWRITE_MEASURING_MODE,
        run: *const DWRITE_GLYPH_RUN,
        _: *const DWRITE_GLYPH_RUN_DESCRIPTION,
        _: Ref<IUnknown>,
    ) -> Result<()> {
        // SAFETY: the layout owns the run and glyph indices for the duration
        // of this callback. Index zero is .notdef: prefer bundled Noto then.
        unsafe {
            let run = &*run;
            if run.glyphCount == 0 || run.glyphIndices.is_null() || *run.glyphIndices == 0 {
                return Err(E_FAIL.into());
            }
            self.target
                .DrawGlyphRun(x, y, mode, run, &self.params, COLORREF(0xffffff), None)
        }
    }

    // No inline objects, decorations or formatting spans in the glyph cache.
    fn DrawInlineObject(
        &self,
        _: *const c_void,
        _: f32,
        _: f32,
        _: Ref<IDWriteInlineObject>,
        _: BOOL,
        _: BOOL,
        _: Ref<IUnknown>,
    ) -> Result<()> {
        Err(E_NOTIMPL.into())
    }

    fn DrawUnderline(
        &self,
        _: *const c_void,
        _: f32,
        _: f32,
        _: *const DWRITE_UNDERLINE,
        _: Ref<IUnknown>,
    ) -> Result<()> {
        Err(E_NOTIMPL.into())
    }

    fn DrawStrikethrough(
        &self,
        _: *const c_void,
        _: f32,
        _: f32,
        _: *const DWRITE_STRIKETHROUGH,
        _: Ref<IUnknown>,
    ) -> Result<()> {
        Err(E_NOTIMPL.into())
    }
}

pub(super) fn render(ch: char, size: usize) -> Option<Glyph> {
    static DW: OnceLock<Option<DirectWrite>> = OnceLock::new();
    let dw = DW.get_or_init(|| DirectWrite::new().ok()).as_ref()?;
    let em = size as f32;
    let side = 2 * size;
    let pad = size / 2;
    // SAFETY: layout input is live for the call. All DIB handles and pixels
    // are borrowed from a private target that stays alive until after copying.
    unsafe {
        let format = dw
            .factory
            .CreateTextFormat(
                w!("Segoe UI"),
                None,
                DWRITE_FONT_WEIGHT_SEMI_BOLD,
                DWRITE_FONT_STYLE_NORMAL,
                DWRITE_FONT_STRETCH_NORMAL,
                em,
                w!("en-us"),
            )
            .ok()?;
        format.SetWordWrapping(DWRITE_WORD_WRAPPING_NO_WRAP).ok()?;
        let layout = dw
            .factory
            .CreateTextLayout(
                ch.encode_utf16(&mut [0; 2]),
                &format,
                side as f32,
                side as f32,
            )
            .ok()?;
        let mut metrics = DWRITE_TEXT_METRICS::default();
        layout.GetMetrics(&mut metrics).ok()?;
        let advance = metrics.widthIncludingTrailingWhitespace;
        if !(0.0..=em * 1.5).contains(&advance) || advance == 0.0 {
            return None;
        }
        if ch == ' ' {
            return Some(Glyph {
                advance,
                width: 1,
                mask: Vec::new(),
                left: 0,
                top: 0,
            });
        }
        let mut line = [DWRITE_LINE_METRICS::default()];
        let mut lines = 0;
        layout.GetLineMetrics(Some(&mut line), &mut lines).ok()?;
        let target: IDWriteBitmapRenderTarget1 = dw
            .interop
            .CreateBitmapRenderTarget(None, side as u32, side as u32)
            .ok()?
            .cast()
            .ok()?;
        target.SetPixelsPerDip(1.0).ok()?;
        target
            .SetTextAntialiasMode(DWRITE_TEXT_ANTIALIAS_MODE_GRAYSCALE)
            .ok()?;
        let dc = target.GetMemoryDC().0;
        if dc.is_null()
            || PatBlt(dc, 0, 0, side as i32, side as i32, BLACKNESS) == 0
            || GdiFlush() == 0
        {
            return None;
        }
        let renderer: IDWriteTextRenderer = Renderer {
            target: target.clone(),
            params: dw.params.clone(),
        }
        .into();
        // Anchor all fallback fonts to the same Segoe UI cap-height centre.
        let baseline = em + (em * 0.35).round();
        layout
            .Draw(None, &renderer, pad as f32, baseline - line[0].baseline)
            .ok()?;
        let mut bm = BITMAP::default();
        let len = size_of::<BITMAP>() as i32;
        if GetObjectW(
            GetCurrentObject(dc, OBJ_BITMAP as u32),
            len,
            (&raw mut bm).cast(),
        ) != len
        {
            return None;
        }
        if bm.bmBits.is_null()
            || bm.bmBitsPixel != 32
            || bm.bmPlanes != 1
            || bm.bmWidth != side as i32
            || bm.bmHeight != side as i32
            || bm.bmWidthBytes != (side * 4) as i32
        {
            return None;
        }
        let pixels = std::slice::from_raw_parts(bm.bmBits.cast::<u8>(), side * side * 4);
        // GetObject can report a positive height even for top-down DIBs.
        // Check one asymmetric pixel in logical DC coordinates, then copy
        // only rows containing ink. A symmetric mask needs no orientation.
        let mut mask: Vec<u8> = pixels.iter().step_by(4).copied().collect();
        if let Some(i) =
            (0..mask.len() / 2).find(|i| mask[*i] != mask[(side - 1 - i / side) * side + i % side])
        {
            let color = GetPixel(dc, (i % side) as i32, (i / side) as i32);
            if color == u32::MAX {
                return None;
            }
            if (color >> 16) as u8 != mask[i] {
                for y in 0..side / 2 {
                    let (upper, lower) = mask.split_at_mut((side - 1 - y) * side);
                    upper[y * side..(y + 1) * side].swap_with_slice(&mut lower[..side]);
                }
            }
        }
        let first = mask.iter().position(|&a| a != 0)? / side;
        let last = mask.iter().rposition(|&a| a != 0)? / side;
        Some(Glyph {
            advance,
            width: side,
            mask: mask[first * side..(last + 1) * side].to_vec(),
            left: -(pad as i32),
            top: first as i32 - size as i32,
        })
    }
}
