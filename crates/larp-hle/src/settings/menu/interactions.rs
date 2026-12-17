//! Exercise the same rising edges, redraws and INI saves as the game input loop.
use super::*;
use std::{env, fs, path::PathBuf, process::Command};

fn press(s: &mut State, action: u32, keys: &[u8]) {
    assert!(poll(s, action, true, keys));
    assert!(poll(s, action, true, keys)); // holding a key is not a second press
    assert_eq!(poll(s, 0, false, &[]), s.menu.open);
}

fn capture(name: &str) {
    #[cfg(debug_assertions)]
    if let Some(dir) = env::var_os("VODKA_UI_CAPTURE_DIR").map(PathBuf::from) {
        fs::create_dir_all(&dir).unwrap();
        for (width, height) in [(1920, 1080), (2560, 1440)] {
            let ppm = overlay::menu_ppm(width, height).expect("visible F10 menu");
            fs::write(dir.join(format!("f10-{name}-{height}.ppm")), ppm).unwrap();
        }
    }
    #[cfg(not(debug_assertions))]
    let _ = name;
}

#[test]
fn capture_ui_f10_keyboard_and_pad() {
    // Locale, active bindings, camera and overlay slots are process-wide.
    // Isolate all four and keep the real bindings watcher off users' files.
    const CHILD: &str = "VODKA_TEST_F10_CHILD";
    if env::var_os(CHILD).is_none() {
        let root = env::temp_dir().join(format!("vodka-f10-{}", std::process::id()));
        fs::create_dir(&root).unwrap();
        let mut command = Command::new(env::current_exe().unwrap());
        command
            .args(["--exact", std::thread::current().name().unwrap(), "--nocapture"])
            .current_dir(&root)
            .env(CHILD, "1")
            .env("VODKA_OVERLAY_LANGUAGE", "zh-CN")
            .env("LARP_DATA_DIR", &root)
            .env("LARP_MNK", "1")
            .env("LARP_MNK_BINDINGS", "bindings.ini");
        if let Some(dir) = env::var_os("VODKA_UI_CAPTURE_DIR") {
            command.env("VODKA_UI_CAPTURE_DIR", env::current_dir().unwrap().join(dir));
        }
        for var in larp_game::settings::SETTINGS.iter().filter_map(|d| d.env) {
            command.env_remove(var);
        }
        let result = command.output().unwrap();
        fs::remove_dir_all(root).unwrap();
        let stdout = String::from_utf8_lossy(&result.stdout);
        assert!(
            result.status.success() && stdout.contains("1 passed;"),
            "{stdout}{}",
            String::from_utf8_lossy(&result.stderr)
        );
        return;
    }

    let mut s = tests::open_menu();
    s.menu.open = false;
    s.path = PathBuf::from("settings.ini");
    s.opts = crate::settings::options(&s.path, &s.file);
    let hdr = on_page(&s, HDR_FX_PAGE)[0];
    assert_eq!(s.opts[hdr].def.key, "hdr");
    let saved = || fs::read_to_string("settings.ini").unwrap();
    let bindings = || fs::read_to_string("bindings.ini").unwrap();
    press(&mut s, TOGGLE, &[0x79]);
    assert!(s.menu.open && overlay::simplified_chinese());
    capture("initial");
    press(&mut s, DOWN, &[0x28]);
    assert_eq!(s.menu.cursor[PICTURE_PAGE], 1);
    press(&mut s, NEXT_PAGE, &[0x09]);
    assert_eq!(s.menu.page, HDR_FX_PAGE);
    capture("move");
    press(&mut s, LEFT, &[0x25]);
    assert_eq!(s.menu.edit, Some(2));
    assert!(!s.path.exists());
    capture("preview");
    press(&mut s, CONFIRM, &[0x0d]);
    assert_eq!(s.opts[hdr].wanted, Some(1));
    assert_eq!(s.opts[hdr].running, None); // next launch only
    assert!(saved().contains("hdr = on"));
    capture("confirm");
    press(&mut s, RIGHT, &[]);
    assert_eq!(s.menu.edit, Some(0));
    press(&mut s, PAD_BACK, &[]);
    assert!(s.menu.open && s.menu.edit.is_none());
    assert!(saved().contains("hdr = on"));
    capture("cancel");
    press(&mut s, CONFIRM, &[]);
    assert_eq!(s.opts[hdr].wanted, Some(0));
    assert!(saved().contains("hdr = off"));
    capture("toggle");
    press(&mut s, LEFT, &[]);
    assert_eq!(s.menu.edit, Some(0));
    capture("toggle-preview");
    press(&mut s, 0, &[0x08]);
    assert!(s.menu.open && s.menu.edit.is_none());
    press(&mut s, PREV_PAGE, &[]);
    assert_eq!(s.menu.page, PICTURE_PAGE);
    assert_eq!(s.menu.cursor[PICTURE_PAGE], 1);
    press(&mut s, PREV_PAGE, &[]);
    assert_eq!(s.menu.page, CONTROLS_PAGE);
    capture("controls");
    let defaults = bindings();
    let stick = on_page(&s, CONTROLS_PAGE)[0];
    assert_eq!(
        control_row_view(&s, ControlRow::PadSetting(stick)).0,
        "左摇杆灵敏度"
    );
    press(&mut s, RIGHT, &[]);
    assert_eq!(s.menu.edit, Some(1));
    press(&mut s, CONFIRM, &[]);
    let stick_saved = saved();
    assert!(stick_saved.contains("left_stick_sensitivity = 25%"));
    assert_eq!(bindings(), defaults);
    press(&mut s, UP, &[]);
    capture("reset-select");
    press(&mut s, CONFIRM, &[]);
    assert!(s.menu.confirm_reset);
    capture("reset");
    press(&mut s, BACK, &[0x1b]);
    assert!(!s.menu.confirm_reset && s.menu.open);

    // Make a real control change, then prove only a second press resets it.
    let invert = control_rows(&s)
        .iter()
        .position(|r| matches!(r, ControlRow::InvertY))
        .unwrap();
    for _ in 0..=invert {
        press(&mut s, DOWN, &[]);
    }
    let original = mnk::invert_y();
    press(&mut s, CONFIRM, &[0x0d]);
    assert_ne!(mnk::invert_y(), original);
    let edited = bindings();
    assert_ne!(edited, defaults);
    for _ in 0..=invert {
        press(&mut s, UP, &[]);
    }
    press(&mut s, CONFIRM, &[]);
    assert_eq!(bindings(), edited);
    press(&mut s, CONFIRM | PAD_BACK, &[]);
    assert_eq!(bindings(), edited);
    assert!(!s.menu.confirm_reset && s.menu.open);
    press(&mut s, CONFIRM, &[]);
    press(&mut s, CONFIRM, &[]);
    assert_eq!(bindings(), defaults);
    assert_eq!(mnk::invert_y(), original);
    assert_eq!(saved(), stick_saved);

    press(&mut s, NEXT_PAGE, &[0x09]);
    assert_eq!(s.menu.page, PICTURE_PAGE);
    press(&mut s, NEXT_PAGE, &[0x09]);
    assert_eq!(s.menu.page, HDR_FX_PAGE);
    press(&mut s, LEFT, &[]);
    press(&mut s, CONFIRM, &[]);
    assert!(saved().contains("hdr = default"));
    let before = saved();
    let rows = on_page(&s, HDR_FX_PAGE);
    let fov = rows.iter().position(|&i| s.opts[i].def.target == Target::FirstPersonFov).unwrap();
    for _ in s.menu.cursor[HDR_FX_PAGE]..fov {
        press(&mut s, DOWN, &[]);
    }
    assert_eq!(s.menu.cursor[HDR_FX_PAGE], fov);
    capture("slider");
    press(&mut s, RIGHT, &[]);
    assert_eq!(crate::settings::first_person_fov(), Some(70.0));
    capture("slider-preview");
    press(&mut s, DOWN, &[]);
    assert_eq!(s.menu.cursor[HDR_FX_PAGE], fov + 1);
    assert_eq!(crate::settings::first_person_fov(), None);
    press(&mut s, UP, &[]);
    press(&mut s, RIGHT, &[]);
    press(&mut s, NEXT_PAGE, &[0x09]);
    assert_eq!(s.menu.page, UNTESTED_PAGE);
    assert_eq!(crate::settings::first_person_fov(), None);
    capture("untested");
    press(&mut s, CONFIRM, &[]);
    assert!(s.menu.edit.is_some());
    press(&mut s, RIGHT, &[]);
    press(&mut s, TOGGLE, &[0x79]);
    assert!(!s.menu.open && s.menu.edit.is_none());
    assert_eq!(saved(), before);
    #[cfg(debug_assertions)]
    assert!(overlay::menu_ppm(1920, 1080).is_none());
}
