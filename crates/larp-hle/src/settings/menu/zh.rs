//! Simplified Chinese display copy for F10. Keep settings.ini and bindings.ini
//! keys and values in their original form. Labels follow launcher/src/locales/zh-CN.ts.

use super::{ControlRow, mnk};

type Description = (&'static str, &'static str);

pub(super) fn setting(key: &str) -> Option<Description> {
    Some(match key {
        "resolution" => ("分辨率", "设置游戏窗口和渲染输出的尺寸。"),
        "display_mode" => ("窗口模式", "无边框模式（默认）铺满显示器，支持 Direct Flip 和快速 Alt+Tab。窗口化模式使用可移动的标准窗口。游戏内按 Alt+Enter 切换。"),
        "hdr" => ("HDR10", "HDR10 输出（BT.2020 PQ）。需要为显示器启用 Windows HDR，否则自动回退到 SDR。"),
        "hdr_peak_brightness" => ("HDR 峰值亮度", "设置 HDR 画面中最亮的高光，建议与显示器的峰值亮度一致。游戏默认值为 1000 尼特。"),
        "hdr_black_level" => ("HDR 黑位", "调整 HDR 画面中阴影的深浅。数值越低，黑色越深。游戏默认值为 50。"),
        "hdr_brightness" => ("HDR 亮度", "调整 HDR 画面的整体亮度，高光不会超过峰值亮度。游戏默认值为 50。"),
        "hdr_paper_white" => ("HDR 界面亮度", "调整 HDR 下的游戏信息显示（HUD）、游戏菜单和 F9、F10 面板的亮度。默认值为 150 尼特。"),
        "frame_rate" => ("帧率上限", "游戏目标帧率，决定每帧间隔和游戏时钟的最小步长。"),
        "upscaler" => ("超分辨率", "游戏默认使用 TAAU，输出 1920x1080 时以 1280x720 渲染。选择 DLSS、FSR 或 XeSS 可调整渲染比例。"),
        "upscaler_mode" => ("超分辨率模式", "Series S 默认使用质量模式（输出 1920x1080 时以 1280x720 渲染），Series X 默认使用性能模式。Series S 的原生 DLAA 最高支持 2560x1440（实验性）。"),
        "upscaler_sharpening" => ("超分辨率锐化", "设置放大后画面的锐化强度。DLSS 可用 AMD RCAS 或 CAS，FSR 使用内置 RCAS，游戏自带超分辨率不进行此锐化。"),
        "upscaler_sharpener" => ("DLSS 锐化滤镜", "选择可抑制振铃、减少噪点的 AMD RCAS（默认），或增强细节对比度的 AMD CAS。可即时切换。"),
        "ray_reconstruction" => ("光线重建", "用 DLSS 对光线追踪反射和阴影降噪。需要 nvngx_dlssd.dll。游戏的空间滤镜在启动时配置。"),
        "neural_rendering" => ("神经渲染（DLSS 5）", "实验功能。需 RTX 50 和 DLSS、FSR 或 XeSS 超分辨率。请将 NVIDIA 签名的 nvngx_dlssnr.dll 放入 dlss 目录。会降低帧率并占用显存。"),
        "neural_rendering_scale" => ("神经渲染分辨率", "调整模型处理画面的分辨率。调低后可减轻显卡负担，但会减少细节。显示分辨率保持不变。"),
        "frame_generation" => ("帧生成", "每帧插入 1 至 3 帧，需开启 DLSS、FSR 或 XeSS 超分辨率。FSR 为 2x。XeSS 在 NVIDIA 和 AMD 上为 2x，在 Intel Arc 上最高为 4x。"),
        "frame_generator" => ("帧生成技术", "DLSS 需 RTX 40/50 或 MFG-Unlocker。FSR 支持 2x。XeSS 需在 vodka.exe 旁的 xess/ 放入 libxess_fg.dll 和 libxell.dll，重启后生效。"),
        "reflex" => ("NVIDIA Reflex", "使驱动尽量延后每帧的游戏更新，减少输入延迟。「增强」还会使显卡保持最高频率。适用于 NVIDIA 显卡。"),
        "frame_warp" => ("Reflex 2 帧变换", "实验功能，默认关闭。按瞄准方向调整 3D 画面。需 RTX、nvngx_latewarp.dll 和超分辨率。可单用或配合 DLSS 帧生成，不兼容 FSR/XeSS 帧生成。"),
        "texture_detail" => ("纹理细节", "所有距离的流送纹理降低一或两级。每降一级，近处纹理的显存占用约减少四分之三。按 F9 查看显存占用。"),
        "depth_of_field" => ("景深", "实验功能。关闭后不使用景深模糊，画面始终清晰。"),
        "first_person" => ("第一人称视角", "步行和驾驶时使用角色视角，也可按 F7 切换。仅支持游戏版本 1.0.2.1。"),
        "first_person_fov" => ("第一人称视野", "16:9 下的基础水平视野角度。仍可正常变焦。"),
        "vignette" => ("暗角", "实验功能。关闭后画面角落不再变暗，但最终渲染稍慢。"),
        "aim_vignette" => ("瞄准与高速移动暗角", "实验功能，仅支持游戏版本 1.0.2.1。关闭后瞄准或快速移动时没有额外暗角，曝光也不会随之变化。"),
        "dark_edges" => ("屏幕边缘暗化", "实验功能，仅部分生效。关闭后不再暗化屏幕上下及两侧。若出现方块伪影，请重新开启。"),
        "heat_haze" => ("热浪", "实验功能。关闭后跳过热浪扭曲效果，但保留天空和大气效果。"),
        "draw_scale" => ("绘制距离比例", "实时调整物体和草地的细节显示距离。低于 100% 时还会剔除更多小物体，减少 CPU 绘制调用。"),
        "crowd_density" => ("行人密度", "实时调整行人和场景人物的生成密度（0% 至 150%）。调低可减少 CPU 的 AI 和绘制负载。适用于 1.0.2.1。"),
        "traffic_density" => ("车流密度", "实时调整行驶中和停放车辆的生成密度（0% 至 150%）。调低可减少 CPU 的模拟和绘制负载。适用于 1.0.2.1。"),
        "scaling_mode" => ("游戏渲染比例", "游戏自身渲染尺寸与输出尺寸的比例。启用 DLSS 或 FSR 后，改用所选超分辨率模式的渲染比例。"),
        "taa" => ("时域抗锯齿", "游戏自带时域抗锯齿。0 为关闭，大于 0 为开启，游戏默认值为 1。"),
        "motion_blur" => ("动态模糊", "设置游戏自带的动态模糊。"),
        "motion_blur_limit" => ("动态模糊上限", "限制模糊轨迹的最大长度，游戏默认值为 16。"),
        "motion_blur_scale" => ("动态模糊强度", "乘在模糊轨迹长度上的系数，游戏默认值为 1。"),
        "gamma" => (
            "伽马",
            "调整画面的伽马。游戏默认设置为 15，对应伽马 2.4（设置值 × 0.0533 + 1.6）。",
        ),
        "sync_interval" => (
            "垂直同步间隔",
            "画面刷新间隔。仅当帧率上限为 0 时决定帧率。",
        ),
        "panel_scale" => (
            "性能监控面板大小",
            "调整 F9 性能监控面板和文字的大小。超过屏幕范围时会自动缩小。",
        ),
        "perf_alerts" => (
            "性能提醒",
            "自动模式仅在显存、内存或渲染管线排队影响帧率时提醒，按 F11 隐藏。选择「始终显示」可在屏幕顶部查看性能瓶颈，选择「关闭」可停用提醒。",
        ),
        "left_stick_sensitivity" => (
            "左摇杆灵敏度",
            "仅适用于手柄。低于 100% 时，即使摇杆打满，移动和转向也会变慢。",
        ),
        "left_stick_curve" => (
            "左摇杆响应曲线",
            "仅适用于手柄。平方曲线让摇杆小范围移动时的反应更柔和，打满时的效果不变。",
        ),
        "right_stick_sensitivity" => (
            "右摇杆灵敏度",
            "仅适用于手柄。低于 100% 时，即使摇杆打满，镜头转动也会变慢。",
        ),
        "right_stick_curve" => (
            "右摇杆响应曲线",
            "仅适用于手柄。平方曲线让摇杆小范围移动时的反应更柔和，打满时的效果不变。",
        ),
        "desired_fps" => (
            "目标帧率",
            "游戏与帧率上限一同保存的另一个帧率值，尚未发现读取此值的代码。",
        ),
        "directional_shadow_quality" => ("阳光阴影质量", "调整太阳光产生的阴影质量。"),
        "global_illumination_quality" => ("全局光照质量", "调整全局光照质量。"),
        "graphics_quality_preset" => ("画质预设", "游戏的图形预设编号，尚未发现读取此值的代码。"),
        "lighting_quality" => ("光照质量", "调整光照质量。"),
        "local_shadow_quality" => ("局部阴影质量", "调整局部光源的阴影质量。"),
        "mirror_quality" => ("镜子画质", "调整镜面反射质量。"),
        "particle_quality" => ("粒子质量", "调整粒子效果质量。"),
        "reflection_quality" => ("反射质量", "调整反射质量。"),
        "subsurface_scatter_quality" => ("次表面散射", "调整皮肤等材质的次表面散射质量。"),
        "tessellation" => ("曲面细分", "调整曲面细分级别。"),
        "texture_quality" => ("纹理质量", "纹理质量，尚未发现读取此值的代码。"),
        "volumetrics_quality" => ("体积效果质量", "调整雾和光束等体积效果的质量。"),
        "water_quality" => ("水体质量", "调整水面质量。"),
        "async_compute_enabled" => ("异步计算", "允许游戏在异步计算队列上运行任务。"),
        "alpha_transmission" => ("薄面透光", "调整树叶、布料等薄表面的透光质量。"),
        "bvh_quality" => ("光追结构质量", "调整光线追踪加速结构的质量。"),
        "damage_models_enabled" => ("损伤模型", "车辆和物体的损坏模型。"),
        "decal_quality" => ("贴花质量", "调整贴花质量。"),
        "decoration_resolution_shift" => ("装饰物纹理偏移", "装饰纹理的分辨率按 2 的幂降低。"),
        "deepsurface_quality" => ("深层表面质量", "调整雪、泥和沙等可变形表面的质量。"),
        "directional_screen_space_shadow_quality" => ("屏幕空间阳光阴影", "调整太阳光的屏幕空间阴影质量。"),
        "fur_display_quality" => ("毛皮渲染质量", "调整毛发的显示质量。"),
        "grass_lod" => ("草地细节显示距离", "调整草地细节距离的缩放比例。"),
        "hair_gpu_memory_budget" => ("毛发内存预算", "显卡上分配给头发的显存预算。"),
        "hair_simulation_quality" => ("毛发模拟质量", "调整头发模拟质量。"),
        "lod_scale" => ("物体细节显示距离", "调整物体细节距离的缩放比例。"),
        "tex_lod_scale_global" => ("纹理显示距离（全部）", "所有纹理的细节距离比例。"),
        "tex_lod_scale_mat_high" => ("纹理显示距离（高品质材质）", "高细节材质的纹理细节距离比例。"),
        "tex_lod_scale_mat_med" => ("纹理显示距离（中等品质材质）", "中等细节材质的纹理细节距离比例。"),
        "tex_lod_scale_mat_low" => ("纹理显示距离（低品质材质）", "低细节材质的纹理细节距离比例。"),
        "tex_lod_scale_buildings" => ("纹理显示距离（建筑）", "建筑的纹理细节距离比例。"),
        "tex_lod_scale_objects" => ("纹理显示距离（物体）", "物体的纹理细节距离比例。"),
        "tex_lod_scale_hd" => ("纹理显示距离（HD 模型）", "高细节模型的纹理细节距离比例。"),
        "tex_lod_scale_orphan_hd" => ("纹理显示距离（独立 HD）", "没有父级的高细节模型的纹理细节距离比例。"),
        "tex_lod_scale_lod" => ("纹理显示距离（远景）", "远景模型的纹理细节距离比例。"),
        "tex_lod_scale_slod1" => ("纹理显示距离（远距 1）", "1 级远景模型的纹理细节距离比例。"),
        "tex_lod_scale_slod2" => ("纹理显示距离（远距 2）", "2 级远景模型的纹理细节距离比例。"),
        "tex_lod_scale_slod3" => ("纹理显示距离（远距 3）", "3 级远景模型的纹理细节距离比例。"),
        "tex_lod_scale_slod4" => ("纹理显示距离（远距 4）", "4 级远景模型的纹理细节距离比例。"),
        "small_cull_threshold" => ("小物体剔除尺寸阈值", "不绘制小于此尺寸的物体。"),
        "max_tex_upgrades_per_frame" => ("每帧升级的纹理数", "每帧允许提升纹理细节的次数上限。"),
        "texture_streaming_quality" => ("纹理流送质量", "调整流送纹理的质量。"),
        "lens_flares_screen_res_div_exponent" => ("镜头光晕分辨率偏移", "镜头光晕的分辨率按屏幕分辨率的 2 的幂次降低。"),
        "ped_max_texture_quality" => ("角色纹理上限", "人物的最高纹理质量。"),
        "ped_prop_max_texture_quality" => ("角色道具纹理上限", "人物配饰的最高纹理质量。"),
        "pom_quality" => ("视差遮蔽质量", "调整视差遮蔽贴图的质量。"),
        "rt_directional_shadows" => ("光追阳光阴影", "光线追踪生成的太阳阴影。"),
        "rt_local_shadows" => ("光追局部阴影", "光线追踪生成的局部光源阴影。"),
        "rt_lod_light_shadows" => ("光追远处灯光", "光线追踪生成的远距离光源阴影。"),
        "rt_dynamic_shadows" => ("光追动态阴影", "光线追踪生成的移动物体阴影。"),
        "shadow_alpha_shadow_quality" => ("透明物体阴影质量", "调整半透明表面投射的阴影质量。"),
        "shadow_alpha_tinted_shadows" => ("透明物体彩色阴影", "半透明表面投射的带色阴影。"),
        "shadow_grass_shadows" => ("草地阴影", "调整草地阴影质量。"),
        "shadow_long_shadows" => ("长阴影", "启用拉长的阴影。"),
        "shadow_particle_shadows" => ("粒子阴影", "粒子投射的阴影。"),
        "shadow_soft_shadows" => ("柔和阴影", "调整软阴影效果。"),
        "sharpen_intensity" => ("锐化强度（高级）", "高级设置中的另一项锐化强度，尚未发现读取此值的代码。"),
        "ssro_sample_count" => ("屏幕空间采样数", "屏幕空间反射和遮蔽的采样数。"),
        "transfer_queues_enabled" => ("传输队列", "允许游戏使用传输队列。"),
        "tree_quality" => ("树木质量", "调整树木质量。"),
        "tree_tessellation_enabled" => ("树木曲面细分", "对树木进行曲面细分。"),
        "imposter_quality" => ("远景替身贴图质量", "调整用于代替远景物体的平面模型的质量。"),
        "vehicle_lod_bias" => ("载具细节级别偏移", "调整载具的细节级别偏差。"),
        "vehicle_max_texture_quality" => ("载具纹理上限", "载具的最高纹理质量。"),
        "vehicle_hd_count" => ("高细节载具", "可同时以高细节渲染的载具数量。"),
        "volumetrics_lighting_quality" => ("体积光质量", "调整体积效果的光照质量。"),
        "volumetrics_raymarch_resolution_unclamped" => ("全分辨率体积效果", "体积效果的光线步进不限制分辨率。"),
        "water_lighting_quality" => ("水面光照质量", "调整水面的光照质量。"),
        "water_reflection_res_x" => ("水面反射宽度", "水面反射的渲染宽度。"),
        "water_reflection_res_y" => ("水面反射高度", "水面反射的渲染高度。"),
        "water_reflection_ssr" => ("水面屏幕空间反射", "在水面上使用屏幕空间反射。"),
        "water_simulation_quality" => ("水体模拟质量", "调整水面模拟质量。"),
        "water_surface_wave_sim_quality" => ("水波模拟", "调整水面波浪的模拟质量。"),
        "water_tessellation_quality" => ("水面曲面细分", "调整水面的曲面细分质量。"),
        "weapon_max_texture_quality" => ("武器纹理上限", "武器的最高纹理质量。"),
        "world_height_shadow_quality" => ("高度图阴影质量", "调整场景高度图阴影的质量。"),
        "map_msaa" => ("地图多重采样", "对地图进行多重采样。"),
        "vrs_enabled" => ("可变速率着色", "启用可变速率着色。"),
        "timecycle_quality" => ("时段变化效果质量", "调整随时段变化的画面效果的质量。"),
        "manual_mip_bias" => ("纹理级别偏移", "手动设置纹理级别偏差。负值更清晰，正值更模糊。"),
        "frame_warp_reach" => ("帧变换最大旋转角度", "每帧可旋转的角度。第 3 人称、乘车或低帧率时会减小。超过 1.9 度后，NGX 的画面边缘可能出现更多拖影。"),
        "rain_fix" => ("覆盖降雨修复设置（F10）", "默认跟随启动器。选「开启」或「关闭」立即生效，任务和过场动画仍按剧情降雨。"),
        _ => return None,
    })
}

pub(super) fn control(row: ControlRow) -> Option<Description> {
    Some(match row {
        ControlRow::PadSetting(_) => return None, // Resolved through setting() using the option key.
        ControlRow::AimSensitivity => (
            "瞄准灵敏度",
            "原生 1:1 鼠标灵敏度（弧度/计数）。按 [ 或 ] 实时调整。",
        ),
        ControlRow::StickSensitivity => (
            "鼠标模拟摇杆灵敏度",
            "调整鼠标模拟右摇杆的速度，用于武器轮盘和按住 Alt 时的右摇杆操作。",
        ),
        ControlRow::InvertY => ("反转 Y 轴", "反转 1:1 鼠标瞄准的垂直方向。"),
        ControlRow::SprintMode => ("冲刺模式", "设置额外自动冲刺键的操作。可连按或按住 A。标准 FPS 布局下可按下或按住左摇杆。"),
        ControlRow::KeyboardDriving => ("键盘驾驶", "W/S 加速、刹车或调节油门，Shift/Ctrl 倾斜或俯仰，空格键拉手刹或让船跳跃，Q/E 偏航，G 收放起落架。F5 切换步行模式。"),
        ControlRow::VehicleAutoCenter => ("载具镜头自动回正", "自动模式下，移动鼠标后 1.5 秒内不回正。关闭后永不回正，开启后使用游戏原有行为。按 F8 循环切换。"),
        ControlRow::NativeActions => ("原生 PC 操作", "滚轮切换武器，H 开关车灯，G 快速投掷，X 切换肩侧，Ctrl 下潜，鼠标右键驾车瞄准。"),
        ControlRow::WheelWeaponSwitch => ("滚轮切换武器", "步行时滚动滚轮可切换武器，在武器轮盘内可切换物品。地图缩放和菜单操作不受影响。"),
        ControlRow::AutoPadLayout => ("自动匹配手柄布局", "使步行时的键盘操作与游戏内的手柄布局一致。关闭后将直接使用你设置的按键绑定。"),
        ControlRow::PromptStyle => ("按键提示", "自动模式在启用 bindings.ini 时显示 PC 键位。也可指定显示 PC 键位、Xbox 图标或 PlayStation 符号。"),
        ControlRow::Bind(i) => binding(mnk::CONTROLS[i].key)?,
        ControlRow::ResetDefaults => (
            "恢复默认键鼠设置",
            "将 bindings.ini 中的键盘和鼠标设置及所有按键绑定恢复为默认值。",
        ),
    })
}

pub(super) fn binding(key: &str) -> Option<Description> {
    Some(match key {
        "MoveUp" => ("前进 / 加速（左摇杆上）", "步行时向前移动。开启键盘驾驶后，驾驶载具时加速。"),
        "MoveDown" => ("后退 / 刹车（左摇杆下）", "步行时后退。开启键盘驾驶后，驾驶载具时刹车或倒车。"),
        "MoveLeft" => ("左移 / 左转", "左摇杆向左。"),
        "MoveRight" => ("右移 / 右转", "左摇杆向右。"),
        "Sprint" => ("自动冲刺键（可选）", "移动时使用的额外冲刺键，行为由冲刺模式决定。默认未绑定，因为 Shift 和 Enter 已映射到 A。"),
        "RT" => ("射击 / 右扳机", "按住 O 半按 RT。非双扳机提示时或在载具中还需按住 Alt。键盘上排 9/0 减小或增大力度，松开 O 重置。仅限未绑定的键。"),
        "LT" => ("瞄准 / 左扳机", "按住 U 半按 LT。非双扳机提示时或在载具中还需按住 Alt。键盘上排 7/8 减小或增大力度，松开 U 重置。仅限未绑定的键。"),
        "A" => ("冲刺 / 确认 (A)", "Xbox A 键，用于奔跑、冲刺、加速游泳和菜单确认。默认绑定 Shift 和 Enter。"),
        "B" => ("装填 / 取消 (B)", "Xbox B 键，用于装填、取消或返回。"),
        "X" => ("跳跃 / 近战 (X)", "Xbox X 键，用于跳跃、攀爬、船只跳跃、自动驾驶、按住方向键下时切换镜头 1/2/3，以及驾车时切换武器。"),
        "Y" => ("进入 / 离开载具 (Y)", "Xbox Y 键。"),
        "LB" => ("武器轮盘 / 装备 (LB)", "Xbox 左肩键。"),
        "RB" => ("进入掩体 / 载具开火 (RB)", "Xbox 右肩键。"),
        "LS" => ("蹲下 / 起落架 (LS)", "步行时蹲下。驾驶时用 Shift/Ctrl 控制倾斜。飞行时优先使用专用俯仰键。"),
        "RS" => ("向后看 (RS)", "按下 Xbox 右摇杆。"),
        "Focus" => ("专注 / 特殊能力 (LS+RS)", "用一个键同时按下左右摇杆。"),
        "Menu" => ("暂停 / 菜单 (Start)", "打开暂停菜单。"),
        "View" => ("地图 / 视图", "按视图键打开地图。按住方向键下打开快速导航，同时按空格键切换镜头。按 F7 切换第一人称视角。"),
        "DpadUp" => ("方向键上 / 手机", "手柄方向键上，用于打开手机。"),
        "DpadDown" => ("方向键下", "按住打开快速导航，同时按空格键切换镜头。"),
        "DpadLeft" => ("方向键左", "手柄方向键左，用于打开载具菜单。"),
        "DpadRight" => ("交互 / 方向键右", "手柄方向键右，用于情境交互或打开同伴菜单。"),
        "Horn" => ("鸣笛", "驾驶时鸣笛。Ctrl 和 Shift 默认用于控制倾斜。"),
        "Handbrake" => ("驾驶手刹 (A)", "开启键盘驾驶后，用于陆地载具手刹。驾驶船只时仍可按空格键跳跃（X）。"),
        "AircraftYawLeft" => ("飞行器向左偏航 (X)", "开启键盘驾驶后，飞行器向左偏航。若 Q 用于偏航，空格键将触发 RB 开火。"),
        "AircraftYawRight" => ("飞行器向右偏航 (B)", "开启键盘驾驶后，飞行器向右偏航。默认为 E，按 Delete 清除。"),
        "AircraftPitchForward" => ("机头下俯", "压低机头。为两个俯仰方向都绑定按键后，即可用前进和后退键控制油门。"),
        "AircraftPitchBack" => ("机头上仰", "抬高机头。清除任一俯仰方向的绑定，即可恢复用前进和后退键控制俯仰。"),
        "AircraftGear" => ("飞行器起落架 (LS)", "驾驶飞行器时收放起落架。此键优先于快速投掷。"),
        "Headlights" => ("载具车灯（原生）", "在车内开关车灯，不会触发躲避。需开启原生 PC 操作。"),
        "QuickThrow" => ("快速投掷 / 引爆", "瞄准时快速投掷，或引爆爆炸物。需开启原生 PC 操作。"),
        "SwitchShoulder" => ("瞄准时切换肩侧", "步行瞄准时切换镜头肩侧，不会触发跳跃。需开启原生 PC 操作。"),
        "Dive" => ("游泳下潜（原生）", "游泳时潜入水下。需开启原生 PC 操作。"),
        "VehicleAim" => ("驾车瞄准", "在汽车或船上瞄准，不触发刹车或打开武器轮盘。需开启原生 PC 操作。"),
        "RightStickMouse" => ("鼠标模拟右摇杆", "开启原生瞄准后，按住此键可用鼠标稳定地模拟右摇杆的 360 度操作，用于接线点火、开锁或钓鱼。"),
        "LookUp" => ("右摇杆向上（小游戏）", "键盘模拟右摇杆向上。在载具中按住鼠标模拟右摇杆键（默认 Alt）即可使用完整的 WASD 操作。"),
        "LookDown" => ("右摇杆向下（小游戏）", "键盘模拟右摇杆向下，用于接线点火或开锁。"),
        "LookLeft" => ("右摇杆向左（小游戏）", "键盘模拟右摇杆向左，用于接线点火或开锁。"),
        "LookRight" => ("右摇杆向右（小游戏）", "键盘模拟右摇杆向右，用于接线点火或开锁。"),
        _ => return None,
    })
}

pub(super) fn choice(raw: &str) -> &str {
    match raw {
        "off" | "false" | "no" => "关闭",
        "on" | "true" | "yes" => "开启",
        "launcher" => "跟随启动器",
        "boost" => "增强",
        "linear" => "线性",
        "quadratic" => "平方曲线",
        "auto" => "自动",
        "always" => "始终显示",
        "low" => "低",
        "medium" => "中",
        "high" => "高",
        "ultra" => "极高",
        "full" => "完整",
        "1 level down" => "降低 1 级",
        "2 levels down" => "降低 2 级",
        "windowed" | "window" => "窗口化",
        "borderless" | "borderless-fullscreen" | "borderless_fullscreen" | "fullscreen" | "exclusive" => "无边框",
        "ultra performance" => "超高性能",
        "performance" => "性能",
        "balanced" => "平衡",
        "quality" => "质量",
        "ultra quality" => "超高质量",
        "native" => "原生",
        "dlss" => "DLSS",
        "fsr" => "FSR",
        "xess" => "XeSS",
        "rcas" => "RCAS",
        "cas" => "CAS",
        "DLSS where the card has it, else FSR" => "优先 DLSS，次选 FSR",
        "game" => "游戏默认",
        "keys" => "PC 键位",
        "xbox" => "Xbox",
        "playstation" => "PlayStation",
        "tap" => "连按 A",
        "holda" => "按住 A",
        "click" => "按下左摇杆",
        "hold" => "按住左摇杆",
        "auto (1.5s)" => "自动（1.5 秒）",
        "A / Enter" => "A / 回车",
        _ => raw,
    }
}

pub(super) fn keys(raw: &str) -> String {
    raw.split(", ").map(|key| match key {
        "(off)" => "已停用",
        "(unbound)" | "none" => "未绑定",
        "(unknown)" => "未知",
        "Mouse1" => "鼠标左键",
        "Mouse2" => "鼠标右键",
        "Mouse3" => "鼠标中键",
        "Mouse4" => "鼠标键 4",
        "Mouse5" => "鼠标键 5",
        "WheelUp" => "滚轮向上",
        "WheelDown" => "滚轮向下",
        "Up" => "方向键上",
        "Down" => "方向键下",
        "Left" => "方向键左",
        "Right" => "方向键右",
        "Space" => "空格键",
        "LShift" => "左 Shift",
        "RShift" => "右 Shift",
        "LCtrl" => "左 Ctrl",
        "RCtrl" => "右 Ctrl",
        "LAlt" => "左 Alt",
        "RAlt" => "右 Alt",
        "Semicolon" => ";",
        "Equals" => "=",
        "Comma" => ",",
        "Minus" => "-",
        "Period" => ".",
        "Slash" => "/",
        "Grave" => "`",
        "LBracket" => "[",
        "Backslash" => "\\",
        "RBracket" => "]",
        "Quote" => "'",
        _ => key,
    }).collect::<Vec<_>>().join("、")
}

pub(super) fn reason(why: &str) -> &str {
    match why {
        "the title makes its window and back buffers at this size once, at start" => "游戏只在启动时按此尺寸创建窗口和后台缓冲区",
        "the title queries HDR capability once at startup" => "游戏只在启动时检查 HDR 支持情况",
        "the title's shaders are translated with it once, at start" => "游戏着色器只在启动时根据此设置转换一次",
        "the title's code is patched for it once, before it runs" => "此项需要在游戏运行前修改代码",
        "a crash was reported after changing reflections during play" => "有玩家反馈游戏中更改反射质量会导致崩溃",
        "no hook of the condition of the settings manager's update" => "当前版本无法实时更新游戏设置",
        "none of DLSS, FSR and XeSS is there, or no hook of the title's frame reset" => "DLSS、FSR 和 XeSS 均不可用，或无法触发渲染重置",
        _ => why,
    }
}

pub(super) fn binding_error(error: &str) -> String {
    match error {
        "bindings.ini not active" => "未启用 bindings.ini".into(),
        "disabling keyboard input requires a restart" => "停用键盘输入需要重启".into(),
        "no action assignments yet" => "尚未绑定任何操作".into(),
        _ => match error.strip_prefix("line ").and_then(|s| s.split_once(": ")) {
            Some((line, text)) => format!("第 {line} 行有误，{text}"),
            None => error.to_owned(), // Native OS error or detail supplied by another component.
        },
    }
}

pub(super) fn shortcut<'a>(key: &'a str, action: &'a str) -> (&'a str, &'a str) {
    let key = match key {
        "Key/Mouse1-5" => "键盘/鼠标键 1-5",
        "Up/Down" => "上下",
        "Left/Right" => "左右",
        "A/Enter" => "A/回车",
        "B/Esc/Backspace" => "B/Esc/退格",
        _ => key,
    };
    let action = match action {
        "bind" => "绑定",
        "cancel" => "取消",
        "clear" => "清除",
        "choose" | "adjust" => "调整",
        "set" | "save" => "确认",
        "move" => "选择",
        "page" => "换页",
        "edit" => "编辑",
        "rebind" => "改键",
        "reset" => "重置",
        "review" => "检查",
        "preview" => "预览",
        "toggle" => "切换",
        "back" => "返回",
        "hide" => "隐藏",
        _ => action,
    };
    (key, action)
}

/// These are display-only messages from the GPU and population modules.
/// Keep their independent diagnostic output, API names and driver codes intact.
pub(super) fn status(raw: &str) -> String {
    match raw {
        "" => String::new(),
        "Waiting for depth and motion vectors from DLSS, FSR or XeSS." => "正在等待 DLSS、FSR 或 XeSS 提供深度和运动矢量。".into(),
        "Requires a GeForce RTX 50 GPU on Windows. Restart to retry." => "需要 Windows 和 GeForce RTX 50 系列显卡。".into(),
        "Missing NVIDIA-signed dlss/nvngx_dlssnr.dll. Restart to retry." => "缺少 NVIDIA 签名的 dlss/nvngx_dlssnr.dll，补齐后请重启。".into(),
        "Invalid NVIDIA signature on nvngx_dlssnr.dll. Restart to retry." => "nvngx_dlssnr.dll 的 NVIDIA 签名无效，更换后请重启。".into(),
        "The NVIDIA NGX core is unavailable. Restart to retry." => "NVIDIA NGX 核心不可用，请重启后重试。".into(),
        "Use absolute local NGX model folders without redirects. Restart to retry." => "NGX 模型目录须使用本机绝对路径，不能重定向。修改后请重启。".into(),
        "Cannot verify all local copies of nvngx_dlssnr.dll. Restart to retry." => "无法验证所有本地 nvngx_dlssnr.dll 文件，请检查后重启。".into(),
        "Insufficient local GPU memory for Neural Rendering. Restart to retry." => "显存不足，无法开启神经渲染。请重启后重试。".into(),
        "Unavailable. See local log for details. Restart to retry." => "功能不可用，详情请查看本地日志。请重启后重试。".into(),
        _ if raw.starts_with("Active at ") && raw.ends_with("% resolution.") => raw
            .replace("Active at ", "当前分辨率为 ")
            .replace("% resolution.", "%。")
            .replace(" Pending ", "等待切换至 "),
        "Crowd density hooks are unavailable for this build." => "当前版本不支持调整行人密度。".into(),
        "Traffic density hooks are unavailable for this build." => "当前版本不支持调整车流密度。".into(),
        "now: windowed" => "当前为窗口化模式。".into(),
        "now: borderless fullscreen" => "当前为无边框全屏模式。".into(),
        "not in effect: the title's band choice is not the layer's on this build" => "纹理细节未生效，当前版本的纹理层级选择与兼容层不一致。".into(),
        "Requested, but Windows HDR is off on this display (running SDR)." => "此显示器未开启 Windows HDR，当前使用 SDR。".into(),
        "No effect while HDR10 is inactive." => "未启用 HDR10 时，此设置不生效。".into(),
        _ if raw.starts_with("HDR10 display peak used by the game is ") => raw
            .replace("HDR10 display peak used by the game is ", "游戏使用的 HDR10 显示器峰值亮度为 ")
            .replace(" nits.", " 尼特。"),
        "Alerts dismissed with F11 for this session." => "已按 F11 隐藏本次运行的性能提醒。".into(),
        "Limiter bar hidden with F11; press it again to show." => "已按 F11 隐藏性能瓶颈栏，再按一次可显示。".into(),
        "Paused while XeSS frame generation uses Intel XeLL." => "XeSS 帧生成正在使用 Intel XeLL，Reflex 已暂停。".into(),
        "Given to the driver at the title's next frame." => "将在游戏的下一帧提交给驱动。".into(),
        "The driver refused the mode." => "驱动拒绝了此模式。".into(),
        "Fell back to DLSS SR after driver refusals." => "驱动拒绝请求，已回退到 DLSS SR。".into(),
        "Off (DLSS Super Resolution active)." => "光线重建已关闭，正在使用 DLSS 超分辨率。".into(),
        "On (waiting for G-buffer pass)." => "已开启，正在等待 G-buffer 渲染。".into(),
        "Unavailable (NGX SuperSamplingDenoising missing; check bin/dlss/nvngx_dlssd.dll)." => "缺少 NGX 降噪功能，请检查 bin/dlss/nvngx_dlssd.dll。".into(),
        "FSR's own sharpening (RCAS)." => "正在使用 FSR 内置锐化（RCAS）。".into(),
        "The title's own upscaler is not sharpened." => "游戏自带超分辨率不进行锐化。".into(),
        "XeSS frame generation is unavailable. Enable it at startup with libxess_fg.dll and libxell.dll installed." => "XeSS 帧生成不可用。请安装 libxess_fg.dll 和 libxell.dll 并重启。".into(),
        "Needs the layer's upscaler (DLSS or FSR) on." => "需开启兼容层的超分辨率（DLSS 或 FSR）。".into(),
        "nvngx_latewarp.dll missing. Use Launcher > Get Runtimes or dlss/." => "缺少 nvngx_latewarp.dll，请在启动器「系统 → 运行库」安装或放入 dlss/。".into(),
        "NVIDIA Reflex 2 unavailable: NGX feature 15 failed (see log)" => "NVIDIA Reflex 2 不可用，NGX 功能 15 失败，请查看日志。".into(),
        "Paused: frame generation is on and LARP_FRAME_WARP_WITH_FG=0" => "已暂停，帧生成已开启且 LARP_FRAME_WARP_WITH_FG=0。".into(),
        "Paused: FSR/XeSS frame generation (use DLSS or turn it off)" => "已暂停，请改用 DLSS 或关闭 FSR/XeSS 帧生成。".into(),
        "Paused: DLSS-G refused the distortion field (until resize)" => "已暂停，DLSS-G 拒绝了变换场，调整窗口大小后重试。".into(),
        "Paused: picture stretched to the window" => "已暂停，画面已拉伸至窗口大小。".into(),
        "NVIDIA Reflex 2 (calibrating mouse...)" => "NVIDIA Reflex 2 正在校准鼠标…".into(),
        "NVIDIA Reflex 2 ready (warps while the camera turns)" => {
            "NVIDIA Reflex 2 已就绪，转动镜头时生效。".into()
        }
        "Stick response inactive on this build. Your choices are saved." => {
            "当前版本不支持调整摇杆响应，设置已保存。".into()
        }
        "Rain Fix unavailable. Requires the weather hook for build 1.0.2.1." => {
            "降雨修复不可用，需要 1.0.2.1 版的天气接口。".into()
        }
        _ if raw.starts_with("NVIDIA Reflex 2 (NGX) | ") => {
            raw.replace("input age", "输入延迟").replace(" deg", " 度")
        }
        _ if raw.starts_with("Intel XeSS ") => {
            let (main, limit) = match raw.split_once(" (") {
                Some((main, rest)) => (main, rest),
                None => (raw, ""),
            };
            let state = if main.ends_with(" is on") {
                "XeSS 帧生成已开启，等待超分辨率输入".to_owned()
            } else {
                format!("{} 帧生成已开启", main.trim_end_matches(" generates"))
            };
            if let Some((asked, cap)) = limit.split_once("x requested; Intel caps XeSS FG at ") {
                let asked = asked.rsplit('(').next().unwrap_or(asked);
                let cap = cap.split('x').next().unwrap_or(cap);
                format!("{state}，请求 {asked}x，非 Intel 显卡上限 {cap}x。")
            } else {
                format!("{state}，重启并停用后可修改。")
            }
        }
        _ => {
            // A driver message may be followed by a fallback or a frame-rate cap.
            let mut result = raw.to_owned();
            for (from, to) in [
                ("Active: HDR10 (paper white ", "HDR10 已开启（纸白亮度 "),
                (" nits).", " 尼特）。"),
                ("Active (", "已开启（"),
                (" upscalings, ", " 次超分辨率，"),
                (" SR fallbacks).", " 次回退到 SR）。"),
                ("Off (DLSS filter: ", "已关闭（DLSS 滤镜 "),
                (" on DLSS's picture", " 用于 DLSS 画面"),
                ("linear HDR", "线性 HDR"),
                (" failed: ", " 失败，"),
                (" | input age ", " | 输入延迟 "),
                (" deg", " 度"),
                ("Series S native mode unavailable. Using Quality.", "Series S 原生模式不可用，已切换至质量模式。"),
                ("Waits for the title's frame reset.", "等待游戏重置渲染。"),
                ("Taken at the next start.", "下次启动生效。"),
                (" answers.", " 已就绪。"),
                ("DLSS error ", "DLSS 错误 "),
                (" configured, waiting for samples.", " 已配置，等待采样。"),
                (" configured, recent average ", " 已配置，近期平均 "),
                (" requested, cap ", " 已请求，上限 "),
                (": taken at the title's next present.", " 将于下一帧显示时生效。"),
                ("FSR generates ", "FSR 每帧生成 "),
                (" to each frame (", " 帧（"),
                ("x), by ", "x），版本 "),
                (" Its most is ", " 最高支持 "),
                ("Not there: ", "不可用，"),
                (" not there: ", " 不可用，"),
                ("not readied", "未就绪"),
                ("the layer does not answer the title's upscaler, and the frame's depth and motion vectors come from its dispatch", "兼容层未接管超分辨率，无法获取深度和运动矢量"),
                ("no hook for this build (the title's viewport records): no camera", "此版本无法读取镜头信息"),
                ("given up for the rest of the run: ", "本次运行已停用，"),
                ("Streamline is not set up", "Streamline 未初始化"),
                ("AMD's FidelityFX runtime offers no frame generation on this card", "FidelityFX 不支持在此显卡上生成帧"),
                ("a hook of the title's upscaler was not placed", "未能接管游戏的超分辨率"),
                ("no hooks for this build (the upscaler's pick)", "当前版本不支持选择超分辨率"),
                ("no import ", "缺少导入项 "),
                ("DLSS requires an NVIDIA adapter", "DLSS 需要 NVIDIA 显卡"),
                ("Reflex requires an NVIDIA adapter", "Reflex 需要 NVIDIA 显卡"),
                ("DLSS needs a newer driver", "DLSS 需要更新驱动"),
                ("no nvapi64.dll: the card's driver is not NVIDIA's", "当前驱动并非 NVIDIA 驱动，缺少 nvapi64.dll"),
                ("no host D3D12 device yet", "主机 D3D12 设备尚未就绪"),
                ("no host D3D12 device", "未找到主机 D3D12 设备"),
                ("no host device", "未找到主机设备"),
                ("no NGX core", "未找到 NGX 核心"),
                ("the NGX core has no ", "NGX 核心缺少 "),
                ("NGX init refused", "NGX 初始化失败"),
                ("NGX gave no capability parameters", "NGX 未返回功能参数"),
                ("NGX's parameter maps have neither known layout", "无法识别 NGX 参数布局"),
                (" has no ", " 缺少 "),
                (": status ", " 状态码 "),
            ] {
                if result.contains(from) {
                    result = result.replace(from, to);
                }
            }
            if result.ends_with('.') {
                result.pop();
                result.push('。');
            }
            result
        }
    }
}
