//! The settings menu over the game: toggled with F10, driven by a pad's
//! d-pad or left stick, A and B and the shoulders, or by the keyboard's
//! arrows, Enter, Escape, Backspace, Tab and the page keys (`crate::modules::gameinput`
//! gives the buttons held at each of its polls). The menu takes the input
//! while open and through release of the closing press. Other held inputs
//! can delay handoff only briefly. Drawn by `larp_gpu::overlay`.

#[cfg(test)]
mod interactions;
mod fov;
mod zh;

use std::time::{Duration, Instant};

use larp_game::settings::{Page, Target, When};
use larp_gpu::overlay::{self, Band, Panel, Row, Span, Tone, advisor};

use crate::modules::gameinput::mnk;
use crate::vehicle::AutoCenterMode;

use super::{Opt, Pick, QUEUED, State, file, save_choice, state};

fn tr<'a>(en: &'a str, zh: &'a str) -> &'a str {
    if overlay::simplified_chinese() { zh } else { en }
}

fn description(opt: &Opt) -> (&'static str, &'static str) {
    if overlay::simplified_chinese() && let Some(copy) = zh::setting(opt.def.key) {
        return copy;
    }
    (opt.def.label, opt.def.about)
}

fn display_value(opt: &Opt, value: Pick) -> String {
    if !overlay::simplified_chinese() {
        return opt.text(value);
    }
    match (opt.def.target, value) {
        (Target::FirstPersonFov, None) => "游戏默认".into(),
        (Target::FirstPersonFov, Some(i)) => format!("{} 度", opt.def.choices[i].text),
        (Target::Upscaler, Some(i)) if opt.def.choices[i].text == "off" => "游戏默认 (TAAU)".into(),
        (Target::UpscalerScale, None) => {
            let scale = larp_gpu::dlss::default_scale(crate::console::current());
            format!("默认（{}）", zh::choice(&opt.number(f64::from(scale))))
        }
        (_, Some(i)) => zh::choice(opt.def.choices[i].text).to_owned(),
        (target, None) => match (target.layer_default(), opt.title) {
            (Some(default), _) => format!("默认（{}）", zh::choice(default)),
            (None, Some(v)) => format!("游戏原值（{}）", zh::choice(&opt.number(v))),
            (None, None) => "游戏原值".into(),
        },
    }
}

/// The menu's actions, as bits of what is held.
pub const UP: u32 = 1;
pub const DOWN: u32 = 2;
pub const LEFT: u32 = 4;
pub const RIGHT: u32 = 8;
pub const CONFIRM: u32 = 0x10;
pub const BACK: u32 = 0x20;
pub const PREV_PAGE: u32 = 0x40;
pub const NEXT_PAGE: u32 = 0x80;
pub const TOGGLE: u32 = 0x100;
/// F7 switches the `first_person` option even when the menu is closed.
pub const FIRST_PERSON: u32 = 0x200;
/// Keep each host slot and the selected HID input distinct from Escape
/// until we compute navigation edges. Only the closing sources get a hold.
pub(crate) const PAD_BACK: u32 = 0x400;
pub(crate) const BACK_PADS: usize = 5;
pub(crate) const SCRIPT_BACK: u32 = PAD_BACK << BACK_PADS;
// Track Backspace independently so it remains bindable during key capture
// and cannot extend a different Back press after the menu closes.
const BACKSPACE: u32 = SCRIPT_BACK << 1;
const PAD_BACK_SOURCES: u32 = SCRIPT_BACK | (((1 << BACK_PADS) - 1) * PAD_BACK);
const BACK_SOURCES: u32 = BACK | BACKSPACE | PAD_BACK_SOURCES;

#[derive(Clone, Copy, Debug, Default)]
pub(crate) struct BackPads {
    pub held: u32,
    pub ids: [u64; BACK_PADS],
}

const DIRECTIONS: u32 = UP | DOWN | LEFT | RIGHT;
/// A direction held repeats after this, then this often.
const REPEAT_AFTER: Duration = Duration::from_millis(350);
const REPEAT_EVERY: Duration = Duration::from_millis(90);
/// Bound the wait for neutral input after closing (#1078, @oVolkra's #1118).
const SWALLOW_MAX: Duration = Duration::from_secs(2);

const COLUMNS: u16 = 76;
/// Options shown at once; the list scrolls past them.
const VISIBLE: usize = 14;
const LABEL_AT: u16 = 2;
const VALUE_AT: u16 = 34;
const WHEN_AT: u16 = 60;
/// Rows of the selected option's description.
const ABOUT_ROWS: usize = 2;
/// Rows of when its change takes effect.
const EFFECT_ROWS: usize = 2;

const PICTURE_PAGE: usize = 0;
const HDR_FX_PAGE: usize = 1;
const UNTESTED_PAGE: usize = 2;
const CONTROLS_PAGE: usize = 3;
const PAGE_COUNT: usize = 4;
const PAGE_NAMES: [&str; PAGE_COUNT] = ["Picture", "HDR & FX", "Untested", "Controls"];
const PAGE_NAMES_ZH: [&str; PAGE_COUNT] = ["画面", "HDR/特效", "未验证", "操作设置"];

const AIM_SENS_STEPS: &[f32] = &[
    0.0004, 0.0006, 0.0008, 0.0010, 0.0012, 0.0015, 0.0018, 0.0022, 0.0026, 0.0030, 0.0040, 0.0050,
    0.0060,
];

const STICK_SENS_STEPS: &[f32] = &[0.045, 0.075, 0.100, 0.135, 0.175, 0.220, 0.280, 0.350];

#[derive(Clone, Copy, Debug)]
enum ControlRow {
    PadSetting(usize),
    AimSensitivity,
    StickSensitivity,
    InvertY,
    SprintMode,
    KeyboardDriving,
    VehicleAutoCenter,
    NativeActions,
    WheelWeaponSwitch,
    AutoPadLayout,
    PromptStyle,
    Bind(usize),
    ResetDefaults,
}

fn control_rows(s: &State) -> Vec<ControlRow> {
    let mut rows: Vec<_> = on_page(s, CONTROLS_PAGE)
        .into_iter()
        .map(ControlRow::PadSetting)
        .collect();
    rows.extend([
        ControlRow::AimSensitivity,
        ControlRow::StickSensitivity,
        ControlRow::InvertY,
        ControlRow::SprintMode,
        ControlRow::KeyboardDriving,
        ControlRow::VehicleAutoCenter,
        ControlRow::NativeActions,
        ControlRow::WheelWeaponSwitch,
        ControlRow::AutoPadLayout,
        ControlRow::PromptStyle,
    ]);
    for i in 0..mnk::CONTROLS.len() {
        rows.push(ControlRow::Bind(i));
    }
    rows.push(ControlRow::ResetDefaults);
    rows
}

#[cfg(test)]
pub(crate) fn first_binding_row() -> usize {
    let s = state();
    control_rows(s.as_ref().unwrap())
        .iter()
        .position(|r| matches!(r, ControlRow::Bind(0)))
        .unwrap()
}

fn nearest_idx(steps: &[f32], cur: f32) -> usize {
    steps
        .iter()
        .enumerate()
        .min_by(|(_, a), (_, b)| (*a - cur).abs().total_cmp(&(*b - cur).abs()))
        .map_or(0, |(i, _)| i)
}

#[derive(Debug)]
struct Rebind {
    control_idx: usize,
    /// Wait for the Enter/A press that started rebinding to be released first.
    wait_release: bool,
    /// A key already down when capture starts is not the player's next press.
    ignored: Vec<u8>,
}

impl Rebind {
    fn next_key(&mut self, raw_vks: &[u8]) -> Option<u8> {
        self.ignored.retain(|key| raw_vks.contains(key));
        let mut fresh = raw_vks.iter().copied().filter(|vk| *vk != 0 && !self.ignored.contains(vk));
        fresh.clone().find(|&vk| !matches!(vk, 0x10..=0x12 | 0xA0..=0xA5)).or_else(|| fresh.next())
    }
}

struct CloseHold {
    /// Only closing buttons held continuously since close can outlast the deadline.
    sources: u32,
    deadline: Instant,
}

#[derive(Default)]
pub(super) struct Menu {
    open: bool,
    page: usize,
    /// Per page: the option the cursor is on and the first one shown.
    cursor: [usize; PAGE_COUNT],
    top: [usize; PAGE_COUNT],
    /// While a value is being chosen: its index in the option's picks
    /// (0 the default on settings pages).
    edit: Option<usize>,
    /// Present only while the FOV row is visible on HDR & FX.
    slider: Option<fov::Slider>,
    /// While listening for a key or Mouse1..Mouse5 click to rebind.
    rebind: Option<Rebind>,
    /// Restoring all bindings requires a second, distinct confirmation.
    confirm_reset: bool,
    /// What was held at the last poll.
    held: u32,
    back_ids: [u64; BACK_PADS],
    /// The direction repeating and when it repeats next.
    repeat: Option<(u32, Instant)>,
    swallow: Option<CloseHold>,
    /// A line for the next panel (status / feedback note).
    note: Option<String>,
    /// The advisor's generation the `Limiter:` row was drawn at
    /// (`larp_gpu::overlay::advisor::generation`).
    limiter_seen: u64,
}

/// Split `[picture]` only in F10. New settings stay on Picture unless routed here.
fn picture_page(key: &str) -> usize {
    match key {
        "hdr"
        | "hdr_peak_brightness"
        | "hdr_black_level"
        | "hdr_brightness"
        | "hdr_paper_white"
        | "gamma"
        | "first_person"
        | "first_person_fov"
        | "depth_of_field"
        | "vignette"
        | "aim_vignette"
        | "dark_edges"
        | "heat_haze"
        | "motion_blur"
        | "motion_blur_limit"
        | "motion_blur_scale"
        | "scaling_mode"
        | "taa"
        | "sync_interval"
        | "rain_fix"
        | "panel_scale"
        | "perf_alerts" => HDR_FX_PAGE,
        "left_stick_sensitivity"
        | "left_stick_curve"
        | "right_stick_sensitivity"
        | "right_stick_curve" => CONTROLS_PAGE,
        _ => PICTURE_PAGE,
    }
}

/// Visible option indices in the settings table's order.
fn on_page(s: &State, page: usize) -> Vec<usize> {
    (0..s.opts.len())
        .filter(|&i| {
            let def = s.opts[i].def;
            if def.at_launch() || def.ini_only() {
                return false;
            }
            match def.page {
                Page::Picture => picture_page(def.key) == page,
                Page::Untested => page == UNTESTED_PAGE,
            }
        })
        .collect()
}

fn index(pick: Pick) -> usize {
    pick.map_or(0, |i| i + 1)
}

fn pick(index: usize) -> Pick {
    index.checked_sub(1)
}

/// Hide Native when the active profile, output or backend cannot use it.
/// Recheck on confirmation too, in case the backend changed while editing.
fn hidden(def: &larp_game::settings::Setting, index: usize) -> bool {
    matches!(def.target, Target::UpscalerScale)
        && pick(index).is_some_and(|i| def.choices[i].value == 1.0)
        && !larp_gpu::dlss::native_available()
}

/// The next choice from `from` by `step` (1 or `n - 1`) of `n`, past those
/// the menu leaves out.
fn step_choice(def: &larp_game::settings::Setting, from: usize, step: usize, n: usize) -> usize {
    let mut at = from;
    for _ in 0..n {
        at = (at + step) % n;
        if !hidden(def, at) {
            break;
        }
    }
    at
}

/// The menu's share of a poll of the input (without raw keyboard keys).
pub fn input(held: u32, anything: bool) -> bool {
    input_with_keys(held, anything, &[])
}

/// The menu's share of a poll of the input: `held` actions, `anything` pressed,
/// and `raw_vks` (currently held keyboard virtual keys for live key rebinding).
/// Returns true if the title is to get no input from this poll.
pub fn input_with_keys(held: u32, anything: bool, raw_vks: &[u8]) -> bool {
    input_with_pad_ids(held, anything, raw_vks, [0; BACK_PADS]).0
}

/// Return full capture and the individual closing presses still hidden
/// from gameplay together, using the same poll and connection identities.
pub(crate) fn input_with_pad_ids(held: u32, anything: bool, raw_vks: &[u8], ids: [u64; BACK_PADS]) -> (bool, u32) {
    let mut guard = state();
    let Some(s) = guard.as_mut() else {
        return (false, 0);
    };
    let taken = poll_with_pad_ids(s, held, anything, raw_vks, ids);
    (taken, s.menu.swallow.as_ref().map_or(0, |hold| hold.sources))
}

fn poll_with_pad_ids(s: &mut State, held: u32, anything: bool, raw_vks: &[u8], ids: [u64; BACK_PADS]) -> bool {
    // Retire a replaced connection permanently, even if it returns during grace.
    // Leave the navigation mask alone so uninterrupted B is still one Back edge.
    if let Some(hold) = &mut s.menu.swallow {
        for (slot, (&old, &new)) in s.menu.back_ids.iter().zip(&ids).enumerate() {
            if old != new {
                hold.sources &= !(PAD_BACK << slot);
            }
        }
    }
    s.menu.back_ids = ids;
    poll(s, held, anything, raw_vks)
}

fn poll(s: &mut State, held: u32, anything: bool, raw_vks: &[u8]) -> bool {
    let held = if raw_vks.contains(&0x08) { held | BACKSPACE } else { held };
    // Backspace is bindable. Keep Escape independent of a held pad, and
    // treat a handoff between pads as one continuous B press.
    let cancel_rebind = (held & BACK != 0 && s.menu.held & BACK == 0)
        || (held & PAD_BACK_SOURCES != 0 && s.menu.held & PAD_BACK_SOURCES == 0);
    // Switching between Escape and B without releasing both is still one
    // Back action, but a different button must not prolong the closing press.
    let mut pressed = held & !s.menu.held & !BACK_SOURCES;
    if held & BACK_SOURCES != 0 && s.menu.held & BACK_SOURCES == 0 {
        pressed |= BACK;
    }
    s.menu.held = held;

    // F10 is reserved even while waiting for Enter/A to go up or capturing
    // a new binding. Neither a stuck key nor a simultaneous click can trap it.
    if pressed & TOGGLE != 0 {
        if s.menu.open {
            close_with(s, TOGGLE);
        } else {
            s.menu.open = true;
            s.menu.swallow = None;
            show(s);
        }
        return true;
    }

    // While listening for a rebind, capture the next keyboard key or Mouse1..Mouse5 click.
    if s.menu.open
        && let Some(rb) = &mut s.menu.rebind
    {
        // A fresh Escape or B cancels even on the exact poll that releases
        // Enter/A. Otherwise it becomes an ignored key and a later click
        // or keystroke can silently save a binding.
        if rb.wait_release && !cancel_rebind {
            mnk::set_capturing_rebind(false);
            let _ = mnk::take_rebind_mouse_vk();
            if held & CONFIRM == 0 {
                rb.wait_release = false;
                rb.ignored.extend_from_slice(raw_vks);
                mnk::set_capturing_rebind(true);
            }
            return true;
        }
        let mouse = mnk::take_rebind_mouse_vk();
        let key_vk = if cancel_rebind {
            Some(0x1b)
        } else {
            mouse.or_else(|| rb.next_key(raw_vks))
        };
        if let Some(vk) = key_vk {
            mnk::set_capturing_rebind(false);
            let meta = mnk::CONTROLS[rb.control_idx];
            // The next poll uses rising edges against this poll's held mask.
            // The captured key cannot navigate or repeat until pressed again.
            s.menu.rebind = None;
            s.menu.repeat = None;
            if vk == 0x1B /* Esc */ {
                s.menu.note = Some(tr("Rebind cancelled.", "已取消改键。").to_owned());
            } else {
                let key = (vk != 0x2E /* Delete */).then(|| mnk::vk_name(vk));
                let result = mnk::set_binding(meta.key, key.as_ref().map(|_| vk));
                let label = if overlay::simplified_chinese() {
                    zh::binding(meta.key).map_or(meta.label, |copy| copy.0)
                } else {
                    meta.label
                };
                s.menu.note = Some(match result {
                    Ok(path) => {
                        let file = path.file_name().and_then(|n| n.to_str()).unwrap_or("bindings.ini");
                        match key {
                            Some(name) if overlay::simplified_chinese() => format!("{label} 已绑定到{}（{file}）", zh::keys(&name)),
                            Some(name) => format!("Bound {label} -> {name} ({file})."),
                            None if overlay::simplified_chinese() => format!("已清除{label}的绑定（{file}）"),
                            None => format!("Cleared {label} (saved {file})."),
                        }
                    }
                    Err(e) if overlay::simplified_chinese() => {
                        let action = if key.is_some() { "绑定" } else { "清除绑定" };
                        format!("{label}{action}失败（{}）", zh::binding_error(&e))
                    }
                    Err(e) => match key {
                        Some(name) => format!("Could not bind {label} -> {name} ({e})."),
                        None => format!("Cleared {label}, could not save ({e})."),
                    },
                });
            }
            show(s);
        }
        return true;
    }

    if pressed & FIRST_PERSON != 0
        && let Some(o) = s.opts.iter().position(|o| o.def.target == Target::FirstPerson)
    {
        change(s, o, Some(usize::from(!crate::firstperson::on())));
        if s.menu.open {
            show(s);
        }
    }
    if !s.menu.open {
        if let Some(hold) = &mut s.menu.swallow {
            hold.sources &= held;
            if anything && Instant::now() < hold.deadline {
                return true;
            }
            // The grace period is bounded even if Escape, F10 or a single
            // pad's B never comes up. GameInput filters just those sources.
            if hold.sources == 0 {
                s.menu.swallow = None;
            }
        }
        return false;
    }
    let now = Instant::now();
    // A simultaneous Back always cancels, even if another device confirms.
    let mut act = if pressed & BACK != 0 { BACK } else { pressed };
    match s.menu.repeat {
        // A held direction must not swallow a confirmation or immediately
        // reopen a preview after the user cancels it.
        _ if pressed & (BACK | CONFIRM | PREV_PAGE | NEXT_PAGE) != 0 => {
            act &= !DIRECTIONS;
            s.menu.repeat = None;
        }
        _ if pressed & DIRECTIONS != 0 => {
            let d = pressed & DIRECTIONS;
            let direction = d & d.wrapping_neg();
            let slider = s.menu.slider.as_ref().is_some_and(|v| v.row == s.menu.cursor[s.menu.page]);
            // Scrolling a list and scrubbing the FOV slider can repeat. A
            // discrete choice or switch steps only once per physical press.
            s.menu.repeat = (direction & (UP | DOWN) != 0 || slider)
                .then_some((direction, now + REPEAT_AFTER));
            act = direction;
        }
        Some((d, _)) if held & d == 0 => s.menu.repeat = None,
        Some((d, at)) if now >= at => {
            act |= d;
            s.menu.repeat = Some((d, now + REPEAT_EVERY));
        }
        _ => {}
    }
    if act != 0 {
        act_on(s, act);
        if s.menu.open {
            show(s);
        }
    } else if fov::mouse(s) || s.menu.limiter_seen != advisor::generation() {
        // The `Limiter:` row follows the advisor's samples (twice a
        // second at most, only when its text changed).
        show(s);
    }
    true
}

fn close(s: &mut State) {
    close_with(s, BACK_SOURCES);
}

fn close_with(s: &mut State, sources: u32) {
    fov::cancel(s);
    s.menu.slider = None;
    mnk::set_capturing_rebind(false);
    s.menu.open = false;
    s.menu.confirm_reset = false;
    s.menu.edit = None;
    s.menu.rebind = None;
    s.menu.repeat = None;
    s.menu.note = None;
    s.menu.swallow = Some(CloseHold {
        sources: s.menu.held & sources,
        deadline: Instant::now() + SWALLOW_MAX,
    });
    overlay::hide();
}

fn control_choice_count(row: ControlRow) -> usize {
    match row {
        ControlRow::AimSensitivity => AIM_SENS_STEPS.len(),
        ControlRow::StickSensitivity => STICK_SENS_STEPS.len(),
        ControlRow::InvertY
        | ControlRow::KeyboardDriving
        | ControlRow::NativeActions
        | ControlRow::AutoPadLayout
        | ControlRow::WheelWeaponSwitch => 2,
        ControlRow::SprintMode => mnk::SprintMode::ALL.len(),
        ControlRow::VehicleAutoCenter => 3,
        ControlRow::PromptStyle => mnk::PromptMode::ALL.len(),
        ControlRow::PadSetting(_) | ControlRow::Bind(_) | ControlRow::ResetDefaults => 0,
    }
}

fn control_current_idx(row: ControlRow) -> usize {
    match row {
        ControlRow::AimSensitivity => nearest_idx(AIM_SENS_STEPS, mnk::aim_sensitivity()),
        ControlRow::StickSensitivity => nearest_idx(STICK_SENS_STEPS, mnk::stick_sensitivity()),
        ControlRow::InvertY => usize::from(mnk::invert_y()),
        ControlRow::SprintMode => mnk::SprintMode::ALL
            .iter()
            .position(|&m| m == mnk::sprint_mode())
            .unwrap_or(0),
        ControlRow::KeyboardDriving => usize::from(mnk::keyboard_driving_setting()),
        ControlRow::VehicleAutoCenter => match mnk::vehicle_auto_center_mode() {
            AutoCenterMode::Off => 0,
            AutoCenterMode::Auto => 1,
            AutoCenterMode::On => 2,
        },
        ControlRow::NativeActions => usize::from(mnk::native_actions_enabled()),
        ControlRow::WheelWeaponSwitch => usize::from(mnk::wheel_weapon_switch_enabled()),
        ControlRow::AutoPadLayout => usize::from(mnk::auto_pad_layout_enabled()),
        ControlRow::PromptStyle => mnk::PromptMode::ALL
            .iter()
            .position(|&m| m == mnk::prompt_mode())
            .unwrap_or(0),
        ControlRow::PadSetting(_) | ControlRow::Bind(_) | ControlRow::ResetDefaults => 0,
    }
}

fn control_choice_text(row: ControlRow, idx: usize) -> String {
    match row {
        ControlRow::AimSensitivity => {
            format!("{:.4}", AIM_SENS_STEPS[idx.min(AIM_SENS_STEPS.len() - 1)])
        }
        ControlRow::StickSensitivity => {
            format!("{:.3}", STICK_SENS_STEPS[idx.min(STICK_SENS_STEPS.len() - 1)])
        }
        ControlRow::InvertY
        | ControlRow::KeyboardDriving
        | ControlRow::NativeActions
        | ControlRow::AutoPadLayout
        | ControlRow::WheelWeaponSwitch => {
            if idx != 0 { "on" } else { "off" }.to_owned()
        }
        ControlRow::SprintMode => mnk::SprintMode::ALL
            .get(idx)
            .copied()
            .unwrap_or_default()
            .as_str()
            .to_owned(),
        ControlRow::VehicleAutoCenter => match idx {
            0 => "off",
            1 => "auto (1.5s)",
            _ => "on",
        }
        .to_owned(),
        ControlRow::PromptStyle => mnk::PromptMode::ALL
            .get(idx)
            .copied()
            .unwrap_or_default()
            .as_str()
            .to_owned(),
        ControlRow::PadSetting(_) | ControlRow::Bind(_) | ControlRow::ResetDefaults => {
            String::new()
        }
    }
}

fn apply_control_choice(s: &mut State, row: ControlRow, idx: usize) {
    let result = match row {
        ControlRow::AimSensitivity => mnk::set_aim_sensitivity(AIM_SENS_STEPS[idx.min(AIM_SENS_STEPS.len() - 1)]),
        ControlRow::StickSensitivity => mnk::set_stick_sensitivity(STICK_SENS_STEPS[idx.min(STICK_SENS_STEPS.len() - 1)]),
        ControlRow::InvertY => mnk::set_invert_y(idx != 0),
        ControlRow::SprintMode => mnk::set_sprint_mode(mnk::SprintMode::ALL.get(idx).copied().unwrap_or_default()),
        ControlRow::KeyboardDriving => mnk::set_keyboard_driving(idx != 0),
        ControlRow::VehicleAutoCenter => mnk::set_vehicle_auto_center_mode(match idx {
            0 => AutoCenterMode::Off,
            1 => AutoCenterMode::Auto,
            _ => AutoCenterMode::On,
        }),
        ControlRow::NativeActions => mnk::set_native_actions_enabled(idx != 0),
        ControlRow::WheelWeaponSwitch => mnk::set_wheel_weapon_switch_enabled(idx != 0),
        ControlRow::AutoPadLayout => mnk::set_auto_pad_layout(idx != 0),
        ControlRow::PromptStyle => mnk::set_prompt_mode(mnk::PromptMode::ALL.get(idx).copied().unwrap_or_default()),
        ControlRow::PadSetting(_) | ControlRow::Bind(_) | ControlRow::ResetDefaults => return,
    };
    s.menu.note = Some(match result {
        Ok(path) => {
            let file = path.file_name().and_then(|n| n.to_str()).unwrap_or("bindings.ini");
            let (label, _, when, _) = control_row_view(s, row);
            let value = control_choice_text(row, idx);
            if overlay::simplified_chinese() {
                let next = if when == "next start" { "下次启动生效，" } else { "" };
                format!("{label}已设为{}（{next}{file}）", zh::choice(&value))
            } else {
                let next = if when == "next start" { "next start, " } else { "" };
                format!("{label} -> {value} ({next}{file})")
            }
        }
        Err(e) if overlay::simplified_chinese() => format!("无法保存 bindings.ini（{}）", zh::binding_error(&e)),
        Err(e) => format!("Could not save bindings.ini ({e})."),
    });
}

fn inactive_note() -> String {
    tr("Mouse & Keyboard inactive (check Enabled=1 or bindings.ini syntax).", "键鼠未启用，请检查 Enabled=1 和 bindings.ini 格式。").to_owned()
}

fn edit_setting(s: &mut State, o: usize, e: usize, act: u32) {
    let def = s.opts[o].def;
    if def.target == Target::FirstPersonFov {
        fov::adjust(s, o, e, act);
        return;
    }
    let n = def.choices.len() + 1;
    if act & LEFT != 0 {
        s.menu.edit = Some(step_choice(def, e, n - 1, n));
    } else if act & RIGHT != 0 {
        s.menu.edit = Some(step_choice(def, e, 1, n));
    } else if act & CONFIRM != 0 {
        s.menu.edit = None;
        if !hidden(def, e) {
            change(s, o, pick(e));
        }
    } else if act & BACK != 0 {
        s.menu.edit = None;
    }
}

fn act_on_controls(s: &mut State, act: u32) {
    let list = control_rows(s);
    let at = s.menu.cursor[CONTROLS_PAGE].min(list.len().saturating_sub(1));
    let Some(&row) = list.get(at) else { return };
    s.menu.note = None;

    let confirmed = std::mem::take(&mut s.menu.confirm_reset);
    if confirmed && act & (BACK | LEFT | RIGHT) != 0 {
        return;
    }
    if let ControlRow::PadSetting(o) = row
        && s.menu.edit.is_none()
        && act & (LEFT | RIGHT) != 0
    {
        s.menu.edit = Some(index(s.opts[o].wanted));
    }
    if s.menu.edit.is_none() && act & (LEFT | RIGHT) != 0 && control_choice_count(row) > 0 {
        if !mnk::enabled() {
            s.menu.note = Some(inactive_note());
            return;
        }
        s.menu.edit = Some(control_current_idx(row));
    }
    if let Some(e) = s.menu.edit {
        if let ControlRow::PadSetting(o) = row {
            edit_setting(s, o, e, act);
            return;
        }
        let n = control_choice_count(row).max(1);
        if act & LEFT != 0 {
            s.menu.edit = Some((e + n - 1) % n);
        } else if act & RIGHT != 0 {
            s.menu.edit = Some((e + 1) % n);
        } else if act & CONFIRM != 0 {
            s.menu.edit = None;
            apply_control_choice(s, row, e);
        } else if act & BACK != 0 {
            s.menu.edit = None;
        }
        return;
    }

    if act & UP != 0 {
        s.menu.cursor[CONTROLS_PAGE] = (at + list.len() - 1) % list.len();
    } else if act & DOWN != 0 {
        s.menu.cursor[CONTROLS_PAGE] = (at + 1) % list.len();
    } else if act & PREV_PAGE != 0 {
        s.menu.page = (s.menu.page + PAGE_COUNT - 1) % PAGE_COUNT;
    } else if act & NEXT_PAGE != 0 {
        s.menu.page = (s.menu.page + 1) % PAGE_COUNT;
    } else if act & CONFIRM != 0 {
        if let ControlRow::PadSetting(o) = row {
            s.menu.edit = Some(index(s.opts[o].wanted));
            return;
        }
        if !mnk::enabled() {
            s.menu.note = Some(inactive_note());
            return;
        }
        match row {
            ControlRow::Bind(i) => {
                s.menu.rebind = Some(Rebind { control_idx: i, wait_release: true, ignored: Vec::new() });
                return;
            }
            ControlRow::ResetDefaults if !confirmed => s.menu.confirm_reset = true,
            ControlRow::ResetDefaults => {
                s.menu.note = Some(match mnk::reset_defaults() {
                    Ok(p) if overlay::simplified_chinese() => format!(
                        "已恢复默认键鼠设置（{}）",
                        p.file_name().and_then(|n| n.to_str()).unwrap_or("bindings.ini")
                    ),
                    Err(e) if overlay::simplified_chinese() => format!("无法重置 bindings.ini（{}）", zh::binding_error(&e)),
                    Ok(p) => format!(
                        "Reset Mouse & Keyboard to defaults ({}).",
                        p.file_name().and_then(|n| n.to_str()).unwrap_or("bindings.ini")
                    ),
                    Err(e) => format!("Could not reset bindings.ini ({e})."),
                });
            }
            _ if control_choice_count(row) == 2 => apply_control_choice(s, row, 1 - control_current_idx(row)),
            _ => s.menu.edit = Some(control_current_idx(row)),
        }
    } else if act & BACK != 0 {
        close(s);
        return;
    }

    let page = s.menu.page;
    let at = s.menu.cursor[page];
    let top = &mut s.menu.top[page];
    if at < *top {
        *top = at;
    } else if at >= *top + VISIBLE {
        *top = at + 1 - VISIBLE;
    }
}

fn act_on(s: &mut State, act: u32) {
    let page = s.menu.page;
    // Leaving a row also restores the live camera after an FOV preview.
    if act & (UP | DOWN | PREV_PAGE | NEXT_PAGE) != 0 {
        fov::cancel(s);
        s.menu.edit = None;
    }
    if page == CONTROLS_PAGE {
        act_on_controls(s, act);
        return;
    }
    let list = on_page(s, page);
    let at = s.menu.cursor[page].min(list.len().saturating_sub(1));
    let Some(&o) = list.get(at) else { return };
    s.menu.note = None;
    if s.menu.edit.is_none() && act & (LEFT | RIGHT | CONFIRM) != 0 {
        let opt = &s.opts[o];
        if let Some(var) = opt.def.env.filter(|_| opt.env.is_some()) {
            s.menu.note = Some(if overlay::simplified_chinese() {
                format!("由环境变量 {var} 锁定，无法在此更改。")
            } else {
                format!("Fixed by {var} in the environment: not changed here.")
            });
            return;
        }
        if act & CONFIRM != 0 && let Some(on) = switch_value(opt, opt.wanted) {
            change(s, o, Some(usize::from(!on)));
            return;
        }
        // A saved Native may have come from a different profile. Open on
        // the effective choice without overwriting the file.
        let current = index(opt.wanted);
        s.menu.edit = Some(if hidden(opt.def, current) {
            index(opt.def.choices.iter().position(|c| c.text == "quality"))
        } else {
            current
        });
        if act & (LEFT | RIGHT) == 0 {
            return;
        }
    }
    if let Some(e) = s.menu.edit {
        edit_setting(s, o, e, act);
        return;
    }
    if act & UP != 0 {
        s.menu.cursor[page] = (at + list.len() - 1) % list.len();
    } else if act & DOWN != 0 {
        s.menu.cursor[page] = (at + 1) % list.len();
    } else if act & PREV_PAGE != 0 {
        s.menu.page = (page + PAGE_COUNT - 1) % PAGE_COUNT;
    } else if act & NEXT_PAGE != 0 {
        s.menu.page = (page + 1) % PAGE_COUNT;
    } else if act & BACK != 0 {
        close(s);
        return;
    }
    let page = s.menu.page;
    let at = s.menu.cursor[page];
    let top = &mut s.menu.top[page];
    if at < *top {
        *top = at;
    } else if at >= *top + VISIBLE {
        *top = at + 1 - VISIBLE;
    }
}

/// The file's value of option `o` becomes `to`: written to the file at
/// once, and given to the title at once or at the next start.
fn change(s: &mut State, o: usize, to: Pick) {
    let opt = &mut s.opts[o];
    if opt.wanted == to {
        return;
    }
    let (was, def) = (opt.text(opt.wanted), opt.def);
    let text = to.map_or("default", |i| def.choices[i].text);
    if let Err(e) = save_choice(&s.path, &mut s.file, def, text) {
        // The FOV slider previews before confirmation. All other choices
        // remain unapplied until the save succeeds, so retry stays possible.
        if def.target == Target::FirstPersonFov {
            super::ours(def.target, opt.written());
        }
        s.menu.note = Some(tr("Could not save settings.ini. Check file access and try again.", "无法保存 settings.ini，请检查文件访问权限后重试。").into());
        tracing::warn!(path = %s.path.display(), %e, "settings: menu choice not saved");
        return;
    }
    opt.wanted = to;
    let saved = format!("written to {}", s.path.display());
    let when = match opt.when(s.live) {
        w @ (When::Now | When::Reset) if !def.target.in_block() => {
            opt.running = to;
            super::ours(def.target, to.map(|i| def.choices[i].value));
            if w == When::Now { "at once, by the layer" } else { "at the title's frame reset, which the layer asks for" }
                .to_owned()
        }
        w @ (When::Now | When::Reset) => {
            opt.queued = Some(to);
            QUEUED.store(true, std::sync::atomic::Ordering::Release);
            if w == When::Now { "at once" } else { "at once, by the title's frame reset" }.to_owned()
        }
        When::Start(why) => format!("at the next start ({why})"),
    };
    println!(
        "settings       menu: {} {} -> {}, {when}; {saved}",
        def.key,
        was,
        opt.text(to)
    );
}

/// Keep Latin words together and allow breaks between Chinese characters.
/// Leave closing punctuation on the same line as the preceding character.
fn wrap(mut text: &str, width: usize) -> Vec<String> {
    let mut lines = Vec::new();
    text = text.trim();
    while !text.is_empty() {
        let (mut used, mut last_break) = (0, 0);
        let mut end = text.len();
        let mut previous = ' ';
        for (i, ch) in text.char_indices() {
            if (ch.is_whitespace() || !ch.is_ascii() || !previous.is_ascii())
                && !"，。！？、）」".contains(ch) && !"（「".contains(previous)
            {
                last_break = i;
            }
            used += if ch.is_ascii() { 1 } else { 2 };
            if used > width && i > 0 {
                end = if last_break > 0 { last_break } else { i };
                break;
            }
            previous = ch;
        }
        lines.push(text[..end].trim_end().to_owned());
        text = text[end..].trim_start();
    }
    lines
}

fn status_line(text: String, keep_tail: bool) -> String {
    let width = COLUMNS - 2;
    if overlay::text_columns(&text) <= width {
        return text;
    }
    if keep_tail {
        let mut used = 3;
        for (i, ch) in text.char_indices().rev() {
            used += if ch.is_ascii() { 1 } else { 2 };
            if used > width {
                return format!("...{}", &text[i + ch.len_utf8()..]);
            }
        }
    }
    let mut used = 3;
    for (i, ch) in text.char_indices() {
        used += if ch.is_ascii() { 1 } else { 2 };
        if used > width {
            return format!("{}...", &text[..i]);
        }
    }
    text
}

fn effect_text(when: When) -> String {
    if !overlay::simplified_chinese() {
        return file::when(when);
    }
    match when {
        When::Now => "立即生效。".into(),
        When::Reset => "立即生效，游戏会重新创建渲染资源。".into(),
        When::Start(why) => format!("下次启动生效（{}）。", zh::reason(why)),
    }
}

fn live_status(def: &larp_game::settings::Setting) -> String {
    let status = super::ours_status(def);
    if overlay::simplified_chinese() { zh::status(&status) } else { status }
}

fn span(column: u16, text: impl Into<String>, tone: Tone) -> Span {
    Span { column, text: text.into(), tone }
}

fn row(band: Band, spans: Vec<Span>) -> Row {
    Row { band, spans }
}

fn rule() -> Row {
    row(Band::Rule, Vec::new())
}

fn when_text(when: When) -> (&'static str, Tone) {
    match when {
        When::Now => ("now", Tone::Now),
        When::Reset => ("now, resets", Tone::Now),
        When::Start(_) => ("next start", Tone::Later),
    }
}

fn title_bar(page: usize) -> Row {
    let mut title = vec![span(1, tr("Settings", "设置"), Tone::Heading)];
    let pages = if overlay::simplified_chinese() { PAGE_NAMES_ZH } else { PAGE_NAMES };
    // The overlay draws each tab in nine columns, with an underline for the active one.
    let first = COLUMNS - PAGE_COUNT as u16 * 10;
    for (i, name) in pages.iter().enumerate() {
        let tone = if i == page { Tone::Value } else { Tone::Dim };
        title.push(span(first + i as u16 * 10, *name, tone));
    }
    row(Band::Title, title)
}

fn timing(when: &'static str) -> &'static str {
    if !overlay::simplified_chinese() {
        return when;
    }
    match when {
        "now" => "立即生效",
        "now, resets" => "立即重置渲染",
        "next start" => "下次启动",
        "rebind" => "改键",
        _ => when,
    }
}

/// A known default can be toggled directly. Left/right still cycles through
/// the original default, off and on. Never infer this from translated text.
fn switch_value(opt: &Opt, value: Pick) -> Option<bool> {
    let [off, on] = opt.def.choices else { return None };
    if off.text != "off" || on.text != "on" || opt.env.is_some() {
        return None;
    }
    if let Some(i) = value {
        return Some(i == 1);
    }
    match opt.def.target.layer_default() {
        Some("on") => Some(true),
        Some("off") => Some(false),
        _ => opt.title.and_then(|v| opt.def.choices.iter().position(|c| (c.value - v).abs() < 1e-4)).map(|i| i == 1),
    }
}

/// The track already shows on/off. Only the source and pending changes
/// need text, so an explicit choice stays distinct from the same default.
fn switch_caption(source: Option<&str>, editing: bool) -> String {
    let preview = tr("Preview", "预览");
    match (source, editing) {
        (Some(source), true) => format!("{preview}  {source}"),
        (Some(source), false) => source.to_owned(),
        (None, true) => preview.to_owned(),
        (None, false) => String::new(),
    }
}

fn setting_row(selected: bool, editing: bool, toggle: Option<bool>, spans: Vec<Span>) -> Row {
    row(Band::Setting { selected, editing, toggle }, spans)
}

fn shortcuts(hints: &[(&str, &str)]) -> Row {
    let spans = hints.iter().flat_map(|&(key, action)| {
        let (key, action) = if overlay::simplified_chinese() {
            zh::shortcut(key, action)
        } else {
            (key, action)
        };
        [span(0, key, Tone::Heading), span(0, action, Tone::Dim)]
    }).collect();
    row(Band::Hints, spans)
}

fn navigation_hints(action: &str, editing: bool) -> Row {
    let mut hints = vec![("Up/Down", "move")];
    if matches!(action, "edit" | "toggle") {
        hints.push(("Left/Right", "preview"));
    }
    if !action.is_empty() {
        hints.push(("A/Enter", if editing { "save" } else { action }));
    }
    hints.push(("LB/RB/Tab", "page"));
    hints.push(("B/Esc/Backspace", if editing { "cancel" } else { "back" }));
    hints.push(("F10", "hide"));
    shortcuts(&hints)
}

/// Where the `Limiter:` row's text starts: after its label, the text has
/// [`advisor::SUMMARY_MOST`] columns.
const LIMITER_AT: u16 = 10;

/// What limits the frame rate now (`larp_gpu::overlay::advisor`), under
/// the title on every page, so opening F10 says what to change.
fn limiter_row() -> Row {
    let (text, tone) = advisor::limiter();
    row(Band::Plain, vec![span(1, tr("Limiter:", "性能瓶颈"), Tone::Dim), span(LIMITER_AT, text, tone)])
}

fn control_row_view(
    s: &State,
    r: ControlRow,
) -> (&'static str, String, &'static str, &'static str) {
    let (label, value, when, about) = match r {
        ControlRow::PadSetting(o) => {
            let opt = &s.opts[o];
            let (label, about) = description(opt);
            return (
                label,
                display_value(opt, opt.wanted),
                when_text(opt.when(s.live)).0,
                about,
            );
        }
        ControlRow::AimSensitivity => (
            "Aim sensitivity",
            format!("{:.4}", mnk::aim_sensitivity()),
            "now",
            "1:1 native mouse sensitivity (rad/count). Hotkeys: [ / ] adjust live.",
        ),
        ControlRow::StickSensitivity => (
            "Mouse stick sensitivity",
            format!("{:.3}", mnk::stick_sensitivity()),
            "now",
            "Mouse-to-right-stick speed (used on weapon wheel and Alt RightStickMouse).",
        ),
        ControlRow::InvertY => (
            "Invert Y",
            if mnk::invert_y() { "on" } else { "off" }.to_owned(),
            "now",
            "Invert vertical 1:1 mouse aiming.",
        ),
        ControlRow::SprintMode => (
            "Sprint mode",
            mnk::sprint_mode().as_str().to_owned(),
            "now",
            "Optional Auto-Sprint mode: tap (auto-tap A), holda (hold A), click/hold (LS for Standard FPS).",
        ),
        ControlRow::KeyboardDriving => (
            "Keyboard driving",
            if mnk::keyboard_driving_setting() { "on" } else { "off" }.to_owned(),
            "now",
            "W/S gas/brake or throttle, Shift/Ctrl lean or pitch, Space handbrake/boat jump, Q/E yaw, G gear. F5 toggles.",
        ),
        ControlRow::VehicleAutoCenter => (
            "Vehicle auto-center",
            match mnk::vehicle_auto_center_mode() {
                AutoCenterMode::Off => "off",
                AutoCenterMode::Auto => "auto (1.5s)",
                AutoCenterMode::On => "on",
            }
            .to_owned(),
            if crate::vehicle::auto_center_hook_active() { "now" } else { "next start" },
            "Vehicle follow camera: auto (1.5s mouse hold), off (never), or on (stock). F8 cycles live.",
        ),
        ControlRow::NativeActions => (
            "Native PC actions",
            if mnk::native_actions_enabled() { "on" } else { "off" }.to_owned(),
            "now",
            "Direct PC native controls: wheel weapon switch, H headlights, G quick-throw, X shoulder, Ctrl dive, RMB car aim.",
        ),
        ControlRow::WheelWeaponSwitch => (
            "Wheel weapon switch",
            if mnk::wheel_weapon_switch_enabled() { "on" } else { "off" }.to_owned(),
            "now",
            "Scroll wheel cycles weapons on foot and items inside Weapon Wheel (Map zoom and Menus unaffected).",
        ),
        ControlRow::AutoPadLayout => (
            "Automatic controller layout",
            if mnk::auto_pad_layout_enabled() { "on" } else { "off" }.to_owned(),
            "now",
            "Adapt on-foot keys to the controller layout. Turn off to send the buttons you mapped.",
        ),
        ControlRow::PromptStyle => (
            "Button prompts",
            mnk::prompt_mode().as_str().to_owned(),
            "next start",
            "On-screen icon style: auto (PC key caps with bindings.ini), keys, xbox, or playstation.",
        ),
        ControlRow::Bind(i) => {
            let m = mnk::CONTROLS[i];
            (m.label, mnk::format_binding(m.key), "rebind", m.about)
        }
        ControlRow::ResetDefaults => (
            "Reset Mouse & Keyboard",
            "A / Enter".to_owned(),
            "now",
            "Restore all default Mouse & Keyboard settings and bindings in bindings.ini.",
        ),
    };
    if overlay::simplified_chinese() && let Some((label, about)) = zh::control(r) {
        let value = if matches!(r, ControlRow::Bind(_)) { zh::keys(&value) } else { zh::choice(&value).to_owned() };
        return (label, value, when, about);
    }
    (label, value, when, about)
}

fn show_controls(s: &State) {
    let list = control_rows(s);
    let at = s.menu.cursor[CONTROLS_PAGE].min(list.len().saturating_sub(1));
    let top = s.menu.top[CONTROLS_PAGE];
    let mut rows = Vec::new();
    rows.push(title_bar(CONTROLS_PAGE));
    rows.push(limiter_row());
    rows.push(row(
        Band::Plain,
        vec![
            span(
                1,
                tr(
                    "Controller and Mouse & Keyboard (use Classic for mouse input).",
                    "手柄和键鼠设置。使用鼠标时，请在游戏内选择「经典」手柄预设。",
                ),
                Tone::Dim,
            ),
            span(WHEN_AT + 6, format!("{}/{}", at + 1, list.len()), Tone::Dim),
        ],
    ));
    rows.push(rule());

    for slot in 0..VISIBLE {
        let Some(&item) = list.get(top + slot) else {
            rows.push(setting_row(false, false, None, Vec::new()));
            continue;
        };
        let selected = top + slot == at;
        let (label, value, when, _) = control_row_view(s, item);
        let label_tone = if selected { Tone::Heading } else { Tone::Text };
        let when_tone = match when {
            "next start" => Tone::Later,
            "rebind" => Tone::Dim,
            _ => Tone::Now,
        };
        let mut spans = vec![span(LABEL_AT, label, label_tone)];
        if selected && s.menu.rebind.is_some() {
            spans.push(span(VALUE_AT, tr("Press key...", "请按键盘键或鼠标键..."), Tone::Later));
            spans.push(span(WHEN_AT, tr("listening", "等待输入"), Tone::Later));
        } else if selected && s.menu.confirm_reset {
            spans.push(span(
                VALUE_AT,
                tr("Reset Mouse & Keyboard?", "确认重置键鼠设置？"),
                Tone::Later,
            ));
            spans.push(span(WHEN_AT, tr("confirm", "等待确认"), Tone::Later));
        } else if let Some(e) = s.menu.edit.filter(|_| selected) {
            let value = match item {
                ControlRow::PadSetting(o) => display_value(&s.opts[o], pick(e)),
                _ => control_choice_text(item, e),
            };
            spans.push(span(VALUE_AT, tr(&value, zh::choice(&value)), Tone::Value));
            spans.push(span(WHEN_AT, timing(when), when_tone));
        } else {
            spans.push(span(VALUE_AT, value, Tone::Value));
            spans.push(span(WHEN_AT, timing(when), when_tone));
        }
        let editing = selected && (s.menu.edit.is_some() || s.menu.rebind.is_some() || s.menu.confirm_reset);
        let toggle = (control_choice_count(item) == 2)
            .then(|| s.menu.edit.filter(|_| selected).unwrap_or_else(|| control_current_idx(item)) == 1);
        if toggle.is_some() {
            spans[1].text = switch_caption(None, editing);
        }
        rows.push(setting_row(selected, editing, toggle, spans));
    }

    rows.push(rule());
    let (_, _, current_when, about_text) = control_row_view(s, list[at]);
    let mut about = wrap(about_text, (COLUMNS - 2) as usize);
    about.resize(ABOUT_ROWS, String::new());
    for line in about.into_iter().take(ABOUT_ROWS) {
        rows.push(row(Band::Plain, vec![span(1, line, Tone::Text)]));
    }

    let pad = match list.get(at) {
        Some(&ControlRow::PadSetting(o)) => Some(&s.opts[o]),
        _ => None,
    };
    let effect_text = if pad.is_some() {
        tr(
            "Saved to settings.ini. Applies during gameplay. Menus always use the original stick response.",
            "保存到 settings.ini，在游戏中生效。菜单始终使用原有的摇杆响应。",
        )
        .to_owned()
    } else if s.menu.confirm_reset {
        tr("This replaces every key binding and mouse setting. Confirm again to reset.",
           "所有按键绑定和鼠标设置都将被覆盖。再次确认后恢复默认。").to_owned()
    } else if s.menu.rebind.is_some() {
        tr(
            "Press a key or Mouse1..Mouse5 to bind. Press Esc or gamepad B to cancel. Delete clears.",
            "按键盘键或鼠标键 1 至 5 进行绑定。按 Esc 或手柄 B 取消，按 Delete 清除。",
        )
        .to_owned()
    } else if let Some(ControlRow::Bind(i)) = list.get(at).copied() {
        let default = mnk::CONTROLS[i].default_text;
        if overlay::simplified_chinese() {
            format!("默认绑定为 {}。立即生效并保存到 bindings.ini。", zh::keys(default))
        } else {
            format!("Default: {default}. Applies immediately and saves to bindings.ini.")
        }
    } else if overlay::simplified_chinese() {
        let when = if current_when == "next start" { "下次启动生效" } else { "立即生效" };
        format!("保存到 bindings.ini，{when}。F5 切换步行模式，F6 切换光标锁定，F8 切换镜头回正，按 [ 或 ] 调整灵敏度。")
    } else {
        "Applies immediately and saves to bindings.ini. Hotkeys: F5 on-foot, F6 cursor, F8 auto-center, [/] sens.".to_owned()
    };
    let effect_tone = if s.menu.confirm_reset || s.menu.rebind.is_some() || current_when == "next start" { Tone::Later } else { Tone::Now };
    let mut effect = wrap(&effect_text, (COLUMNS - 2) as usize);
    effect.resize(EFFECT_ROWS, String::new());
    for line in effect.into_iter().take(EFFECT_ROWS) {
        rows.push(row(
            Band::Plain,
            vec![span(1, line, effect_tone)],
        ));
    }

    let status = match (&s.menu.note, pad, mnk::bindings_path()) {
        (Some(note), _, _) => status_line(note.clone(), false),
        (None, Some(o), _) => status_line(live_status(o.def), false),
        (None, None, Some(p)) => status_line(
            format!("{}{}", tr("File: ", "文件路径 "), p.display()),
            true,
        ),
        (None, None, None) => tr(
            "Inactive: Mouse & Keyboard disabled (LARP_MNK=0, Enabled=0, or invalid bindings.ini).",
            "键鼠未启用（LARP_MNK=0、Enabled=0 或 bindings.ini 格式有误）。",
        ).to_owned(),
    };
    rows.push(row(Band::Plain, vec![span(1, status, Tone::Later)]));
    rows.push(rule());
    let hints = if s.menu.rebind.is_some() {
        shortcuts(&[
            ("Key/Mouse1-5", "bind"),
            ("B/Esc", "cancel"),
            ("Delete", "clear"),
            ("F10", "hide"),
        ])
    } else {
        let action = match list[at] {
            ControlRow::PadSetting(_) => "edit",
            _ if !mnk::enabled() => "",
            ControlRow::Bind(_) => "rebind",
            ControlRow::ResetDefaults if s.menu.confirm_reset => "reset",
            ControlRow::ResetDefaults => "review",
            item if control_choice_count(item) == 2 => "toggle",
            _ => "edit",
        };
        navigation_hints(action, s.menu.edit.is_some() || s.menu.confirm_reset)
    };
    rows.push(hints);
    overlay::show(Panel { columns: COLUMNS, rows });
}

/// The panel for the menu as it stands, shown from the next present.
fn show(s: &mut State) {
    let page = s.menu.page;
    s.menu.limiter_seen = advisor::generation();
    let mut previous = s.menu.slider.take();
    if page == CONTROLS_PAGE {
        show_controls(s);
        return;
    }
    let list = on_page(s, page);
    let at = s.menu.cursor[page].min(list.len().saturating_sub(1));
    let top = s.menu.top[page];
    let mut rows = Vec::new();
    rows.push(title_bar(page));
    rows.push(limiter_row());
    let about_page = match page {
        PICTURE_PAGE => tr("Display, performance, upscaling, and world density.", "调整显示、性能、超分辨率和场景密度。"),
        HDR_FX_PAGE => tr("HDR, camera, screen effects, and overlay options.", "调整 HDR、镜头、画面特效和悬浮面板。"),
        UNTESTED_PAGE => tr("Read by the title; their effect on this host is not known.", "游戏会读取这些设置，实际效果尚未在本机验证。"),
        _ => unreachable!("Controls has its own panel"),
    };
    rows.push(row(
        Band::Plain,
        vec![
            span(1, about_page, Tone::Dim),
            span(WHEN_AT + 6, format!("{}/{}", at + 1, list.len()), Tone::Dim),
        ],
    ));
    rows.push(rule());
    for slot in 0..VISIBLE {
        let Some(&o) = list.get(top + slot) else {
            rows.push(setting_row(false, false, None, Vec::new()));
            continue;
        };
        let opt = &s.opts[o];
        let selected = top + slot == at;
        if opt.def.target == Target::FirstPersonFov {
            let edit = s.menu.edit.filter(|_| selected);
            rows.push(fov::row(opt, selected, edit));
            if selected || s.menu.edit.is_none() {
                s.menu.slider = Some(previous.take().unwrap_or_else(|| fov::Slider::new(top + slot, o)));
            }
            continue;
        }
        let label_tone = if selected { Tone::Heading } else { Tone::Text };
        let mut spans = vec![span(LABEL_AT, description(opt).0, label_tone)];
        match (&opt.env, s.menu.edit.filter(|_| selected)) {
            (Some((text, _)), _) => {
                let value = if overlay::simplified_chinese() {
                    zh::choice(&text.trim().to_ascii_lowercase()).to_owned()
                } else {
                    text.clone()
                };
                spans.push(span(VALUE_AT, value, Tone::Fixed));
                spans.push(span(WHEN_AT, tr("environment", "环境变量"), Tone::Fixed));
            }
            (None, Some(e)) => {
                spans.push(span(
                    VALUE_AT,
                    display_value(opt, pick(e)),
                    Tone::Value,
                ));
                let (w, t) = when_text(opt.when(s.live));
                spans.push(span(WHEN_AT, timing(w), t));
            }
            (None, None) => {
                spans.push(span(VALUE_AT, display_value(opt, opt.wanted), Tone::Value));
                let (w, t) = when_text(opt.when(s.live));
                spans.push(span(WHEN_AT, timing(w), t));
            }
        }
        let editing = selected && s.menu.edit.is_some();
        let value = s.menu.edit.filter(|_| selected).map_or(opt.wanted, pick);
        let toggle = switch_value(opt, value);
        if toggle.is_some() {
            let source = value.is_none().then(|| {
                if opt.def.target.layer_default().is_some() { tr("Default", "默认") } else { tr("Game value", "游戏原值") }
            });
            spans[1].text = switch_caption(source, editing);
        }
        rows.push(setting_row(selected, editing, toggle, spans));
    }
    rows.push(rule());
    let selected = list.get(at).map(|&o| &s.opts[o]);
    let mut about = selected.map_or_else(Vec::new, |o| wrap(description(o).1, (COLUMNS - 2) as usize));
    about.resize(ABOUT_ROWS, String::new());
    for line in about.into_iter().take(ABOUT_ROWS) {
        rows.push(row(Band::Plain, vec![span(1, line, Tone::Text)]));
    }
    let (effect, effect_tone, state_line) = match selected {
        Some(o) => match (&o.env, o.def.env) {
            (Some((text, _)), Some(var)) => (
                if overlay::simplified_chinese() {
                    format!("由环境变量 {var}={text} 锁定，配置文件中的值不生效。")
                } else {
                    format!("Fixed by {var}={text} in the environment; the file's value is not used.")
                },
                Tone::Fixed,
                if o.def.target == Target::UpscalerScale {
                    live_status(o.def)
                } else {
                    String::new()
                },
            ),
            _ => {
                let when = o.when(s.live);
                let tone = if matches!(when, When::Now | When::Reset) {
                    Tone::Now
                } else {
                    Tone::Later
                };
                let running = if o.wanted != o.running && !matches!(when, When::Now | When::Reset) {
                    if overlay::simplified_chinese() {
                        format!("本次运行使用{}。", display_value(o, o.running))
                    } else {
                        format!("This run: {}.", o.text(o.running))
                    }
                } else {
                    live_status(o.def)
                };
                (effect_text(when), tone, running)
            }
        },
        None => (String::new(), Tone::Dim, String::new()),
    };
    let mut effect = wrap(&effect, (COLUMNS - 2) as usize);
    effect.resize(EFFECT_ROWS, String::new());
    for line in effect.into_iter().take(EFFECT_ROWS) {
        rows.push(row(Band::Plain, vec![span(1, line, effect_tone)]));
    }
    let line = status_line(s.menu.note.clone().unwrap_or(state_line), false);
    rows.push(row(Band::Plain, vec![span(1, line, Tone::Later)]));
    if s.menu.note.is_none() && s.manager.is_none() && selected.is_some_and(|o| o.def.target.in_block()) {
        let last = rows.len() - 1;
        rows[last] = row(
            Band::Plain,
            vec![span(
                1,
                tr("No hooks for this build: the title's settings are not changed.", "当前版本不支持修改游戏设置，游戏原值保持不变。"),
                Tone::Fixed,
            )],
        );
    }
    rows.push(rule());
    let action = match selected {
        Some(o) if o.env.is_none() && switch_value(o, o.wanted).is_some() => "toggle",
        Some(o) if o.env.is_none() => "edit",
        _ => "",
    };
    rows.push(navigation_hints(action, s.menu.edit.is_some()));
    overlay::show(Panel {
        columns: COLUMNS,
        rows,
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    pub(super) fn open_menu() -> State {
        State {
            path: Default::default(),
            file: file::File::parse(""),
            opts: Vec::new(),
            menu: Menu { open: true, ..Menu::default() },
            manager: None,
            live: false,
            applied: false,
        }
    }

    fn menu_with_options() -> State {
        let mut s = open_menu();
        s.opts = crate::settings::options(&s.path, &s.file);
        s
    }

    #[test]
    fn picture_hdr_fx_and_controls_partition_the_visible_picture_settings() {
        let s = menu_with_options();
        let keys = |page| {
            on_page(&s, page).into_iter().map(|i| s.opts[i].def.key).collect::<Vec<_>>()
        };
        let visible = |page| {
            larp_game::settings::SETTINGS.iter()
                .filter(|def| def.page == page && !def.at_launch() && !def.ini_only())
                .map(|def| def.key)
                .collect::<Vec<_>>()
        };
        let picture = keys(PICTURE_PAGE);
        let fx = keys(HDR_FX_PAGE);
        let controls = keys(CONTROLS_PAGE);
        let mut actual = [picture.as_slice(), fx.as_slice(), controls.as_slice()].concat();
        let mut expected = visible(Page::Picture);
        actual.sort_unstable();
        expected.sort_unstable();
        assert_eq!(actual, expected);
        assert!(actual.windows(2).all(|pair| pair[0] != pair[1]));
        assert_eq!(keys(UNTESTED_PAGE), visible(Page::Untested));
        assert_eq!(
            controls,
            [
                "left_stick_sensitivity",
                "left_stick_curve",
                "right_stick_sensitivity",
                "right_stick_curve",
            ]
        );

        assert!(picture.starts_with(&["display_mode", "frame_rate", "upscaler", "upscaler_mode"]));
        assert!(!picture.iter().any(|key| key.starts_with("hdr")));
        for key in ["ray_reconstruction", "frame_generation", "reflex"] {
            assert!(picture[..VISIBLE].contains(&key), "{key}");
        }
        assert!(fx.starts_with(&[
            "hdr", "hdr_peak_brightness", "hdr_black_level", "hdr_brightness", "hdr_paper_white",
        ]));
        for key in [
            "gamma", "first_person", "first_person_fov", "depth_of_field", "vignette",
            "aim_vignette", "dark_edges", "heat_haze", "motion_blur", "motion_blur_limit",
            "motion_blur_scale", "scaling_mode", "taa", "sync_interval", "rain_fix",
            "panel_scale", "perf_alerts",
        ] {
            assert!(fx.contains(&key), "{key}");
        }
        assert_eq!(picture_page("future_picture_option"), PICTURE_PAGE);
    }

    #[test]
    fn title_tabs_fit_with_room_between_spans_on_every_page() {
        let names = if overlay::simplified_chinese() { PAGE_NAMES_ZH } else { PAGE_NAMES };
        for page in 0..names.len() {
            let title = title_bar(page);
            assert_eq!(title.spans.len(), names.len() + 1);
            assert_eq!(title.spans[0].text, tr("Settings", "设置"));
            let mut end = 0;
            for span in &title.spans {
                assert!(span.column > end, "{span:?}");
                end = span.column + overlay::text_columns(&span.text);
                assert!(end < COLUMNS, "{span:?}");
            }
            for (i, name) in names.iter().enumerate() {
                let tab = &title.spans[i + 1];
                assert_eq!(tab.text, *name);
                assert_eq!(tab.tone, if i == page { Tone::Value } else { Tone::Dim });
                assert!(overlay::text_columns(PAGE_NAMES[i]) <= 9);
                assert!(overlay::text_columns(PAGE_NAMES_ZH[i]) <= 9);
                assert!(tab.column + 9 < COLUMNS);
            }
        }
    }

    #[test]
    fn page_keys_wrap_and_preserve_scroll_positions() {
        let mut s = menu_with_options();
        assert_eq!(s.menu.page, 0);
        for page in 0..PAGE_COUNT {
            assert_eq!(s.menu.page, page);
            assert_eq!((s.menu.cursor[page], s.menu.top[page]), (0, 0));
            act_on(&mut s, UP);
            assert!(s.menu.top[page] > 0);
            act_on(&mut s, NEXT_PAGE);
        }
        assert_eq!(s.menu.page, 0);
        let positions = (s.menu.cursor, s.menu.top);
        for (action, order) in [
            (PREV_PAGE, [3, 2, 1, 0]),
            (NEXT_PAGE, [1, 2, 3, 0]),
        ] {
            for page in order {
                act_on(&mut s, action);
                assert_eq!(s.menu.page, page);
                assert_eq!((s.menu.cursor, s.menu.top), positions);
            }
        }
    }

    #[test]
    fn fov_slider_activates_only_on_hdr_fx_while_its_row_is_visible() {
        let mut s = menu_with_options();
        show(&mut s);
        assert!(s.menu.slider.is_none());
        act_on(&mut s, NEXT_PAGE);
        show(&mut s);
        assert_eq!(s.menu.page, HDR_FX_PAGE);
        assert!(s.menu.slider.is_some());
        let row = on_page(&s, HDR_FX_PAGE)
            .iter()
            .position(|&i| s.opts[i].def.target == Target::FirstPersonFov)
            .unwrap();
        // Wrapping to the last row scrolls the slider out of mouse reach.
        act_on(&mut s, UP);
        show(&mut s);
        assert!(s.menu.top[HDR_FX_PAGE] > row);
        assert!(s.menu.slider.is_none());
        act_on(&mut s, DOWN);
        for _ in 0..row {
            act_on(&mut s, DOWN);
        }
        act_on(&mut s, CONFIRM);
        show(&mut s);
        assert!(s.menu.slider.is_some() && s.menu.edit.is_some());
        act_on(&mut s, CONFIRM);
        act_on(&mut s, NEXT_PAGE);
        show(&mut s);
        assert!(s.menu.slider.is_none());
        act_on(&mut s, PREV_PAGE);
        show(&mut s);
        assert_eq!(s.menu.cursor[HDR_FX_PAGE], row);
        assert!(s.menu.slider.is_some());
        overlay::hide();
    }

    #[test]
    fn chinese_descriptions_and_values_fit_the_menu() {
        let width = usize::from(COLUMNS - 2);
        let check = |name: &str, (label, about): (&str, &str)| {
            assert!(overlay::text_columns(label) < VALUE_AT - LABEL_AT, "{name}: {label}");
            assert!(!about.is_ascii(), "{name}");
            let lines = wrap(about, width);
            assert!(lines.len() <= ABOUT_ROWS, "{name}: {lines:?}");
            assert!(lines.iter().all(|s| usize::from(overlay::text_columns(s)) <= width));
            assert_eq!(lines.concat().replace(' ', ""), about.replace(' ', ""), "{name}");
        };
        for def in larp_game::settings::SETTINGS {
            check(def.key, zh::setting(def.key).expect(def.key));
            for c in def.choices {
                let display = zh::choice(c.text);
                if c.text.starts_with(|c: char| c.is_ascii_alphabetic()) {
                    assert_ne!(c.text, display, "{}", def.key);
                }
                assert!(overlay::text_columns(display) < WHEN_AT - VALUE_AT, "{}", def.key);
            }
            if let When::Start(reason) = def.when {
                assert_ne!(reason, zh::reason(reason));
                assert!(wrap(zh::reason(reason), width).len() <= EFFECT_ROWS);
            }
        }
        for row in control_rows(&open_menu()) {
            check(&format!("{row:?}"), zh::control(row).unwrap());
            for i in 0..control_choice_count(row) {
                let raw = control_choice_text(row, i);
                if !raw.starts_with(|c: char| c.is_ascii_digit()) {
                    assert_ne!(raw, zh::choice(&raw), "{row:?}");
                }
            }
        }
        for m in mnk::CONTROLS {
            assert!(overlay::text_columns(&zh::keys(m.default_text)) < WHEN_AT - VALUE_AT, "{}", m.key);
        }
    }

    #[test]
    fn chinese_status_keeps_numbers_driver_details_and_path_tail() {
        let status = zh::status("DLSS 3x configured, recent average 2.8x. 4x requested, cap 3x.");
        for part in ["DLSS 3x", "2.8x", "4x", "上限 3x"] {
            assert!(status.contains(part), "{status}");
        }
        assert!(zh::status("DLSS error 0x1234.").contains("0x1234"));
        let missing = zh::status("nvngx_latewarp.dll missing. Use Launcher > Get Runtimes or dlss/.");
        assert!(missing.contains("nvngx_latewarp.dll") && missing.contains("运行库"));
        assert!(overlay::text_columns(&missing) <= COLUMNS - 2);
        assert_eq!(zh::keys("Shift, Mouse4"), "Shift、鼠标键 4");
        let path = format!("{}bindings.ini", "设置/".repeat(30));
        let line = status_line(path, true);
        assert!(line.ends_with("bindings.ini") && overlay::text_columns(&line) <= COLUMNS - 2);
        assert_eq!(wrap("设置 DLSS 画面", 6), ["设置", "DLSS", "画面"]);
        assert_eq!(wrap("设置画面。", 8), ["设置画", "面。"]);
    }

    #[test]
    fn horizontal_preview_does_not_save_and_backspace_returns_without_repeating() {
        let mut s = open_menu();
        let def = larp_game::settings::SETTINGS.iter().find(|d| d.key == "reflection_quality").unwrap();
        s.menu.page = UNTESTED_PAGE;
        s.opts.push(Opt {
            def, wanted: None, running: None, queued: None, title: None, env: None,
        });
        act_on(&mut s, RIGHT);
        assert_eq!(s.menu.page, UNTESTED_PAGE);
        assert_eq!(s.menu.edit, Some(1));
        assert!(s.opts[0].wanted.is_none());
        s.menu.held = RIGHT;
        s.menu.repeat = Some((RIGHT, Instant::now()));
        assert!(poll(&mut s, RIGHT, true, &[0x08]));
        assert!(s.menu.repeat.is_none());
        assert!(s.menu.open && s.menu.edit.is_none());
        assert!(poll(&mut s, 0, true, &[0x08]));
        assert!(s.menu.open);
        assert!(poll(&mut s, 0, false, &[]));
        act_on(&mut s, LEFT);
        assert_eq!(s.menu.edit, Some(def.choices.len()));
        act_on(&mut s, NEXT_PAGE);
        assert_eq!(s.menu.page, CONTROLS_PAGE);
        assert!(s.menu.edit.is_none() && s.opts[0].wanted.is_none());
        assert!(poll(&mut s, 0, true, &[0x08]));
        assert!(!s.menu.open);
        assert!(!poll(&mut s, 0, false, &[]));
        let mut rb = Rebind { control_idx: 0, wait_release: false, ignored: Vec::new() };
        assert_eq!(rb.next_key(&[0x08]), Some(0x08));
    }

    #[test]
    fn capture_ui_switches_only_label_previews_and_inherited_values() {
        let preview = tr("Preview", "预览");
        assert_eq!(switch_caption(None, false), "");
        assert_eq!(switch_caption(None, true), preview);
        for source in [tr("Default", "默认"), tr("Game value", "游戏原值")] {
            assert_eq!(switch_caption(Some(source), false), source);
            assert_eq!(switch_caption(Some(source), true), format!("{preview}  {source}"));
        }
    }

    #[test]
    fn switches_keep_default_labels_and_exclude_locked_or_multi_choice_values() {
        let mut opt = Opt {
            def: larp_game::settings::SETTINGS.iter().find(|d| d.key == "hdr").unwrap(),
            wanted: None, running: None, queued: None, title: None, env: None,
        };
        assert_eq!(switch_value(&opt, None), Some(false));
        assert_eq!(display_value(&opt, None), tr("default (off)", "默认（关闭）"));
        assert_eq!(switch_value(&opt, Some(1)), Some(true));
        opt.env = Some(("off".into(), 0.0));
        assert_eq!(switch_value(&opt, Some(1)), None);
        opt.env = None;
        for (key, expected) in [("reflex", None), ("display_mode", None), ("depth_of_field", Some(true))] {
            opt.def = larp_game::settings::SETTINGS.iter().find(|d| d.key == key).unwrap();
            assert_eq!(switch_value(&opt, None), expected);
        }
        opt.def = larp_game::settings::SETTINGS.iter().find(|d| d.key == "motion_blur").unwrap();
        assert_eq!(switch_value(&opt, None), None);
        opt.title = Some(1.0);
        assert_eq!(switch_value(&opt, None), Some(true));
        assert_eq!(display_value(&opt, None), tr("title (on)", "游戏原值（开启）"));
    }

    #[test]
    fn controller_rows_save_cancel_and_reset_without_mouse_or_keyboard() {
        // Keep live stick settings, bindings and the overlay private to this test.
        const CHILD: &str = "LARP_TEST_PAD_MENU";
        if std::env::var_os(CHILD).is_none() {
            let output = std::process::Command::new(std::env::current_exe().unwrap())
                .args([
                    "--exact",
                    std::thread::current().name().unwrap(),
                    "--nocapture",
                ])
                .env(CHILD, "1")
                .env("LARP_MNK", "0")
                .output()
                .unwrap();
            let stdout = String::from_utf8_lossy(&output.stdout);
            assert!(
                output.status.success() && stdout.contains("1 passed;"),
                "{stdout}{}",
                String::from_utf8_lossy(&output.stderr)
            );
            return;
        }
        assert!(!mnk::enabled());
        let mut s = menu_with_options();
        s.menu.page = CONTROLS_PAGE;
        let path = std::env::temp_dir().join(format!("larp-pad-menu-{}.ini", std::process::id()));
        let text = "[picture]\n; keep\nperf_alerts = auto\n";
        std::fs::write(&path, text).unwrap();
        s.file = file::File::parse(text);
        let rows = control_rows(&s);
        let options = on_page(&s, CONTROLS_PAGE);
        assert_eq!(options.len(), 4);
        for (at, o) in options.into_iter().enumerate() {
            assert!(matches!(rows[at], ControlRow::PadSetting(i) if i == o));
            assert_eq!(s.menu.cursor[CONTROLS_PAGE], at);
            assert!(super::super::ours_status(s.opts[o].def).contains("inactive"));
            let (_, value, when, _) = control_row_view(&s, rows[at]);
            assert_eq!(value, display_value(&s.opts[o], None));
            assert_eq!(when, "now");
            act_on(&mut s, RIGHT);
            assert_eq!(s.menu.edit, Some(1));
            act_on(&mut s, BACK);
            assert!(s.menu.edit.is_none() && s.opts[o].wanted.is_none());
            act_on(&mut s, CONFIRM);
            assert_eq!(s.menu.edit, Some(0));
            act_on(&mut s, LEFT);
            let last = s.opts[o].def.choices.len();
            assert_eq!(s.menu.edit, Some(last));
            show(&mut s);
            act_on(&mut s, BACK);
            assert!(s.menu.open && s.menu.edit.is_none());
            let before = s.file.text();
            // A file cannot be its own parent directory. Saving must fail.
            s.path = path.join("settings.ini");
            for action in [CONFIRM, LEFT, CONFIRM] {
                act_on(&mut s, action);
            }
            assert!(
                s.menu
                    .note
                    .as_deref()
                    .unwrap()
                    .contains(tr("Could not save", "无法保存"))
            );
            assert_eq!((s.opts[o].wanted, s.opts[o].running), (None, None));
            assert_eq!(s.file.text(), before);
            s.path = path.clone();
            for (direction, expected) in [(LEFT, Some(last - 1)), (RIGHT, None)] {
                for action in [CONFIRM, direction, CONFIRM] {
                    act_on(&mut s, action);
                }
                assert_eq!((s.opts[o].wanted, s.opts[o].running), (expected, expected));
                assert!(s.opts[o].queued.is_none());
                let saved = std::fs::read_to_string(&path).unwrap();
                assert!(saved.contains("; keep") && saved.contains("perf_alerts = auto"));
                assert_eq!(
                    crate::settings::options(&path, &file::File::parse(&saved))[o].wanted,
                    expected
                );
            }
            act_on(&mut s, DOWN);
        }
        act_on(&mut s, CONFIRM);
        assert_eq!(s.menu.note, Some(inactive_note()));
        let first = rows
            .iter()
            .position(|row| matches!(row, ControlRow::Bind(0)))
            .unwrap();
        while s.menu.cursor[CONTROLS_PAGE] < first {
            act_on(&mut s, DOWN);
        }
        assert_eq!(s.menu.top[CONTROLS_PAGE] + VISIBLE, first + 1);
        show(&mut s);
        assert!(matches!(rows.last(), Some(ControlRow::ResetDefaults)));
        std::fs::remove_file(path).unwrap();
    }

    #[test]
    fn automatic_pad_layout_is_one_switch_outside_the_action_list() {
        let rows = control_rows(&menu_with_options());
        assert_eq!(rows.iter().filter(|r| matches!(r, ControlRow::AutoPadLayout)).count(), 1);
        assert_eq!(control_choice_count(ControlRow::AutoPadLayout), 2);
        assert_eq!(control_choice_text(ControlRow::AutoPadLayout, 0), "off");
        assert_eq!(control_choice_text(ControlRow::AutoPadLayout, 1), "on");
        assert!(!mnk::CONTROLS.iter().any(|m| m.key == "AutoPadLayout"));
    }

    #[test]
    fn close_returns_gameplay_at_the_deadline_and_tracks_only_the_original_press() {
        for (action, keys) in [(TOGGLE, &[0x79][..]), (BACK, &[0x1b][..]), (PAD_BACK, &[][..])] {
            let mut s = open_menu();
            // Controls accepts Back without a settings file or picture rows.
            s.menu.page = CONTROLS_PAGE;
            assert!(poll(&mut s, action, true, keys));
            assert!(!s.menu.open);
            assert!(poll(&mut s, action, true, keys));
            s.menu.swallow.as_mut().unwrap().deadline = Instant::now();
            let mut moving = keys.to_vec();
            moving.push(b'W');
            assert!(!poll(&mut s, action | UP, true, &moving));
            assert_eq!(s.menu.swallow.as_ref().unwrap().sources, action);
            assert!(!poll(&mut s, UP, true, b"W"));
            assert!(s.menu.swallow.is_none());
            assert!(!poll(&mut s, 0, false, &[]));
            assert!(!poll(&mut s, BACK, true, &[0x1b]));
        }
    }

    #[test]
    fn closing_back_follows_only_continuous_visible_connections() {
        use crate::modules::gameinput::back_sample;
        let sample = |reports: &[(u64, bool)]| back_sample(true, Some((1, true)), true, reports);
        let hid = sample(&[(8, true)]);
        let replaced = sample(&[(7, true), (8, false)]);
        let disconnected = sample(&[(7, true)]);
        let overlap = back_sample(false, Some((1, true)), false, &[(8, true)]);
        let host = back_sample(false, Some((1, true)), false, &[]);
        let script = back_sample(false, None, true, &[]);
        let script_on_idle_pad = back_sample(false, Some((1, false)), true, &[]);
        assert_eq!(script_on_idle_pad.held, SCRIPT_BACK);
        let both = back_sample(false, Some((1, true)), true, &[]);
        assert_eq!(hid.held, PAD_BACK << 4);
        assert_eq!(sample(&[(7, false), (8, true)]).held, 0);
        assert_eq!(both.held, PAD_BACK | SCRIPT_BACK);
        assert_eq!(overlap.held, PAD_BACK | (PAD_BACK << 4));
        let read = |s: &mut State, b: BackPads| poll_with_pad_ids(s, b.held, b.held != 0, &[], b.ids);
        for (first, next, last, taken) in [
            (hid, hid, hid, true),
            (hid, replaced, replaced, false),
            (hid, replaced, hid, false),
            (hid, disconnected, disconnected, false),
            (overlap, host, host, true),
            (overlap, hid, hid, true),
            (host, both, script, false),
            (script, both, host, false),
            (script_on_idle_pad, both, host, false),
            (both, script, script, true),
            (host, host, back_sample(false, Some((2, true)), false, &[]), false),
            (both, hid, hid, false),
        ] {
            let mut s = open_menu();
            s.menu.page = CONTROLS_PAGE;
            assert!(read(&mut s, first));
            assert!(!s.menu.open);
            s.menu.swallow.as_mut().unwrap().deadline = Instant::now() + Duration::from_secs(3600);
            assert!(read(&mut s, next));
            s.menu.swallow.as_mut().unwrap().deadline = Instant::now();
            assert!(!read(&mut s, last));
            assert_eq!(s.menu.swallow.is_some(), taken, "{first:?} -> {next:?} -> {last:?}");
        }
    }

    fn poll_back(s: &mut State, sources: u32) -> bool {
        let keys: &[u8] = if sources & BACK != 0 { &[0x1b] } else { &[] };
        poll(s, sources, sources != 0, keys)
    }

    #[test]
    fn back_handoff_without_a_neutral_poll_keeps_only_the_grace_period() {
        for (first, second) in [(BACK, PAD_BACK), (PAD_BACK, BACK), (PAD_BACK, PAD_BACK << 1)] {
            let mut s = open_menu();
            s.menu.page = CONTROLS_PAGE;
            assert!(poll_back(&mut s, first));
            assert!(!s.menu.open);
            assert!(poll_back(&mut s, second));
            s.menu.swallow.as_mut().unwrap().deadline = Instant::now();
            assert!(!poll_back(&mut s, second));
            assert!(s.menu.swallow.is_none());
        }
    }

    #[test]
    fn back_handoff_during_overlap_waits_only_for_continuous_closing_presses() {
        for (first, second) in [(BACK, PAD_BACK), (PAD_BACK, BACK), (PAD_BACK << 4, PAD_BACK << 1)] {
            let mut s = open_menu();
            s.menu.page = CONTROLS_PAGE;
            assert!(poll_back(&mut s, first));
            s.menu.swallow.as_mut().unwrap().deadline = Instant::now();
            assert!(!poll_back(&mut s, first | second));
            assert_eq!(s.menu.swallow.as_ref().unwrap().sources, first);
            assert!(!poll_back(&mut s, second));
            assert!(s.menu.swallow.is_none());

            // Both closed together. Once released, the first button cannot
            // take over again when the second is finally released.
            let mut s = open_menu();
            s.menu.page = CONTROLS_PAGE;
            assert!(poll_back(&mut s, first | second));
            s.menu.swallow.as_mut().unwrap().deadline = Instant::now();
            assert!(!poll_back(&mut s, second));
            assert!(!poll_back(&mut s, first | second));
            assert_eq!(s.menu.swallow.as_ref().unwrap().sources, second);
            assert!(!poll_back(&mut s, first));
            assert!(s.menu.swallow.is_none());
        }
    }

    #[test]
    fn back_handoff_does_not_turn_edit_cancel_into_a_second_navigation_press() {
        let mut s = open_menu();
        // Redraw an in-memory settings row without loading live bindings.
        s.opts = crate::settings::options(&s.path, &s.file);
        s.opts.retain(|o| o.def.key == "reflection_quality");
        s.menu.page = UNTESTED_PAGE;
        s.menu.edit = Some(0);
        assert!(poll_back(&mut s, PAD_BACK));
        assert!(s.menu.open && s.menu.edit.is_none());
        let mut ids = [0; BACK_PADS];
        ids[0] = 7;
        assert!(poll_with_pad_ids(&mut s, PAD_BACK, true, &[], ids));
        assert!(s.menu.open);
        assert!(poll_back(&mut s, PAD_BACK | BACK));
        assert!(poll_back(&mut s, BACK));
        assert!(s.menu.open);
        assert!(poll_back(&mut s, 0));
        assert!(poll_back(&mut s, BACK));
        assert!(!s.menu.open);
    }

    #[test]
    fn a_neutral_poll_releases_immediately_but_drift_and_unrelated_holds_are_bounded() {
        let mut s = open_menu();
        assert!(poll(&mut s, TOGGLE, true, &[0x79]));
        assert!(!poll(&mut s, 0, false, &[]));
        assert!(!poll(&mut s, 0, true, b"W"));

        // A trigger or mild drift contributes only to "anything". Larger
        // left-stick drift also contributes a menu direction.
        for (held, keys) in [(0, &[][..]), (UP, &[][..]), (0, &b"W"[..]), (BACK, &[0x1b][..])] {
            let mut s = open_menu();
            assert!(poll(&mut s, TOGGLE | held, true, &[0x79]));
            assert!(poll(&mut s, held, true, keys));
            s.menu.swallow.as_mut().unwrap().deadline = Instant::now();
            assert!(!poll(&mut s, held, true, keys));
            assert!(s.menu.swallow.is_none());
            assert!(!poll(&mut s, held, true, keys));
        }
    }

    #[test]
    fn reopening_cancels_the_previous_hold_and_a_new_back_press_is_not_the_old_one() {
        let mut s = open_menu();
        assert!(poll(&mut s, TOGGLE, true, &[0x79]));
        assert!(poll(&mut s, 0, true, &[]));
        assert!(poll(&mut s, TOGGLE, true, &[0x79]));
        assert!(s.menu.open && s.menu.swallow.is_none());
        assert!(poll(&mut s, 0, false, &[]));
        s.menu.page = CONTROLS_PAGE;
        assert!(poll(&mut s, PAD_BACK, true, &[]));
        assert!(poll(&mut s, 0, true, &[]));
        s.menu.swallow.as_mut().unwrap().deadline = Instant::now();
        assert!(!poll(&mut s, PAD_BACK, true, &[]));
    }

    #[test]
    fn pad_b_cancels_rebind_once_even_during_confirm_release() {
        for back in [PAD_BACK, PAD_BACK << (BACK_PADS - 1), SCRIPT_BACK] {
            for (wait_release, confirm) in [(true, CONFIRM), (true, 0), (false, 0)] {
                let mut s = open_menu();
                // Avoid loading the live bindings file during the redraw.
                s.menu.held = if wait_release { CONFIRM } else { 0 };
                s.menu.rebind = Some(Rebind {
                    control_idx: 0,
                    wait_release,
                    ignored: Vec::new(),
                });
                assert!(poll_back(&mut s, back | confirm));
                assert!(s.menu.open && s.menu.rebind.is_none());
                assert_eq!(
                    s.menu.note.as_deref(),
                    Some(tr("Rebind cancelled.", "已取消改键。"))
                );
                assert!(poll_back(&mut s, back));
                assert!(poll_back(&mut s, PAD_BACK));
                assert!(s.menu.open);
                assert!(poll_back(&mut s, 0));
                s.menu.page = CONTROLS_PAGE;
                assert!(poll_back(&mut s, back));
                assert!(!s.menu.open);
            }
        }
    }

    #[test]
    fn escape_cancels_even_when_confirm_releases_in_the_same_poll() {
        for confirm in [0, CONFIRM] {
            let mut s = open_menu();
            s.menu.rebind = Some(Rebind { control_idx: 0, wait_release: true, ignored: Vec::new() });
            assert!(poll(&mut s, CONFIRM, true, &[0x0d]));
            assert!(poll(&mut s, confirm | BACK, true, &[0x1b]));
            assert!(s.menu.open && s.menu.rebind.is_none());
            assert_eq!(s.menu.note.as_deref(), Some(tr("Rebind cancelled.", "已取消改键。")));
            assert!(poll(&mut s, BACK, true, &[0x1b, b'K']));
            assert!(s.menu.open && s.menu.rebind.is_none());
        }
    }

    #[test]
    fn escape_beats_a_fresh_key_and_click_on_release_or_during_rebind() {
        use windows_sys::Win32::UI::WindowsAndMessaging::WM_LBUTTONDOWN;

        // The bindings store and mouse queue are process-wide. An empty file
        // loads built-in defaults. Block the atomic writer even on regression.
        const CHILD: &str = "LARP_TEST_REBIND_ESCAPE";
        let Some(root) = std::env::var_os(CHILD) else {
            let root = std::env::temp_dir().join(format!("larp-rebind-{}", std::process::id()));
            std::fs::create_dir(&root).unwrap();
            let path = root.join("bindings.ini");
            std::fs::File::create_new(&path).unwrap();
            let blocker = path.with_extension("ini.new");
            std::fs::create_dir(&blocker).unwrap();
            let output = std::process::Command::new(std::env::current_exe().unwrap())
                .args(["--exact", std::thread::current().name().unwrap(), "--nocapture"])
                .env(CHILD, &root)
                .env("LARP_MNK", "1")
                .env("LARP_MNK_BINDINGS", &path)
                .env("LARP_DATA_DIR", &path)
                .output();
            std::fs::remove_dir(blocker).unwrap();
            std::fs::remove_file(path).unwrap();
            std::fs::remove_dir(root).unwrap();
            let output = output.unwrap();
            let stdout = String::from_utf8_lossy(&output.stdout);
            assert!(
                output.status.success() && stdout.contains("1 passed;"),
                "{stdout}{}",
                String::from_utf8_lossy(&output.stderr)
            );
            return;
        };
        let root = std::path::PathBuf::from(root);
        let path = root.join("bindings.ini");
        assert_eq!(root.parent(), Some(std::env::temp_dir().as_path()));
        assert_eq!(std::env::var_os("LARP_MNK_BINDINGS").as_deref(), Some(path.as_os_str()));
        assert!(path.is_file() && path.with_extension("ini.new").is_dir());
        assert_eq!(mnk::bindings_path(), Some(path));

        for (capturing, click, back) in [
            (false, false, BACK),
            (true, false, BACK),
            (true, true, BACK),
            (true, true, PAD_BACK),
        ] {
            let mut s = open_menu();
            s.menu.page = CONTROLS_PAGE;
            s.menu.cursor[CONTROLS_PAGE] = control_rows(&s)
                .iter()
                .position(|r| matches!(r, ControlRow::Bind(0)))
                .unwrap();
            assert!(poll(&mut s, CONFIRM, true, &[0x0d, b'W']));
            assert!(s.menu.rebind.as_ref().unwrap().wait_release);
            if capturing {
                assert!(poll(&mut s, 0, true, b"W"));
                assert!(!s.menu.rebind.as_ref().unwrap().wait_release);
            }
            if click {
                assert_eq!(mnk::window_message(std::ptr::null_mut(), WM_LBUTTONDOWN, 0, 0), Some(0));
            }
            // K precedes Escape so ordinary first-key selection would try to save.
            let keys: &[u8] = if back == BACK { b"WK\x1b" } else { b"WK" };
            assert!(poll(&mut s, back, true, keys));
            assert!(s.menu.open && s.menu.rebind.is_none());
            // A save attempt, including a failed one, reports a different note.
            assert_eq!(s.menu.note.as_deref(), Some(tr("Rebind cancelled.", "已取消改键。")));
            assert_eq!(mnk::take_rebind_mouse_vk(), None);
            assert!(poll(&mut s, back, true, keys));
            assert!(s.menu.open);

            // Start another edit without releasing W or K. Neither key nor
            // the cancelled click may complete it, even after both keys lift.
            assert!(poll(&mut s, CONFIRM, true, &[0x0d, b'W', b'K']));
            assert!(poll(&mut s, 0, true, b"WK"));
            assert!(poll(&mut s, 0, true, b"WK"));
            assert!(poll(&mut s, 0, false, &[]));
            let rb = s.menu.rebind.as_mut().unwrap();
            assert!(!rb.wait_release);
            assert_eq!(rb.next_key(b"K"), Some(b'K'));
            assert!(poll(&mut s, BACK, true, &[0x1b]));
            assert_eq!(s.menu.note.as_deref(), Some(tr("Rebind cancelled.", "已取消改键。")));
        }
    }

    #[test]
    fn rebind_ignores_preexisting_keys_and_f10_can_always_close() {
        let mut s = open_menu();
        s.menu.rebind = Some(Rebind { control_idx: 0, wait_release: true, ignored: Vec::new() });
        assert!(poll(&mut s, CONFIRM, true, &[0x0d, b'W']));
        assert!(poll(&mut s, 0, true, b"W"));
        let rb = s.menu.rebind.as_mut().unwrap();
        assert!(!rb.wait_release);
        assert_eq!(rb.next_key(b"W"), None);
        assert_eq!(rb.next_key(&[b'W', 0x10, b'K']), Some(b'K'));
        assert_eq!(rb.next_key(&[]), None);
        assert_eq!(rb.next_key(b"W"), Some(b'W'));
        // Escape cancels the rebind. A held Escape must not close the menu too.
        assert!(poll(&mut s, BACK, true, &[0x1b]));
        assert!(s.menu.open && s.menu.rebind.is_none());
        assert!(poll(&mut s, BACK, true, &[0x1b]));
        assert!(s.menu.open);
        assert!(poll(&mut s, BACK | TOGGLE, true, &[0x1b, 0x79]));
        assert!(!s.menu.open);
        for wait_release in [false, true] {
            let mut s = open_menu();
            s.menu.rebind = Some(Rebind { control_idx: 0, wait_release, ignored: Vec::new() });
            assert!(poll(&mut s, CONFIRM | TOGGLE, true, &[0x0d, 0x79]));
            assert!(!s.menu.open && s.menu.rebind.is_none());
            s.menu.swallow.as_mut().unwrap().deadline = Instant::now();
            assert!(!poll(&mut s, TOGGLE, true, &[0x79]));
            assert_eq!(s.menu.swallow.as_ref().unwrap().sources, TOGGLE);
            assert!(!poll(&mut s, CONFIRM, true, &[0x0d]));
        }
    }

    #[test]
    fn reflection_quality_waits_for_restart_in_both_directions() {
        use crate::settings::{BLOCK_SIZE, applying, load};
        use std::sync::atomic::Ordering;

        // load and applying touch process-wide settings shared with other tests.
        const CHILD: &str = "LARP_TEST_REFLECTION_RESTART";
        if std::env::var_os(CHILD).is_none() {
            let output = std::process::Command::new(std::env::current_exe().unwrap())
                .args(["--exact", std::thread::current().name().unwrap(), "--nocapture"])
                .env(CHILD, "1")
                .output()
                .unwrap();
            let stdout = String::from_utf8_lossy(&output.stdout);
            assert!(
                output.status.success() && stdout.contains("1 passed;"),
                "{stdout}{}",
                String::from_utf8_lossy(&output.stderr)
            );
            return;
        }

        let root = std::env::temp_dir().join(format!("larp-reflections-{}", std::process::id()));
        std::fs::create_dir(&root).unwrap();
        let path = root.join("settings.ini");
        std::fs::write(&path, "[untested]\nreflection_quality = default\n").unwrap();
        let apply = |title: i32| {
            let mut block = [0u8; BLOCK_SIZE];
            block[0x4c4..0x4c8].copy_from_slice(&title.to_le_bytes());
            // SAFETY: this test owns a complete, writable settings block.
            unsafe { applying(block.as_mut_ptr()) };
            i32::from_le_bytes(block[0x4c4..0x4c8].try_into().unwrap())
        };
        load(path.clone());
        assert_eq!(apply(0), 0);
        for (actions, saved, title, current, next) in [
            (&[LEFT][..], "ultra", 0, 0, 3),
            (&[RIGHT, RIGHT][..], "low", 1, 3, 0),
            (&[LEFT][..], "default", 1, 0, 1),
        ] {
            {
                let mut guard = state();
                let s = guard.as_mut().unwrap();
                s.live = true;
                s.menu.page = UNTESTED_PAGE;
                let rows = on_page(s, UNTESTED_PAGE);
                let row = rows.iter()
                    .position(|&i| s.opts[i].def.key == "reflection_quality")
                    .unwrap();
                s.menu.cursor[UNTESTED_PAGE] = row;
                act_on(s, CONFIRM);
                for &action in actions {
                    act_on(s, action);
                }
                act_on(s, CONFIRM);
                let opt = &s.opts[rows[row]];
                assert_eq!(when_text(opt.when(s.live)).0, "next start");
                assert_ne!(opt.wanted, opt.running);
                assert_eq!(opt.queued, None);
                assert!(!QUEUED.load(Ordering::Acquire));
            }
            assert_eq!(apply(title), current);
            assert_eq!(
                std::fs::read_to_string(&path).unwrap(),
                format!("[untested]\nreflection_quality = {saved}\n")
            );
            load(path.clone());
            assert_eq!(apply(1), next);
        }

        let mut guard = state();
        let s = guard.as_mut().unwrap();
        s.live = true;
        for (key, when) in [("mirror_quality", When::Reset), ("particle_quality", When::Now)] {
            let i = s.opts.iter().position(|o| o.def.key == key).unwrap();
            assert_eq!(s.opts[i].when(s.live), when);
            change(s, i, Some(1));
            assert_eq!(s.opts[i].queued, Some(Some(1)));
            assert!(QUEUED.swap(false, Ordering::AcqRel));
        }
        std::fs::remove_file(path).unwrap();
        std::fs::remove_dir(root).unwrap();
    }

    #[test]
    fn the_limiter_row_fits_and_follows_the_advisor() {
        let r = limiter_row();
        assert_eq!(r.band, Band::Plain);
        assert_eq!(r.spans[0].text, tr("Limiter:", "性能瓶颈"));
        assert!(1 + overlay::text_columns(&r.spans[0].text) < LIMITER_AT);
        assert_eq!(r.spans[1].column, LIMITER_AT);
        // Every summary the advisor makes fits the menu's width.
        assert!(usize::from(LIMITER_AT) + advisor::SUMMARY_MOST <= usize::from(COLUMNS));
        assert!(usize::from(overlay::text_columns(&r.spans[1].text)) <= advisor::SUMMARY_MOST);
        // Drawing records the advisor's generation, so the menu redraws
        // only when the summary moves.
        let mut s = open_menu();
        s.menu.limiter_seen = u64::MAX;
        show(&mut s);
        assert_ne!(s.menu.limiter_seen, u64::MAX);
        s.menu.page = CONTROLS_PAGE;
        s.menu.limiter_seen = u64::MAX;
        show(&mut s);
        assert_ne!(s.menu.limiter_seen, u64::MAX);
        overlay::hide();
    }

    #[test]
    fn upscaler_mode_default_fits_and_resets_without_baking_in_the_profile() {
        use crate::console::{self, Console};
        // The profile and frame-reset hooks are process-wide.
        const CHILD: &str = "LARP_TEST_F10_UPSCALER";
        if std::env::var_os(CHILD).is_none() {
            let output = std::process::Command::new(std::env::current_exe().unwrap())
                .args(["--exact", std::thread::current().name().unwrap(), "--nocapture"])
                .env(CHILD, "1")
                .env("VODKA_OVERLAY_LANGUAGE", "zh-CN")
                .output().unwrap();
            let stdout = String::from_utf8_lossy(&output.stdout);
            assert!(output.status.success() && stdout.contains("1 passed;"), "{stdout}{}", String::from_utf8_lossy(&output.stderr));
            return;
        }
        let mut s = open_menu();
        s.path = std::env::temp_dir().join(format!("larp-upscaler-menu-{}.ini", std::process::id()));
        let contents = "[picture]\nupscaler = off\nupscaler_mode = performance\n";
        std::fs::write(&s.path, contents).unwrap();
        s.file = file::File::parse(contents);
        s.opts = crate::settings::options(&s.path, &s.file);
        let i = s.opts.iter().position(|o| o.def.target == Target::UpscalerScale).unwrap();
        s.opts[i].env = None;
        let def = s.opts[i].def;
        assert!(on_page(&s, PICTURE_PAGE).contains(&i));
        assert!(wrap(def.about, (COLUMNS - 2) as usize).len() <= ABOUT_ROWS);
        assert!(def.label.len() < usize::from(VALUE_AT - LABEL_AT));
        for (profile, label, chinese) in [
            (Console::SeriesX, "default (performance)", "默认（性能）"),
            (Console::SeriesS, "default (quality)", "默认（质量）"),
            (Console::SeriesX, "default (performance)", "默认（性能）"),
        ] {
            console::set(profile);
            assert_eq!(s.opts[i].text(None), label);
            assert_eq!(display_value(&s.opts[i], None), chinese);
            assert!(format!("< {label} >").len() < usize::from(WHEN_AT - VALUE_AT));
            assert_eq!(s.opts[i].text(s.opts[i].wanted), "performance");
        }
        console::set(Console::SeriesS);
        let mut request = 0_u8;
        larp_gpu::dlss::reset_hooked(&raw mut request as usize);
        larp_gpu::dlss::render_thread_hooked();
        assert_eq!(s.opts[i].when(s.live), When::Reset);
        let performance = s.opts[i].wanted;
        for choice in [None, performance, None] {
            change(&mut s, i, choice);
            assert_eq!(s.opts[i].running, choice);
            assert_eq!(s.opts[i].text(choice), if choice.is_some() { "performance" } else { "default (quality)" });
            let saved = std::fs::read_to_string(&s.path).unwrap();
            assert!(saved.contains("upscaler = off"));
            assert_eq!(crate::settings::options(&s.path, &file::File::parse(&saved))[i].running, choice);
        }
        std::fs::remove_file(s.path).unwrap();
    }

    #[test]
    fn rain_fix_changes_live_and_reset_restores_the_launcher_default() {
        let mut s = open_menu();
        s.path = std::env::temp_dir().join(format!("larp-rain-menu-{}.ini", std::process::id()));
        let contents = "[picture]\nrain_fix = default\n; keep\n";
        std::fs::write(&s.path, contents).unwrap();
        s.file = file::File::parse(contents);
        s.opts = crate::settings::options(&s.path, &s.file);
        let i = s.opts.iter().position(|o| o.def.target == Target::RainFix).unwrap();
        assert!(on_page(&s, HDR_FX_PAGE).contains(&i));
        assert_eq!(s.opts[i].when(false), When::Now);
        assert_eq!(s.opts[i].written(), None);
        for (pick, expected) in [(Some(1), Some(true)), (Some(0), Some(false)), (None, None)] {
            change(&mut s, i, pick);
            assert_eq!(crate::settings::rain_fix(), expected);
            let saved = std::fs::read_to_string(&s.path).unwrap();
            assert!(saved.contains("; keep"));
            let reread = crate::settings::options(&s.path, &file::File::parse(&saved));
            assert_eq!(reread[i].running, pick);
        }
        std::fs::remove_file(s.path).unwrap();
    }

    #[test]
    fn neural_rendering_round_trips_launcher_and_f10_choices() {
        use crate::settings::options;
        use larp_gpu::dlss::nr;

        let mut s = open_menu();
        s.path = std::env::temp_dir().join(format!("larp-nr-menu-{}.ini", std::process::id()));
        let launcher = "[picture]\nneural_rendering = off\nneural_rendering_scale = 75%\n; keep\n";
        std::fs::write(&s.path, launcher).unwrap();
        s.file = file::File::parse(launcher);
        s.opts = options(&s.path, &s.file);
        let find = |target| s.opts.iter().position(|o| o.def.target == target).unwrap();
        let on = find(Target::NeuralRendering);
        let scale = find(Target::NeuralRenderingScale);
        for index in [on, scale] {
            let opt = &s.opts[index];
            assert!(on_page(&s, PICTURE_PAGE).contains(&index));
            assert!(wrap(opt.def.about, (COLUMNS - 2) as usize).len() <= ABOUT_ROWS);
            assert!(opt.def.label.chars().count() < usize::from(VALUE_AT - LABEL_AT));
            assert_eq!(opt.when(false), When::Now);
            crate::settings::ours(opt.def.target, opt.written());
        }
        assert!(!nr::asked());
        assert_eq!(nr::scale(), 0.75);
        change(&mut s, on, Some(1));
        change(&mut s, scale, Some(2));
        assert!(nr::asked());
        assert_eq!(nr::scale(), 0.5);
        assert!(nr::status().chars().count() <= usize::from(COLUMNS - 2));
        let saved = std::fs::read_to_string(&s.path).unwrap();
        assert!(saved.contains("; keep"));
        let reread = options(&s.path, &file::File::parse(&saved));
        assert_eq!(reread[on].written(), Some(1.0));
        assert_eq!(reread[scale].written(), Some(0.5));
        change(&mut s, on, None);
        change(&mut s, scale, None);
        assert!(!nr::asked());
        assert_eq!(nr::scale(), 1.0);
        std::fs::remove_file(s.path).unwrap();
    }

    /// The screen effects' help texts carry their warnings: each is shown whole in the
    /// panel's rows for it, and each label fits before the value's column.
    #[test]
    fn the_screen_effects_help_fits_the_panel() {
        for key in ["depth_of_field", "vignette", "aim_vignette", "dark_edges", "heat_haze"] {
            let def = larp_game::settings::SETTINGS.iter().find(|s| s.key == key).expect(key);
            let about = wrap(def.about, (COLUMNS - 2) as usize);
            assert!(about.len() <= ABOUT_ROWS, "{key}: {about:?}");
            assert!(def.about.starts_with("Experimental"), "{key}");
            assert!(overlay::text_columns(def.label) < VALUE_AT - LABEL_AT, "{key}");
        }
    }
}
