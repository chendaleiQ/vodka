"""Assemble the Windows package from the two pinned, independently built projects."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / 'dist'
NAME = 'vodka-win64.zip'
SETUP = 'VODKA-Setup.exe'
SOURCE = 'Kerosene-source.zip'
NOTICES = {
    'Kerosene-LICENSE.txt': 'LICENSE',
    'ViceHook-LICENSE.txt': 'sdk/vicehook/LICENSE',
    'ViceHook-NOTICE.md': 'sdk/vicehook/NOTICE.md',
    'THIRD-PARTY.txt': 'release/THIRD-PARTY.txt',
}
DATA = {
    'banner.png', 'locations.txt', 'objects.txt', 'peds.txt', 'scenarios.txt',
    'vehicle_model_parts.txt', 'vehicle_parts.txt', 'vehicles.txt', 'weapons.txt',
    'pricedown/metrics.txt', 'themes/README.txt', 'themes/midnight_gold.ini',
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def valid_data(name):
    return name in DATA or re.fullmatch(
        r'(locales/[a-z]{2}-[A-Z]{2}\.ini|pricedown/[gw]_\d{3}\.png|xmas/[a-z_0-9]+\.png)', name
    ) is not None


def vicehook(archive, expected):
    require(digest(archive) == expected, 'Kerosene release hash mismatch')
    with zipfile.ZipFile(archive) as z:
        name = 'mods/ViceHook.dll'
        require(z.namelist().count(name) == 1 and 0 < z.getinfo(name).file_size < 16 << 20,
                'Missing or ambiguous ViceHook.dll')
        data = z.read(name)
        require(data.startswith(b'MZ'), 'Invalid ViceHook library')
        return data


def inputs(src, archive, pin):
    commit = subprocess.check_output(['git', '-C', src, 'rev-parse', 'HEAD'], text=True).strip()
    require(commit == pin['commit'], 'Unexpected Kerosene commit')
    version = (src / 'src/version.h').read_text(encoding='utf-8')
    require(f'"{pin["tag"][1:]}"' in version, 'Unexpected Kerosene version')
    plugin = (src / 'build/Kerosene.asi').read_bytes()
    require(plugin.startswith(b'MZ') and all(i not in plugin for i in (b'SendInput', b'PrintWindow', b'StretchBlt')),
            'Expected Kerosene release build without the developer lab')
    parts = {'mods/ViceHook.dll': vicehook(archive, pin['sha256']), 'mods/Kerosene.asi': plugin,
             'licenses/Archivo-OFL.txt': (ROOT / 'launcher/src/fonts/OFL.txt').read_bytes()
             + b'\n\nNoto Sans SC (embedded glyphs)\n'
             + (ROOT / 'crates/larp-gpu/src/overlay/NotoSansSC-OFL.txt').read_bytes()}
    for name, rel in NOTICES.items():
        parts['licenses/' + name] = (src / rel).read_bytes()
    for path in (src / 'data').rglob('*'):
        require(not path.is_symlink(), f'Link in Kerosene data: {path}')
        if path.is_file():
            name = path.relative_to(src / 'data').as_posix()
            # 0.13's human-readable catalog is already compiled into the plugin
            # from items_catalog.inc. Keep it in the source ZIP only, so older
            # updaters can still validate the runtime file list.
            if name == 'items.txt':
                continue
            require(valid_data(name), f'Review new Kerosene file before shipping: {name}')
            parts['mods/Kerosene/' + name] = path.read_bytes()
    require(all('mods/Kerosene/' + name in parts for name in DATA | {'locales/en-US.ini', 'locales/zh-CN.ini'}),
            'Missing required Kerosene data')
    merge = runpy.run_path(str(ROOT / 'integration/kerosene-zh.py'))['merge']
    zh = 'mods/Kerosene/locales/zh-CN.ini'
    parts[zh] = merge(parts['mods/Kerosene/locales/en-US.ini'], parts[zh])
    return parts


def assemble(base, parts, out, payload):
    # Build an independent output. Never write mod files to a previous
    # dist/vodka-win64 directory, which might now be a live portable install.
    shutil.copyfile(base, out)
    with zipfile.ZipFile(out, 'a', compression=zipfile.ZIP_DEFLATED) as z:
        for name, data in sorted(parts.items()):
            z.writestr(name, data)
    with zipfile.ZipFile(out) as z:
        names = z.namelist()
        require(len({s.lower() for s in names}) == len(names), 'Duplicate package entry')
        for name in names:
            require(re.fullmatch(r'[a-zA-Z0-9_./-]+', name) and all(
                part not in ('', '.', '..') and not part.endswith('.') for part in name.split('/')),
                f'Unsafe package path: {name}')
        require(z.testzip() is None, 'Invalid package CRC')
        z.extractall(payload)
    return names


def uninstaller(names):
    lines = []
    dirs = set()
    for name in names:
        path = name.replace('/', '\\')
        lines.append(f'Delete "$INSTDIR\\{path}"')
        if name in ('mods/Kerosene.asi', 'mods/ViceHook.dll'):
            for ext in ('.off', '.disabled'):
                lines.append(f'Delete "$INSTDIR\\{path}{ext}"')
        while '\\' in path:
            path = path.rsplit('\\', 1)[0]
            dirs.add(path)
    # Never recurse: user-created files in the same directory must survive.
    lines.extend(f'RMDir "$INSTDIR\\{path}"' for path in sorted(dirs, reverse=True))
    return '\n'.join(lines) + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('archive', type=Path)
    args = parser.parse_args()
    pin = json.loads((ROOT / 'integration/upstreams.json').read_text())
    parts = inputs(args.source, args.archive, pin['kerosene'])
    out = DIST / 'integrated'
    out.mkdir(exist_ok=True)
    base = DIST / NAME
    require(f'{digest(base)}  {NAME}' in (DIST / 'SHA256SUMS.txt').read_text().splitlines(),
            'VODKA portable hash mismatch')
    tool = os.getenv('MAKENSIS') or shutil.which('makensis.exe') or r'C:\Program Files (x86)\NSIS\makensis.exe'
    with tempfile.TemporaryDirectory(dir=DIST) as tmp:
        payload = Path(tmp) / 'payload'
        names = assemble(base, parts, out / NAME, payload)
        script = Path(tmp) / 'uninstall.nsh'
        script.write_text(uninstaller(names), encoding='ascii')
        subprocess.run([tool, '/V2', '/DINTEGRATED', '/DVERSION=' + pin['version'], f'/DPAYLOAD={payload}',
                        f'/DICON={ROOT / "launcher/src-tauri/icons/icon.ico"}', f'/DOUTFILE={out / SETUP}',
                        f'/DUNINSTALL_FILES={script}', str(ROOT / 'scripts/vodka-setup.nsi')], check=True)
    require((out / SETUP).stat().st_size > 1 << 20, 'Unexpected setup file')
    # Include modified sources (also any new files introduced by the patch),
    # but no compiler output, .git data, media demos or local settings.
    with zipfile.ZipFile(out / SOURCE, 'w', compression=zipfile.ZIP_DEFLATED) as z:
        for name in ['LICENSE', 'README.md', 'build.bat', 'release/THIRD-PARTY.txt', 'src', 'sdk', 'data', 'include', 'standalone']:
            root = args.source / name
            for path in sorted(root.rglob('*')) if root.is_dir() else [root]:
                if path.is_file() and not path.is_symlink():
                    rel = path.relative_to(args.source).as_posix()
                    if rel == 'data/locales/zh-CN.ini':
                        z.writestr(rel, parts['mods/Kerosene/locales/zh-CN.ini'])
                    else:
                        z.write(path, rel)
    (out / 'SHA256SUMS.txt').write_text(''.join(f'{digest(out / n)}  {n}\n' for n in (NAME, SETUP, SOURCE)),
                                      encoding='ascii')
    print(f'Packaged {len(names)} files, including {len(parts)} integration files')


if __name__ == '__main__':
    main()
