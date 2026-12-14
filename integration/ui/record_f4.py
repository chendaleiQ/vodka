"""Exercise patched Kerosene's real menu and key handler without the game.

Run under Linux or macOS with a clean, pinned Kerosene checkout. The output
is the ViceHook drawing stream, rendered separately using Windows DirectWrite.
"""
from pathlib import Path
import argparse
import runpy
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent


def block(src, start, end):
    a = src.index(start)
    return src[a:src.index(end, a)]


def check_output(output, height):
    states = {'home': {'进入'}, 'width': {'0.250'}, 'preview': {'0.255', '确认', '取消'},
              'cancel': {'0.250'}, 'confirm': {'0.255'}, 'toggle': {'Kerosene', '显示 VODKA 标志'}, 'reset': {'确认', '取消'},
              'reset-cancel': {'0.255'}, 'reset-done': {'0.250'}}
    for state, required in states.items():
        path = output / f'f4-{state}-{height}.txt'
        labels = []
        for line in path.read_text(encoding='utf-8').splitlines()[1:]:
            parts = line.split(' ', 6)
            x, y = map(float, parts[1:3])
            if parts[0] == 'T':
                labels.append(parts[6])
            elif parts[0] == 'R':
                x += float(parts[3])
                y += float(parts[4])
            if not (0 <= x <= 1.00001 and 0 <= y <= 1.00001):
                raise ValueError(f'{path.name}: offscreen command {line}')
        if state in ('width', 'toggle') and ('开启' in labels or labels.count('关闭') != 1):
            raise ValueError(f'{path.name}: switch duplicated its state in text')
        if (required.difference(labels) or (state == 'home' and labels.count('进入') != 2)
                or any(c in text for text in labels for c in '›»<>')
                or any(text.startswith(('。', '，', '！', '？')) for text in labels)):
            raise ValueError(f'{path.name}: unexpected menu content {labels}')


def capture(source, output):
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        w = Path(folder)
        for directory in ('src', 'include', 'tests/sim/shim', 'sdk/vicehook/inc', 'data/locales'):
            shutil.copytree(source / directory, w / directory)
        subprocess.run(['git', 'apply', '--ignore-space-change', HERE.parent / 'kerosene.patch'], cwd=w, check=True)
        zh = runpy.run_path(str(HERE.parent / 'kerosene-zh.py'))
        locales = w / 'data/locales'
        (locales / 'zh-CN.ini').write_bytes(zh['merge']((locales / 'en-US.ini').read_bytes(),
                                                       (locales / 'zh-CN.ini').read_bytes()))
        (w / 'mods').mkdir()
        (w / 'data').rename(w / 'mods/Kerosene')
        # Load the menu declarations from this release, including translated
        # descriptions, settings ranges, keys, callbacks, and their actual order.
        # The game modules behind unvisited pages are deliberately not linked.
        main = (w / 'src/main.cpp').read_text(encoding='utf-8')
        settings = (w / 'src/settings.cpp').read_text(encoding='utf-8')
        home = block(main, 'ui::get(home).rebuild', '\n}')
        appearance = block(settings, 'ui::get(appearanceM)\n', '    ui::get(advancedM)\n')
        prefs = block(settings, 'ui::get(id)\n        .link("Appearance"', '\n\n')
        (w / 'pages.inc').write_text('\n'.join((home, prefs, appearance)), encoding='utf-8')
        # Supply the simulated window dimensions, leaving the actual viewport
        # queries and coordinate calculations in ui.cpp untouched.
        shim = w / 'tests/sim/shim/windows.h'
        code = shim.read_text(encoding='utf-8')
        old = 'r->right=1920;r->bottom=1080;'
        if code.count(old) != 1:
            raise ValueError('Review changed Kerosene window shim')
        shim.write_text(code.replace(old, 'extern int screenH; r->right=screenH*16/9;r->bottom=screenH;'),
                        encoding='utf-8')
        link = '-Wl,-dead_strip' if sys.platform == 'darwin' else '-Wl,--gc-sections'
        subprocess.run(['c++', '-O1', '-std=c++17', '-ffunction-sections', '-fdata-sections', link,
                        '-I.', '-Itests/sim/shim', '-Isdk/vicehook/inc', '-Isrc',
                        HERE / 'record_f4.cpp', 'src/util.cpp', 'src/i18n.cpp', '-o', 'capture'], cwd=w, check=True)
        for height in (720, 1080, 1440, 2160):
            subprocess.run([w / 'capture', output, str(height)], cwd=w, check=True)
            check_output(output, height)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    capture(args.source, args.output)
