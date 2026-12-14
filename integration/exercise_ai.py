"""Exercise the production adapters on disposable, diverged copies. Never publish."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import ai_locales
import ai_overlay
from ai_maintain import ATLAS, BAKER, adapt, git, snapshot
from ai_model import Muse

CSS = 'launcher/src/shell.css'
ROOT = Path(__file__).resolve().parents[1]


def edit(path, before, after):
    text = path.read_bytes().decode()
    if text.count(before) != 1:
        raise ValueError(f'Refresh exercise fixture for {path.name}')
    path.write_bytes(text.replace(before, after).encode())


def add(path, text):
    with path.open('a', encoding='utf-8') as target:
        target.write('\n' + text + '\n')


def exercise(client, plugin=None):
    pin = json.loads((ROOT / 'integration/upstreams.json').read_bytes())
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp).resolve()
        root = work / 'candidate'
        subprocess.run(['git', 'clone', '-q', '--no-hardlinks', ROOT, root], check=True)
        git(root, 'remote', 'remove', 'origin')
        git(root, 'config', 'user.email', 'exercise@example.invalid')
        git(root, 'config', 'user.name', 'VODKA exercise')
        if plugin is None:
            plugin = work / 'old'
            snapshot(plugin, pin['kerosene'])
        new = work / 'new'
        shutil.copytree(plugin, new, ignore=shutil.ignore_patterns('.git'))
        # Upstream edited the original input box next to the launcher version.
        edit(new / 'src/ui.cpp', '0x0B0814FA', '0x110000FF')
        source = 'Show %d cached items'
        key = ai_locales.text_key(source)
        add(new / 'data/locales/en-US.ini', f'{key}={source}')

        # Create a real three-way conflict on one property, and a new control.
        shared = '.exercise-label {\n  font-size: 14px;\n}'
        add(root / CSS, shared + '\n/* Separate the added control from the conflict. */')
        git(root, 'commit', '-qam', '演练公共基线')
        git(root, 'branch', 'exercise-fork')
        git(root, 'checkout', '-qb', 'exercise-upstream')
        edit(root / CSS, shared, shared.replace('14px', '15px'))
        add(root / CSS, '.exercise-card {\n  color: #EEEEEE;\n  border-radius: 7px;\n}')
        anchor = 'pub const SETTINGS: &[Setting] = &['
        edit(root / ai_overlay.SETTINGS, anchor, anchor +
             '\n    untested("ci_demo", "Shader cache size", "Show the shader cache size.", '
             '0x600, Kind::Bool, SWITCH, When::Now),')
        edit(root / ai_overlay.PERF, 'line("Render",', 'line("Frame delay",')
        add(root / ai_overlay.ZH, '#[cfg(test)] const AI_DEMO: &str = "鹭";')
        git(root, 'commit', '-qam', '演练上游变更')
        git(root, 'checkout', '-q', 'exercise-fork')
        edit(root / CSS, shared, shared.replace('14px', '16px'))
        git(root, 'commit', '-qam', '演练本地字号')
        merge = subprocess.run(['git', 'merge', '--no-ff', '--no-commit', 'exercise-upstream'], cwd=root)
        conflicts = git(root, 'diff', '--name-only', '--diff-filter=U').splitlines()
        if merge.returncode != 1 or conflicts != [CSS]:
            raise RuntimeError('Expected one presentation conflict')

        changed = adapt(root, pin, pin, client, conflicts, sources=(plugin, new))
        expected = {CSS, ATLAS, ai_overlay.ZH, ai_overlay.PERF, ai_locales.CATALOG,
                    ai_locales.INI, 'integration/kerosene.patch'}
        if set(changed) != expected or client.conflicts != 1 or client.styles != 2 or client.translations < 4:
            raise RuntimeError('Some exercise paths were skipped')
        css = (root / CSS).read_text()
        if shared.replace('14px', '16px') not in css or css.split('.exercise-card {')[-1].count('var(--') != 2:
            raise RuntimeError('Theme or typography check failed')
        ini = (root / ai_locales.INI).read_text()
        if not any(row.startswith(key + '=') and '%d' in row for row in ini.splitlines()):
            raise RuntimeError('Missing Kerosene translation or placeholder')
        label = ai_locales._catalog((root / ai_locales.CATALOG).read_text())['Shader cache size']
        if label != client.menu_labels['Shader cache size']:
            raise RuntimeError('Launcher and F10 setting names diverged')
        if '"ci_demo" =>' not in (root / ai_overlay.ZH).read_text() or '"Frame delay" =>' not in (root / ai_overlay.PERF).read_text():
            raise RuntimeError('Missing F9 or F10 translation')
        git(new, 'apply', '--ignore-space-change', str(root / 'integration/kerosene.patch'))
        menu = (new / 'src/ui.cpp').read_text()
        box = menu.split('if (g_text.active && launcher) {', 1)[-1].split('} else if (g_text.active) {', 1)
        if (len(box) != 2 or 'radius(8), th::Panel)' not in box[0]
                or 'rect(bx, by, bw, bh, 0x110000FF)' not in box[1]):
            raise RuntimeError('Lost the integrated theme or the upstream input color')
        subprocess.run([sys.executable, '-I', '-B', root / BAKER, '--check'], check=True)
        print('Verified launcher, F4, F9, F10, glyphs, theme, conflict resolution and patch replay. No publication.')


if __name__ == '__main__':
    exercise(Muse(os.environ.pop('OPENCODE_GO_API_KEY', None)))
