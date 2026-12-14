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
                          ('Spooner', '场景编辑器'), ('Max Health', '生命值上限'), ('Spawn by Hash', '按哈希值生成'),
                          ('Reset Kerosene', '重置 Kerosene'), ('Turn: Pitch (Hold)', '俯仰（按住）'),
                          ('Enter: Select', '回车：选择'), ('A: Select', 'A：选择'), ('%s: Close', '%s：关闭')]:
        assert after[key(src)] == expected
    # A new upstream translation supersedes a local addition, while model IDs stay untouched.
    supplied = original + ('\n' + key('Spooner') + '=上游新译名\n').encode()
    assert entries(merge(en_bytes, supplied))[key('Spooner')] == '上游新译名'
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
    # Exercise the actual UI with only the drawing, translation and persistence calls stubbed.
    cpp = work / 'controls.cpp'
    cpp.write_text('''
#include "src/ui.cpp"
#include <cassert>
#include <cstdarg>
namespace i18n { std::string tr(std::string_view s) { return std::string(s); } }
namespace remember { void changed() {} void pageBuilt(int) {} }
namespace util {
void notify(const char*, ...) {}
std::string fmt(const char* f, ...) {
    char buf[100];
    va_list args;
    va_start(args, f);
    vsnprintf(buf, sizeof(buf), f, args);
    va_end(args);
    return buf;
}
}
struct Text { std::string label; float x; uint32_t color; int align; };
struct Rect { float x; uint32_t color; };
std::vector<Text> labels;
std::vector<Rect> boxes;
void drawRect(float x, float, float, float, uint32_t c) { boxes.push_back({x,c}); }
void drawText(const char* s, float x, float, float, uint32_t c, int a) { labels.push_back({s,x,c,a}); }

int main() {
    using namespace ui;
    using P = vodka::Palette;
    const auto& p = vodka::palette();
    th::RowH = 0.0375f;
    th::TextRow = 16.f / 1080.f;
    th::TextSmall = 15.f / 1080.f;
    g_menus.emplace_back();
    g_nav.push_back({0,0,0});
    auto& it = g_menus.front().items.emplace_back();
    int number = 0;
    bool on = false;
    it.i = &number;
    it.b = &on;
    it.opts = {"First", "Second"};
    it.imax = 10;
    for (int width : {1920, 1280}) {
        g_winW = float(width);
        auto draw = [&](Type type, bool selected) {
            labels.clear();
            boxes.clear();
            it.type = type;
            float end = launcherValue(it, 0.f, 0.18f, 0.3f, selected);
            assert(end > 0.f && end < 0.18f);
            for (auto& t : labels) assert(t.x >= end && t.x <= 0.18f);
            for (auto& box : boxes) assert(box.x >= end && box.x <= 0.18f);
        };
        for (bool sel : {false, true}) {
            draw(Type::List, sel);
            assert(boxes.front().color == p[sel ? P::Hover : P::Surface]);
            assert(labels.size() == 1 && labels[0].label == "First" && labels[0].align == 0);
            const float column = std::min_element(boxes.begin(), boxes.end(), [](Rect a, Rect b) { return a.x < b.x; })->x;
            on = sel;
            draw(Type::Toggle, sel);
            assert(labels[0].label == (on ? "ON" : "OFF") && labels[0].x > boxes.front().x);
            assert(std::any_of(boxes.begin(), boxes.end(), [&](Rect b) { return b.x == column; }));
            draw(Type::Int, sel);
            assert(labels[0].color == p[P::Accent] && labels[0].align == 2 && labels[0].x < boxes.front().x);
        }
        it.value = [] { return std::string(100, 'W'); };
        draw(Type::Link, false);
        assert(labels.size() == 2 && labels[0].label == "›" && labels[1].label.size() < 100);
        draw(Type::Action, true);
        assert(boxes.front().color == p[P::Hover]);
        draw(Type::Info, false);
        assert(labels[0].color == p[P::Muted]);
    }
    on = false;
    it.type = Type::Toggle;
    g_btn[B_RIGHT].fired = true;
    navigate();
    assert(!on);
    settings.accent = 0;
    navigate();
    assert(on);  // legacy skins retain their original repeat behavior
    settings.accent = kLauncherAccent;
    on = false;
    g_btn[B_RIGHT].pressed = true;
    g_btn[B_SELECT].pressed = true;
    navigate();
    assert(on);
    g_btn[B_SELECT].pressed = false;
    g_btn[B_BACK].pressed = true;
    navigate();
    assert(on);
    g_btn[B_BACK].pressed = false;
    it.type = Type::List;
    g_btn[B_RIGHT].pressed = false;
    navigate();
    assert(number == 1);
    int calls = 0;
    it.onRight = [&] { ++calls; };
    g_btn[B_RIGHT].pressed = true;
    navigate();
    assert(number == 1 && calls == 1);
    it.type = Type::Link;
    g_pick = [&](int, int) { ++calls; };
    navigate();
    assert(calls == 2 && !g_pick);
}
''', encoding='utf-8')
    link = ['-Wl,-dead_strip'] if sys.platform == 'darwin' else ['-ffunction-sections', '-fdata-sections', '-Wl,--gc-sections']
    exe = work / 'controls'
    subprocess.run(['c++', '-std=c++17', '-w', '-O1', *includes, *link, cpp, '-o', exe], cwd=work, check=True)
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
        check_chinese(source, work)
        assert 'kAutoVodka[] = {VK_F4, VK_F3, VK_F2, VK_F11, 0,' in code
        assert '.link("First Person"' not in code and '.toggle("Check for Updates"' not in code
        assert 'ini.seti("update_check"' not in code
        check_palette(work)
        if os.name != 'nt' and shutil.which('c++'):
            includes = ['-Isrc', '-I' + str(source / 'tests/sim/shim'), '-I' + str(source / 'sdk/vicehook/inc')]
            check_controls(work, includes)
            subprocess.run(['c++', '-std=c++17', '-w', '-fsyntax-only', *includes,
                            *(src / name for name in ('ui.cpp', 'settings.cpp', 'main.cpp', 'player.cpp',
                                                      'reset.cpp', 'lab.cpp', 'spooner.cpp', 'pads.cpp'))], cwd=work, check=True)
            print('Changed translation units passed syntax checks with the upstream simulation headers.')
        print('Patch, feature ownership and existing settings checks passed.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='unmodified Kerosene checkout')
    check_patch(parser.parse_args().source.resolve())
