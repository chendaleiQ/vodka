// Compiled only by the simulator. The menu, key repeat, translations and all
// control drawing come from the patched release. No live game or settings file.
#include "src/ui.cpp"
#include <cassert>
#include <iomanip>

HMODULE g_module = (void*)1;
double g_simTime = 88.;
int screenH = 1080;
std::string simPath(const wchar_t* p) {
    std::string s;
    for (; *p; ++p) s += *p == L'\\' ? '/' : char(*p);
    return s;
}
DWORD GetModuleFileNameW(HMODULE mod, wchar_t* b, DWORD) {
    const auto path = mod ? L"mods\\Kerosene.asi" : L"C:\\VODKA\\vodka.exe";
    std::wcscpy(b, path);
    return std::wcslen(path);
}

namespace jobs { bool busy() { return false; } const char* current() { return ""; } }
namespace wine { void noteToast() {} }
namespace keybinds { int padCombos(int*, int) { return 0; } }
namespace search { void open(bool) {} void beginTyping() {} }
namespace favorites {
int count() { return 0; }
int thingTotal() { return 0; }
bool marked(int, const ui::Item&) { return false; }
bool pageIsFavorite() { return false; }
void toggleSelected() {}
void toggleCurrentPage() {}
}
namespace pads {
bool layerButtons(uint32_t*) { return false; }
bool guardPad(uint32_t, uint32_t, uint32_t) { return false; }
void block(uint32_t) {}
bool readHid(util::Pad*, int*) { return false; }
int connectedFamily() { return 0; }
void padSeen() {}
}
namespace settingsm { void save() {} }
namespace addons {
int known() { return 0; }
std::vector<std::pair<std::string,std::string>> themeSources() { return {}; }
void event(uint32_t) {}
}
namespace remember {
bool& enabled() { static bool value = true; return value; }
void setEnabled(bool) {}
int count() { return 0; }
void changed() {}
void forget() {}
void pageBuilt(int) {}
}
namespace resetkero { int buildMenu() { return ui::create("Reset Kerosene"); } }
namespace freecam { void ghost(bool) {} void setActive(bool) {} }
namespace noclip { void off() {} }
namespace spooner { void off() {} }
namespace aimassist { void off() {} }
namespace player { void reset() {} }
namespace world { void reset() {} }
namespace sandbox { void reset() {} }
namespace visuals { void reset() {} }
namespace npc { void reset() {} }
namespace vautodrive { void reset() {} }
bool g_languageChosen = true;
int g_languageChoice;
int writes = 0;
void save() { ++writes; }
void logLine(const char*) {}
int createTexture(const char*) { return -1; }
void drawImage(int, float, float, float, float, float) { std::abort(); }
void showNotification(const char*) {}

std::ostringstream stream;
void drawRect(float x, float y, float w, float h, uint32_t color) {
    stream << "R " << x << ' ' << y << ' ' << w << ' ' << h << ' ' << color << '\n';
}
void drawText(const char* text, float x, float y, float size, uint32_t color, int align) {
    stream << "T " << x << ' ' << y << ' ' << size << ' ' << color << ' ' << align << ' ' << text << '\n';
}

static void frame() {
    stream.str("");
    g_simTime += 1. / 60;
    ui::tick(g_simTime, 1.f / 60);
}

static void key(int code) {
    ui::onKeyboard(code, 1, 0, false, false, false, false);
    frame();
    ui::onKeyboard(code, 1, 0, false, false, true, true);
    for (int i = 0; i < 22; ++i) frame();
}

static void capture(const char* dir, const char* name) {
    assert(ui::isOpen() && !stream.str().empty());
    std::ofstream out(std::string(dir) + "/f4-" + name + "-" + std::to_string(screenH) + ".txt");
    out << screenH * 16 / 9 << ' ' << screenH << '\n' << stream.str();
    assert(out.good());
}

int main(int argc, char** argv) {
    assert(argc == 3);
    screenH = std::atoi(argv[2]);
    const char* dir = argv[1];
    stream << std::setprecision(9);
    assert(i18n::setLanguage("zh-CN"));
    assert(ui::layer() == ui::Layer::Vodka);
    const int home = ui::create("Main Menu", "main_menu");
    const int searchM = ui::create("Search All"), favoritesM = ui::create("Favorites");
    const int playerM = ui::create("Player"), weaponsM = ui::create("Weapons"), vehicleM = ui::create("Vehicle");
    const int teleportM = ui::create("Teleport"), spawnerM = ui::create("Spawner"), worldM = ui::create("World");
    const int npcM = ui::create("NPC Inspector"), visualsM = ui::create("Visuals"), creator = ui::create("Creator & Freecam");
    const int spoonerM = ui::create("Spooner"), sandboxM = ui::create("Sandbox"), mission = ui::create("Mission");
    const int addonsM = ui::create("Addons"), settingsM = ui::create("Settings", "menu_settings"), id = settingsM;
    const int appearanceM = ui::create("Appearance", "menu_appearance"), advancedM = ui::create("Advanced");
    const int about = ui::create("About"), keysM = ui::create("Hotkeys"), bindM = ui::create("Key Bindings");
    auto accents = ui::themeNames();
    ui::Settings& s = ui::settings;
    s.language = "zh-CN";
    g_languageChoice = i18n::languageIndex(s.language);
    auto persist = [] { save(); };
    ui::get(id).remember = ui::get(appearanceM).remember = false;
#include "pages.inc"
    key(VK_F4);
    capture(dir, "home");
    key(VK_UP);
    capture(dir, "move");
    key(VK_RETURN);
    assert(ui::g_nav.back().menu == settingsM);
    capture(dir, "settings");
    key(VK_RETURN);
    assert(ui::g_nav.back().menu == appearanceM);
    capture(dir, "appearance");
    // Use the real row names. New settings can be inserted between captures.
    auto moveTo = [&](const char* name) {
        const auto& rows = ui::get(appearanceM).items;
        for (size_t i = 0; i < rows.size(); ++i) {
            if (rows[ui::g_nav.back().sel].key == name) return;
            key(VK_DOWN);
        }
        std::abort();
    };
    moveTo("Menu Width");
    const float width = s.width;
    capture(dir, "width");
    key(VK_RIGHT);
    capture(dir, "preview");
    assert(s.width == width && writes == 0);
    key(VK_ESCAPE);
    assert(ui::g_nav.back().menu == appearanceM && s.width == width && writes == 0);
    capture(dir, "cancel");
    key(VK_RIGHT);
    key(VK_RETURN);
    assert(s.width > width && writes == 1);
    capture(dir, "confirm");
    moveTo("Show Logo Banner");
    const bool before = s.showLogo;
    capture(dir, "switch");
    key(VK_RETURN);
    assert(s.showLogo != before && writes == 2);
    capture(dir, "toggle");
    // From the banner switch to Reset UI. Cancel once, then confirm.
    moveTo("Reset UI");
    assert(ui::get(appearanceM).items[ui::g_nav.back().sel].requireConfirm);
    capture(dir, "reset-select");
    key(VK_RETURN);
    assert(s.showLogo != before && writes == 2);
    capture(dir, "reset");
    key(VK_ESCAPE);
    assert(s.showLogo != before && writes == 2 && ui::g_nav.back().menu == appearanceM);
    capture(dir, "reset-cancel");
    key(VK_RETURN);
    key(VK_RETURN);
    assert(s.showLogo == before && s.width == width && writes == 3);
    capture(dir, "reset-done");
    key(VK_BACK);
    assert(ui::g_nav.back().menu == settingsM);
    capture(dir, "back");
    key(VK_F4);
    assert(!ui::isOpen());
}
