"""Prepare a testable candidate without giving either upstream access to the model key."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile

import ai_conflicts
import ai_locales
import ai_overlay
import ai_palette
import ai_styles
from ai_model import MODEL

BAKER = 'crates/larp-gpu/src/overlay/bake_chinese.py'
ATLAS = 'crates/larp-gpu/src/overlay/chinese.bin'
FONT_URL = ('https://raw.githubusercontent.com/google/fonts/'
            'a85815a42757630ce188fdad368c2dfc444d4773/ofl/notosanssc/NotoSansSC%5Bwght%5D.ttf')
OUTPUTS = {ai_conflicts.PATCH, ai_locales.INI, ai_locales.CATALOG, ai_locales.NATIVE,
           ai_locales.JAPANESE, ai_overlay.ZH,
           ai_overlay.PERF, ai_palette.OVERLAY, ATLAS, *ai_styles.FILES}


def git(root, *args):
    return subprocess.check_output(['git', *args], cwd=root).decode().strip()


def snapshot(destination, pin):
    subprocess.run(['git', '-c', 'core.autocrlf=false', 'clone', '-q', '--depth', '1',
                    '--branch', pin['tag'], 'https://github.com/ACDevkit/Kerosene.git', destination], check=True)
    if git(destination, 'rev-parse', 'HEAD') != pin['commit']:
        raise ValueError('Kerosene release changed before adaptation')
    reject_links(destination)


def reject_links(root):
    # Git only tracks regular files in these source trees. Do not read
    # through new links, even when a source-scanning glob would follow one.
    files = subprocess.check_output(['git', 'ls-files', '-s', '-z'], cwd=root)
    if any(row.startswith((b'120000 ', b'160000 ')) for row in files.split(b'\0')):
        raise ValueError('Upstream links or submodules require review')


def glyphs(root):
    # This is the only source-tree Python helper called while preparing a
    # candidate. It must be the reviewed version from before the merge.
    if (root / BAKER).read_bytes() != subprocess.check_output(['git', 'show', 'HEAD:' + BAKER], cwd=root):
        raise ValueError('Review changes to the font generator before updating')
    run = [sys.executable, '-I', '-B', str(root / BAKER)]
    if subprocess.run([*run, '--check'], cwd=root, capture_output=True).returncode == 0:
        return []
    with tempfile.TemporaryDirectory() as tmp:
        font = Path(tmp) / 'chinese.ttf'
        subprocess.run(['curl', '--proto', '=https', '-fsSL', '--max-time', '120', '--retry', '2',
                        '--max-filesize', '20000000', '-o', font, FONT_URL], check=True)
        if os.environ.get('GITHUB_ACTIONS') == 'true':
            # The baker checks SHA-256 before parsing the font. Install only
            # hash-pinned binary wheels, outside the checkout.
            deps = Path(tmp) / 'deps'
            subprocess.run([sys.executable, '-I', '-m', 'pip', '--isolated', 'install', '--no-deps',
                            '--require-hashes', '--only-binary=:all:', '--target', deps,
                            '-r', root / 'integration/ai_fonts.txt'], cwd=tmp, check=True)
            run = [sys.executable, '-I', '-B', '-c',
                   'import sys,runpy; sys.path.insert(0,sys.argv.pop(1)); sys.argv.pop(0); '
                   'runpy.run_path(sys.argv[0],run_name="__main__")', str(deps), str(root / BAKER)]
        subprocess.run([*run, '--font', font], check=True, cwd=tmp)
    return [ATLAS]


def adapt(root, old, new, client, conflicts, *, sources=None):
    """Run against the merged working tree *before* advancing the upstream lock."""
    root = root.resolve()
    reject_links(root)
    solved = ai_conflicts.resolve(root, conflicts, client.choose)
    with tempfile.TemporaryDirectory() as tmp:
        if sources is None:
            before, after = Path(tmp) / 'old', Path(tmp) / 'new'
            snapshot(after, new['kerosene'])
            # Only fetch the previous upstream if replay is actually needed.
            check = ['git', 'apply', '--check', '--ignore-space-change', root / ai_conflicts.PATCH]
            if subprocess.run(check, cwd=after, capture_output=True).returncode:
                snapshot(before, old['kerosene'])
        else:
            before, after = sources
        rewritten = ai_conflicts.rebase_patch(root, before, after, client.choose)
        files = set(rewritten)
        files.update(ai_overlay.adapt(root, after, client.translate))
        files.update(ai_locales.adapt(root, after, client.translate))
        files.update(ai_styles.adapt(root, client.style))
        files.update(ai_palette.adapt(root))
        files.update(glyphs(root))
        if not files <= OUTPUTS:
            raise ValueError('Unexpected AI maintenance output path')
        # Recheck the final patch, including any regenerated palette.
        subprocess.run(['git', 'apply', '--check', '--ignore-space-change', root / ai_conflicts.PATCH],
                       cwd=after, check=True)
    if files:
        git(root, 'add', '--', *sorted(files))
    if git(root, 'diff', '--name-only', '--diff-filter=U') or git(root, 'diff', '--name-only'):
        raise ValueError('Unresolved or unstaged changes remain after AI maintenance')
    changed = sorted(files | set(solved))
    summary = (f'{MODEL} · 请求 {client.calls} 次 · 翻译 {client.translations} 条 · 样式 {client.styles} 项 · '
               f'已解决冲突文件 {len(solved)} 个 · 移植插件补丁 {len(rewritten)} 份')
    print(summary)
    if path := os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(path, 'a', encoding='utf-8') as out:
            print('### 自动维护\n\n' + summary + '\n', file=out)
            for name in changed:
                print(f'- `{name}`', file=out)
    return changed
