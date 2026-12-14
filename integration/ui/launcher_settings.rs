// Mirror launcher/src-tauri/src/settings.rs::definitions without linking Tauri.
// Emit one tab-separated record per setting. Choices occupy the remaining fields.
#[allow(dead_code)]
#[path = "../../crates/larp-game/src/settings.rs"]
mod settings;

fn main() {
    for def in settings::SETTINGS.iter().filter(|def| !def.ini_only()) {
        let mut fields = vec![
            def.key,
            def.label,
            def.about,
            if def.page == settings::Page::Untested {
                "1"
            } else {
                "0"
            },
            if def.at_launch() { "1" } else { "0" },
            def.target.layer_default().unwrap_or_default(),
        ];
        fields.extend(def.choices.iter().map(|choice| choice.text));
        assert!(fields.iter().all(|s| !s.contains(['\t', '\r', '\n'])));
        println!("{}", fields.join("\t"));
    }
}
