"""Run against the pinned Kerosene checkout. The checkout remains untouched."""
import argparse
import os
from pathlib import Path
import re
import runpy
import shutil
import sys
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PATCH = ROOT / 'integration/kerosene.patch'


def check_chinese(source, work):
    zh = runpy.run_path(str(PATCH.with_name('kerosene-zh.py')))
    merge, entries, key = (zh[name] for name in ('merge', 'entries', 'text_key'))
    locales = work / 'data/locales'
    shutil.copytree(source / 'data/locales', locales)
    en_bytes = (locales / 'en-US.ini').read_bytes()
    path = locales / 'zh-CN.ini'
    original = path.read_bytes()
    merged = merge(en_bytes, original)
    assert merge(en_bytes, merged) == merged
    assert merge(en_bytes, original.replace(b'\r\n', b'\n').replace(b'\n', b'\r\n')).replace(b'\r\n', b'\n') == merged.replace(b'\r\n', b'\n')
    en, before, after = map(entries, (en_bytes, original, merged))
    text = {k for k in en if k.startswith('text.')}
    assert not text - after.keys()
    assert all(zh['FORMAT'].findall(en[k]) == zh['FORMAT'].findall(after[k]) for k in text)
    assert all(k in after or re.fullmatch('[JL][0-9]+', v) for k, v in en.items() if k.startswith('name.category.'))
    for row in (source / 'data/objects.txt').read_text(encoding='utf-8').splitlines():
        if '|' in row and not row.startswith('#'):
            assert 'name.category.' + row.partition('|')[0] in after
    for src, expected in [('ON', '开启'), ('OFF', '关闭'), ('Up/Down: Navigate', '上下：选择'),
                          ('Left/Right: Adjust', '左右：调整'), ('Left/Right: Page', '左右：翻页'),
                          ('Spooner', '场景编辑器'), ('Novelty Masks', '趣味面具'),
                          ('Max Health', '生命值上限'), ('Spawn by Hash', '按哈希值生成'),
                          ('Reset Kerosene', '重置 Kerosene'), ('Turn: Pitch (Hold)', '俯仰（按住）'),
                          ('Enter: Select', '回车：选择'), ('A: Select', 'A：选择'), ('%s: Close', '%s：关闭')]:
        assert after[key(src)] == expected
    # A new upstream translation supersedes a local addition, while model IDs stay untouched.
    additions = sorted(text - before.keys())
    if additions:
        supplied = original + ('\n' + additions[0] + '=' + after[additions[0]] + '（上游）\n').encode()
        assert entries(merge(en_bytes, supplied))[additions[0]] == after[additions[0]] + '（上游）'
    assert all(k not in after for k in en if k.startswith('name.vehicle.') and k not in before)
    path.write_bytes(merged)
    subprocess.run([sys.executable, source / 'tools/validate_locales.py', locales], check=True)
    print(f'Chinese UI text {len(text & before.keys())} -> {len(text)}/{len(text)}. Added {len(after)-len(before)} keys.')


def check_palette(work):
    launcher = (ROOT / 'launcher/src/palette.ts').read_text(encoding='utf-8')
    presets = re.findall(r"id: '(\w+)',\s*backendPreset:.*?tokens: \{(.*?)\}", launcher, re.S)
    assert len(presets) == 6
    checks = []
    for name, block in presets:
        tokens = re.findall(r"['\s]([\w-]+)'?: '#([\da-fA-F]{6})'", block)
        assert len(tokens) == 14
        for i, (key, rgb) in enumerate(tokens):
            checks.append(f'assert(resolve("{name}").color[{i}] == 0x{rgb}ffu);')
            checks.append(f'assert(resolve("{name};{key}=#12aB34").color[{i}] == 0x12ab34ffu);')
    cpp = work / 'palette_test.cpp'
    cpp.write_text('''
#include "src/vodka.h"
#include <cassert>
using namespace vodka;
int main() {
    using P = Palette;
    assert(resolve("")[P::Bg] == resolve("ember")[P::Bg]);
    assert(resolve("unknown;bg=#11223344;accent=#fg55aa;ok=123456")[P::Accent] == resolve("ember")[P::Accent]);
    assert(resolve("paper;bg=#FFF;other=#123abc;bg=")[P::Bg] == resolve("paper")[P::Bg]);
    assert(palette()[P::Accent] == 0xff5500ffu);
    assert(palette()[P::Ink] == 0x140900ffu);
    assert(palette()[P::Surface] == resolve("paper")[P::Surface]);
    assert(std::string_view(locale(env("VODKA_KEROSENE_LANGUAGE"))) == "zh-CN");
    assert(std::string_view(locale("fr")) == "fr-FR");
    assert(std::string_view(locale("es-ES")) == "es-MX");
    assert(std::string_view(locale("ko-KR")) == "en-US");
    assert(menuLanguage("", false, "zh-CN", false) == "zh-CN");
    assert(menuLanguage("en-US", false, "zh", true) == "zh-CN");
    assert(menuLanguage("en-US", false, "zh", false) == "en-US");
    assert(menuLanguage("en-US", true, "zh", true) == "en-US");
    assert(menuLanguage("fr-FR", false, "zh", true) == "fr-FR");
    assert(menuLanguage("en-US", false, "de-DE", true) == "en-US");
''' + '\n'.join(checks) + '\n}\n', encoding='utf-8')
    exe = work / 'palette_test.exe'
    cxx = shutil.which('c++') or shutil.which('clang++')
    if os.name == 'nt' and shutil.which('cl'):
        subprocess.run(['cl', '/nologo', '/std:c++17', '/EHsc', '/D_CRT_SECURE_NO_WARNINGS',
                        cpp.name, '/Fe:' + exe.name], check=True, cwd=work)
    elif cxx:
        subprocess.run([cxx, '-std=c++17', cpp, '-o', exe], check=True, cwd=work)
    else:
        print('No C++ compiler in PATH. Skipped palette execution.')
        return
    subprocess.run([exe], cwd=work, check=True, env=dict(
        os.environ, LARP_OVERLAY_THEME='paper;accent=#ff5500;accent-fg=#140900', VODKA_KEROSENE_LANGUAGE='zh-TW'))
    print('All six palettes, 14 overrides, malformed inputs and locale fallbacks passed.')


def check_controls(work, includes):
    # Use real input, drawing, translations and locale files against simulated Win32 and ViceHook.
    (work / 'data').rename(work / 'Kerosene')
    cpp = work / 'controls.cpp'
    cpp.write_text(r'''
#include "src/ui.cpp"
#include <array>
#include <cassert>

HMODULE g_module = (void*)1;
double g_simTime = 80.;
int writes = 0, family = 0;
WORD pad = 0;
namespace wine { void noteToast() {} }
namespace settingsm { void save() {} void hotkeyRow(ui::Menu&, ui::Hotkey, const char*) {} }
namespace remember { void changed() { ++writes; } void pageBuilt(int) {} }
namespace jobs { bool busy() { return false; } const char* current() { return ""; } }
namespace keybinds { int padCombos(int*, int) { return 0; } }
namespace pads {
    bool layerButtons(uint32_t*) { return false; }
    bool guardPad(uint32_t, uint32_t, uint32_t) { return false; }
    bool readHid(util::Pad* state, int* id) { state->buttons = pad; *id = family; return pad != 0; }
    int connectedFamily() { return family; }
    void padSeen() {}
    void block(uint32_t) {}
}
namespace addons { std::vector<std::pair<std::string,std::string>> themeSources() { return {}; } }
DWORD GetModuleFileNameW(HMODULE module, wchar_t* dst, DWORD) {
    std::wcscpy(dst, module ? L"Kerosene.asi" : L"vodka.exe");
    return DWORD(std::wcslen(dst));
}
std::string simPath(const wchar_t* w) {
    std::string path(w, w + std::wcslen(w));
    std::replace(path.begin(), path.end(), char(92), '/');
    return path;
}
void logLine(const char*) {}
void showNotification(const char*) {}
int createTexture(const char*) { return -1; }
void drawImage(int, float, float, float, float, float) {}
struct Text { std::string label; float x,y,size; uint32_t color; int align; };
struct Rect { float x,y,w,h; uint32_t color; };
std::vector<Text> labels;
std::vector<Rect> boxes;
void drawRect(float x, float y, float w, float h, uint32_t c) { boxes.push_back({x,y,w,h,c}); }
void drawText(const char* s, float x, float y, float size, uint32_t c, int a) { labels.push_back({s,x,y,size,c,a}); }
void frame(float dt = 0.05f) {
    labels.clear(); boxes.clear();
    g_simTime += dt;
    ui::tick(g_simTime, dt);
    search::tick(g_simTime);
    favorites::tick(g_simTime);
}
void key(int vk, float hold = 0.f) {
    ui::onKeyboard(vk, 1, 0, false, false, false, false);
    frame();
    if (hold > 0) {
        ui::onKeyboard(vk, 1, 0, false, false, true, false);
        frame(hold);
    }
    ui::onKeyboard(vk, 1, 0, false, false, true, true);
    frame();
}
void button(WORD bit) { pad = bit; frame(); pad = 0; frame(); }
bool has(std::string s) {
    return std::any_of(labels.begin(), labels.end(), [&](const Text& t) { return t.label == s; });
}
bool near(float a, float b) { return std::fabs(a-b) < 0.002f; }
int main() {
    using namespace ui;
    using P = vodka::Palette;
    const auto& p = vodka::palette();
    const int root = create("Home"), sub = create("Settings");
    const int results = search::buildMenu();
    favorites::buildMenu();
    int index = 0, count = 0, calls = 0, guarded = 0;
    bool on = false;
    float value = 0.f;
    auto increment = [&] { ++calls; };
    get(root).link("Settings", sub, "").guardedAction("Reset UI", "", [&] { ++guarded; });
    get(sub).list("Options", &index, {"First","Second","Third"}, "Settings > Example", increment)
            .toggle("Switch", &on, "", increment)
            .integer("Count", &count, 0, 10, 2, "%d", "", increment)
            .real("Number", &value, 0.f, 1.f, 0.25f, "%.2f", "", increment)
            .info("Read only", "", [] { return "Detail"; })
            .action("Action", "", increment).val([] { return "Run"; })
            .link("More", root, "").val([] { return std::string(100, 'W'); });
    key(VK_F4);
    frame();
    assert(isOpen() && has("Open") && has("Enter"));
    assert(hotkey(Hotkey::FirstPerson) == 0 && hotkey(Hotkey::FavoriteRow) == VK_OEM_PLUS);
    key(VK_OEM_PLUS);
    assert(favorites::count() == 1 && favorites::marked(root, get(root).items[0]));
    key(VK_OEM_PLUS);
    assert(favorites::count() == 0);
    key(VK_OEM_2);
    key('R'); key('S'); key(VK_LEFT); key('E'); key(VK_END); key('E'); key('T');
    assert(textInputLiveActive() && currentMenu() == results && has("reset") && has("Stop Typing"));
    key(VK_RETURN);
    assert(!textInputActive() && !guarded && has("Confirm") && has("Cancel"));
    key(VK_ESCAPE);
    assert(!guarded && currentMenu() == results && has("reset"));
    key(VK_RETURN); key(VK_RETURN);
    assert(guarded == 1);
    key(VK_ESCAPE);
    assert(currentMenu() == root);
    std::string saved;
    textInput("Name", "ac", [&](const std::string& s) { saved = s; });
    key(VK_LEFT);
    key('B');
    assert(has("abc"));
    key(VK_RETURN);
    assert(saved == "abc" && currentMenu() == root);
    key(VK_RETURN);
    assert(currentMenu() == sub && has("Settings / Example") && has("First") && has("Preview"));
    key(VK_RIGHT);
    assert(index == 0 && !calls && !writes && has("Second") && has("Confirm") && has("Cancel"));
    key(VK_ESCAPE);
    assert(index == 0 && !calls && !writes && has("First") && currentMenu() == sub);
    key(VK_LEFT);
    assert(index == 0 && has("Third"));
    key(VK_RETURN);
    assert(index == 2 && calls == 1 && writes == 1 && !has("Cancel"));
    auto renderedOn = [&] {
        assert(!has("ON") && !has("OFF"));
        const auto label = std::find_if(labels.begin(), labels.end(), [](const Text& t) { return t.label == "Switch"; });
        assert(label != labels.end());
        const auto cy = label->y + label->size * th::CapCentre;
        return std::any_of(boxes.begin(), boxes.end(), [&](const Rect& box) {
            return box.color == p[P::Accent] && near(box.w * g_winW, 42.f) && box.y <= cy && box.y + box.h >= cy;
        });
    };
    key(VK_RIGHT); key(VK_DOWN);
    assert(index == 2 && calls == 1 && !renderedOn() && has("Toggle") && !has("Cancel"));
    key(VK_RIGHT, 0.8f);
    assert(!on && renderedOn() && has("Preview") && calls == 1);
    key(VK_BACK);
    assert(!on && !renderedOn() && calls == 1);
    key(VK_RETURN, 0.7f);
    assert(on && calls == 2 && writes == 2);
    key(VK_LEFT, 0.7f);
    assert(on && !renderedOn() && calls == 2);
    key(VK_RETURN);
    assert(!on && calls == 3);
    key(VK_DOWN);
    key(VK_RETURN);
    assert(has("Confirm") && has("Cancel") && !count);
    key(VK_RIGHT, 0.6f);
    assert(!count && has("4") && calls == 3);
    key(VK_F4); key(VK_F4); frame();
    assert(isOpen() && !count && has("0") && !has("Cancel") && writes == 3);
    key(VK_RIGHT); key(VK_RETURN);
    assert(count == 2 && calls == 4);
    button(0x0002); button(0x0008);
    assert(value == 0 && has("0.25") && has("A") && has("B") && has("Cancel"));
    button(0x2000);
    assert(value == 0 && has("0.00") && currentMenu() == sub);
    family = 2;
    button(0x0008); button(0x1000);
    assert(value == 0.25f && calls == 5 && writes == 5 && has("A"));
    key(VK_RIGHT);
    value = 0.75f; // the game changed the underlying value before confirmation
    key(VK_RETURN);
    assert(value == 0.75f && calls == 5);
    refresh();
    key(VK_DOWN);
    assert(has("Detail") && !has("Preview") && !has("Enter"));
    key(VK_DOWN);
    assert(has("Select") && has("Run"));
    key(VK_DOWN);
    pickRow([&](int m, int r) { assert(m == sub && r == 6); ++calls; });
    key(VK_RIGHT);
    assert(calls == 6 && !g_pick);
    key(VK_DOWN);
    auto& list = get(sub).items.front();
    list.enter = increment;
    key(VK_RIGHT);
    assert(index == 0 && calls == 7);
    key(VK_RETURN);
    assert(calls == 8);
    list.enter = {};
    list.onRight = increment;
    key(VK_RIGHT, 0.7f);
    assert(index == 0 && calls == 9);
    list.onRight = {};
    list.immediate = [] { return true; };
    key(VK_RIGHT);
    assert(index == 1 && calls == 10);
    list.immediate = {};
    list.badge = Badge::NA;
    key(VK_RIGHT);
    assert(!has("Preview") && !has("Cancel") && index == 1 && calls == 10);
    list.badge = Badge::None;
    key(VK_RIGHT);
    assert(has("Third") && has("Cancel"));
    rebuildMenu(root);
    assert(editing(list));
    int got = -1;
    auto capture = [&] { captureKey([&](int k) { got = k; }); frame(); };
    capture();
    assert(has("Delete") && has("Cancel"));
    key(VK_ESCAPE, 0.7f);
    assert(!capturingKey() && !got && currentMenu() == sub);
    capture(); button(0x2000);
    assert(!capturingKey() && !got && currentMenu() == sub);
    capture(); key(VK_DELETE);
    assert(got == kCaptureClear && keyFromName("Delete") == VK_DELETE);
    settings.keys[int(Hotkey::Menu)] = VK_DELETE;
    assert(hotkey(Hotkey::Menu) == VK_DELETE);
    settings.keys[int(Hotkey::Menu)] = 0;
    settings.accent = 0;
    capture(); key(VK_ESCAPE);
    assert(got == kCaptureClear);
    capture(); key(VK_DELETE);
    assert(got == VK_DELETE);
    key(VK_RIGHT);
    assert(index == 2); // user-selected original skin
    settings.accent = kLauncherAccent;
    frame();
    get(sub).rebuild = [&](Menu& m) {
        m.integer("Dynamic", &count, 0, 10, 1, "%d", "", [&] { ++calls; refresh(); });
    };
    refresh();
    key(VK_RIGHT); refresh();
    assert(!editing(get(sub).items[0]) && count == 2);
    const int before = calls;
    key(VK_RIGHT); key(VK_RETURN);
    assert(count == 3 && calls == before + 1 && has("3"));
    get(sub).rebuild = {};
    get(sub).items.clear();
    int resets = 0;
    get(sub).guardedAction("Reset UI", "", [&] { ++resets; })
            .info("Other", "", [] { return "Detail"; });
    key(VK_RETURN, 0.8f);
    assert(!resets && has("Confirm") && has("Cancel"));
    key(VK_ESCAPE);
    assert(!resets && !has("Cancel") && currentMenu() == sub);
    button(0x1000); button(0x2000);
    assert(!resets && !has("Cancel") && currentMenu() == sub);
    key(VK_RETURN); key(VK_DOWN); key(VK_UP);
    assert(!resets && !has("Cancel"));
    key(VK_RETURN); key(VK_RETURN, 0.7f);
    assert(resets == 1 && !has("Cancel"));
    assert(runRow(sub, 0));
    frame();
    assert(resets == 1 && has("Cancel"));
    button(0x1000);
    assert(resets == 2 && has("B"));
    key(VK_DOWN); // Switch the hints from controller to keyboard.
    get(sub).items.clear();
    assert(i18n::setLanguage("zh-CN"));
    // Kerosene 0.12.1 shows physical key names verbatim, including unconfirmed changes.
    int binding = 0;
    get(sub).list("Key", &binding, {"Down", "Delete", "None"}, "").keyNames();
    frame();
    assert(has("Down") && !has("倒地"));
    key(VK_RIGHT);
    assert(has("Delete") && !has("删除") && binding == 0);
    key(VK_RETURN);
    assert(binding == 1 && testRowValue(sub, "Key") == "Delete");
    key(VK_RIGHT);
    assert(has("无") && binding == 1);
    key(VK_ESCAPE);
    assert(has("Delete") && binding == 1);
    get(sub).items.clear();
    get(sub).link("Settings", root, "Settings > Example")
            .toggle("Switch", &on, "")
            .list("Options", &index, {"First","Second","Third"}, "")
            .integer("Count", &count, 0, 10, 1, "%d", "");
    for (int i = 0; i < 12; ++i) get(sub).info("测试", "");
    settings.x = 0.75f; settings.y = 0.4f; settings.width = 0.2f;
    for (const auto& dims : {std::pair{1920,1080}, {1280,720}, {800,450}, {2560,1440}, {3840,2160}, {5120,2160}, {5120,2880}}) {
        g_winW = float(dims.first); g_winH = float(dims.second);
        const float scale = std::clamp(std::min(g_winW / 1920.f, g_winH / 1080.f), 0.875f, 2.f);
        auto paint = [&](int sel) {
            labels.clear(); boxes.clear(); g_nav.back().sel = sel; drawMenu();
            for (auto& t : labels) {
                assert(t.label.find('>') == t.label.npos && t.label.find("›") == t.label.npos);
                assert(t.x >= 0 && t.x <= 1 && t.y >= 0 && t.y + t.size <= 1);
                assert(near(t.x*g_winW, std::round(t.x*g_winW)) && near(t.y*g_winH, std::round(t.y*g_winH)));
                assert(near(t.size*g_winH, std::round(14*scale)) || near(t.size*g_winH, std::round(16*scale)) ||
                       near(t.size*g_winH, std::round(24*scale)));
            }
            for (auto& b : boxes)
                assert(b.x >= 0 && b.x+b.w <= 1.00001f && b.y >= 0 && b.y+b.h <= 1.00001f);
        };
        paint(0);
        assert(has("进入") && has("回车") && has("Esc/退格") && has("选择") && has("翻页"));
        assert(near(panelLook().rowH*g_winH, std::round(36*scale)));
        assert(std::any_of(labels.begin(), labels.end(), [](const auto& t) { return t.label.find("  /  ") != std::string::npos; }));
        paint(1);
        assert(!has("开启") && has("切换") && has("预览"));
        const auto edge = LerpColor(p[P::Hover], p[P::Fg], 0.18f);
        float minY = 1, maxY = 0, maxW = 0;
        for (auto& b : boxes) if (b.color == edge) {
            minY = std::min(minY,b.y); maxY = std::max(maxY,b.y+b.h); maxW = std::max(maxW,b.w);
        }
        assert(near((maxY-minY)*g_winH, std::round(24*scale)) && near(maxW*g_winW, std::round(42*scale)));
        // Draw in isolation to check both endpoints, including odd sizes
        // like 37x21 at 720p. Each must share the list field's right edge.
        for (bool state : {false, true}) {
            on = state;
            labels.clear(); boxes.clear();
            const float right = PX(int(g_winW) - 20);
            launcherValue(get(sub).items[1], PX(20), right, .5f, false);
            auto bounds = [&](uint32_t color) {
                int x0 = int(g_winW), x1 = 0, y0 = int(g_winH), y1 = 0;
                for (const auto& box : boxes) if (box.color == color) {
                    x0 = std::min(x0, int(std::round(box.x*g_winW)));
                    y0 = std::min(y0, int(std::round(box.y*g_winH)));
                    x1 = std::max(x1, int(std::round((box.x+box.w)*g_winW)));
                    y1 = std::max(y1, int(std::round((box.y+box.h)*g_winH)));
                }
                return std::array<int,4>{x0,y0,x1,y1};
            };
            const auto track = bounds(state ? p[P::Accent] : edge);
            const auto thumb = bounds(state ? p[P::Ink] : p[P::Muted]);
            const int inset = int(std::round(3*scale));
            assert(labels.empty() && track[2] == int(g_winW)-20);
            assert((state ? track[2]-thumb[2] : thumb[0]-track[0]) == inset);
            assert(thumb[1]-track[1] == inset && track[3]-thumb[3] == inset);
            assert(thumb[2]-thumb[0] == thumb[3]-thumb[1]);
        }
        on = false;
        paint(2);
        assert(has("Third") && has("预览"));
        paint(3);
        assert(has("3") && has("调整"));
        adjust(get(sub).items[3], 1, true);
        paint(3);
        assert(has("4") && has("确认") && has("取消") && count == 3);
        refresh();
        paint(15);
        assert(g_nav.back().top + th::MaxVisible == 16);
    }
}
''', encoding='utf-8')
    link = ['-Wl,-dead_strip'] if sys.platform == 'darwin' else ['-ffunction-sections', '-fdata-sections', '-Wl,--gc-sections']
    exe = work / 'controls'
    subprocess.run(['c++', '-std=c++17', '-w', '-O1', *includes, *link, cpp, 'src/util.cpp', 'src/i18n.cpp',
                    'src/search.cpp', 'src/favorites.cpp', '-o', exe], cwd=work, check=True)
    subprocess.run([exe], cwd=work, check=True)
    print('F4 controls, narrow layout, hold/confirm/back and key binding checks passed.')


def check_patch(source):
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        for directory in ('src', 'include'):
            shutil.copytree(source / directory, work / directory)
        subprocess.run(['git', 'apply', '--ignore-space-change', PATCH], check=True, cwd=work)
        src = work / 'src'
        read = lambda name: (src / name).read_text(encoding='utf-8')
        code = '\n'.join(read(path.name) for path in src.glob('*.cpp'))
        for module in ('firstperson', 'updates'):
            assert f'{module}::' not in code and not (src / f'{module}.cpp').exists()
            assert (work / 'standalone' / f'{module}.cpp').is_file()
        assert 'int accent = kLauncherAccent;' in read('core.h')
        assert 's.accent = ui::kChristmasAccent' not in code
        assert 's.accent == ui::kChristmasAccent && ini.get("theme_file").empty() && !ini.geti("vodka_theme", 0)' in code
        assert 's.accent = ui::kLauncherAccent;' in code and 'ini.seti("vodka_theme", 1);' in code
        assert 'launcher ? launcherValue(it, lx, right, cy, sel) : drawValue(' in code
        assert 'ui::themeByFile(ini.get("theme_file"))' in code
        assert 'vodka::menuLanguage(ini.get("language")' in code
        assert 'ini.seti("vodka_language_chosen", g_languageChosen)' in code
        assert 'g_languageChosen = true;' in code
        assert 'VK_BACK, VK_ESCAPE, VK_NUMPAD0' in read('ui.cpp')
        assert 'VK_OEM_MINUS, VK_ESCAPE' in read('pads.cpp')
        assert 'forIni ? b.ini : padButtonName(b.bit)' in read('ui.cpp')
        for path in ('ui.cpp', 'spooner.cpp', 'keybinds.cpp'):
            assert '›' not in read(path) and '"  >  "' not in read(path)
        assert '%zu  >' not in read('spooner.cpp') and 'text(">"' not in read('ui.cpp')
        check_chinese(source, work)
        assert 'kAutoVodka[] = {VK_F4, VK_F3, VK_F2, VK_F11, 0,' in code
        assert '.link("First Person"' not in code and '.toggle("Check for Updates"' not in code
        assert 'ini.seti("update_check"' not in code
        # VODKA's Archivo wordmark must use exactly the same mask in F4 and F10.
        import struct
        atlas = (ROOT / 'crates/larp-gpu/src/overlay/archivo.bin').read_bytes()
        index = 2 * 95 * 6
        offset, advance = struct.unpack_from('<IH', atlas, index)
        mask = read('vodka.h').split('wordmark[] = {', 1)[1].split('};', 1)[0]
        assert advance == 144 * 16
        assert bytes(map(int, re.findall(r'\d+', mask))) == atlas[index + 6 + offset:]
        check_palette(work)
        if os.name != 'nt' and shutil.which('c++'):
            includes = ['-Isrc', '-I' + str(source / 'tests/sim/shim'), '-I' + str(source / 'sdk/vicehook/inc')]
            check_controls(work, includes)
            subprocess.run(['c++', '-std=c++17', '-w', '-fsyntax-only', *includes,
                            *(src / name for name in ('ui.cpp', 'settings.cpp', 'main.cpp', 'player.cpp',
                                                      'reset.cpp', 'lab.cpp', 'spooner.cpp', 'pads.cpp',
                                                      'i18n.cpp', 'keybinds.cpp', 'weather.cpp', 'criminal.cpp',
                                                      'vehcustom.cpp', 'world.cpp'))], cwd=work, check=True)
            print('Changed translation units passed syntax checks with the upstream simulation headers.')
        print('Patch, feature ownership and existing settings checks passed.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='unmodified Kerosene checkout')
    check_patch(parser.parse_args().source.resolve())
