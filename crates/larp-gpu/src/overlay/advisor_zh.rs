//! Localized performance readouts. Keep the upstream diagnostic calculations and logs unchanged.
use super::advisor::{Cause, Diagnosis, GpuFix, HIGHEST_CAP, VramFix, gb};

pub(super) fn short(d: Diagnosis) -> String {
    match d {
        Diagnosis::Measuring => "采样中".into(),
        Diagnosis::VramFull { usage: Some(u), .. } => format!("显存 {:.1}/{:.1} GB", gb(u.used), gb(u.budget)),
        Diagnosis::VramFull { usage: None, .. } => "显存已满".into(),
        Diagnosis::LowMemory { left, shared } => {
            let kind = if shared { "共享显存" } else { "内存" };
            format!("{kind}余 {:.1} GB", gb(left))
        }
        Diagnosis::CompilingShaders { left } if left > 999_999 => "管线剩余 999k+".into(),
        Diagnosis::CompilingShaders { left } => format!("管线剩余 {left}"),
        Diagnosis::FrameCap { cap } => format!("上限 {cap} FPS"),
        Diagnosis::GpuBound { busy, .. } => format!("GPU 占用 {busy:.0}%"),
        Diagnosis::CpuBound { busy, .. } => format!("CPU（GPU {busy:.0}%）"),
    }
}

pub(super) fn tip(d: Diagnosis) -> Option<&'static str> {
    Some(match d {
        Diagnosis::Measuring => return None,
        Diagnosis::VramFull { fix: VramFix::NeuralRendering, .. } => "关闭神经渲染或降低纹理细节",
        Diagnosis::VramFull { fix: VramFix::RayReconstruction, .. } => "降低纹理细节或关闭光线重建",
        Diagnosis::VramFull { .. } => "降低纹理细节或 DLSS 档位",
        Diagnosis::LowMemory { .. } => "关闭后台程序",
        Diagnosis::CompilingShaders { .. } => "准备完成后自动恢复",
        Diagnosis::FrameCap { cap } if cap >= HIGHEST_CAP => "已达 F10 最高帧率上限",
        Diagnosis::FrameCap { .. } => "在 F10 中提高帧率上限",
        Diagnosis::GpuBound { fix: GpuFix::NeuralRendering, .. } => "关闭神经渲染",
        Diagnosis::GpuBound { fix: GpuFix::FrameGeneration, .. } => "开启帧生成",
        Diagnosis::GpuBound { fix: GpuFix::Resolution, .. } => "降低 DLSS 档位或分辨率",
        Diagnosis::CpuBound { frame_generation: true, .. } => "关闭后台程序，降画质无效",
        Diagnosis::CpuBound { .. } => "开启帧生成，降画质无效",
    })
}

pub(super) fn summary(d: Diagnosis) -> String {
    let value = short(d);
    match tip(d) {
        Some(tip) => format!("{value} · {tip}"),
        None => value,
    }
}

pub(super) fn lines(cause: Cause) -> [String; 3] {
    let memory = "请关闭浏览器和后台程序，或为 Windows 分页文件腾出磁盘空间";
    let (what, fix) = match cause {
        Cause::Vram { usage, fix } => {
            let amount = usage.map_or_else(String::new, |u| format!("（{:.1}/{:.1} GB）", gb(u.used), gb(u.budget)));
            let fix = match fix {
                VramFix::NeuralRendering => "按 F10 关闭神经渲染、降低纹理细节或调低 DLSS 档位",
                VramFix::RayReconstruction => "按 F10 降低纹理细节、关闭光线重建或调低 DLSS 档位",
                VramFix::TextureDetail => "按 F10 降低纹理细节、DLSS 档位或分辨率",
            };
            (format!("显存将满{amount}，可能掉帧、卡顿或出现模糊纹理"), fix)
        }
        Cause::LowCommit { left } => (format!("内存和分页文件仅余 {:.1} GB，可能严重卡顿或崩溃", gb(left)), memory),
        Cause::SharedFull { usage } => (
            format!("共享显存将满（{:.1}/{:.1} GB），可能严重卡顿或崩溃", gb(usage.used), gb(usage.budget)), memory,
        ),
        Cause::Shaders { left } => (
            format!("正在准备渲染管线，剩余 {left} 个，可能短暂卡顿或延迟显示"),
            "队列会自动清空。在启动器中提前准备着色器可减少下次运行时的卡顿",
        ),
    };
    [what, fix.into(), "按 F11 隐藏  |  在 F10 → HDR/特效 → 性能提醒 中关闭".into()]
}

#[cfg(test)]
mod tests {
    use super::*;
    use super::super::{advisor::{ALERT_COLUMNS, SUMMARY_MOST}, text_columns};

    #[test]
    fn translated_diagnoses_fit_the_panels() {
        for d in [
            Diagnosis::Measuring, Diagnosis::CompilingShaders { left: u64::MAX },
            Diagnosis::CpuBound { busy: 100.0, frame_generation: false },
            Diagnosis::VramFull { usage: None, fix: VramFix::RayReconstruction },
            Diagnosis::LowMemory { left: 32 << 30, shared: true },
        ] {
            assert!(text_columns(&short(d)) <= 21);
            assert!(tip(d).is_none_or(|s| text_columns(s) <= 30));
            assert!(usize::from(text_columns(&summary(d))) <= SUMMARY_MOST);
        }
        for cause in [Cause::Shaders { left: u64::MAX }, Cause::LowCommit { left: 0 }] {
            for line in lines(cause) {
                assert!(text_columns(&line) <= ALERT_COLUMNS, "{line}");
            }
        }
    }
}
