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
    for src, expected in [('Spooner', '场景编辑器'), ('Max Health', '生命值上限'), ('Spawn by Hash', '按哈希值生成'),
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
            subprocess.run(['c++', '-std=c++17', '-w', '-fsyntax-only', '-Isrc',
                            '-I' + str(source / 'tests/sim/shim'), '-I' + str(source / 'sdk/vicehook/inc'),
                            *(src / name for name in ('ui.cpp', 'settings.cpp', 'main.cpp', 'player.cpp',
                                                      'reset.cpp', 'lab.cpp', 'spooner.cpp', 'pads.cpp'))], cwd=work, check=True)
            print('Changed translation units passed syntax checks with the upstream simulation headers.')
        print('Patch, feature ownership and existing settings checks passed.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='unmodified Kerosene checkout')
    check_patch(parser.parse_args().source.resolve())
