"""Resolve release tags, merge the VODKA release and stamp an independent version.

Run only in a clean, disposable checkout. No credentials with write access are
needed. The publish job promotes this exact commit only after the Windows tests.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess

from ai_maintain import adapt as maintain
from ai_model import Muse

LOCK = Path('integration/upstreams.json')
VODKA = 'skuza-oss/vodka'
KEROSENE = 'ACDevkit/Kerosene'
VERSIONS = {
    'launcher/package.json': r'("version": ")',
    'launcher/src-tauri/tauri.conf.json': r'("version": ")',
    'launcher/src-tauri/Cargo.toml': r'(name = "larp-launcher"\nversion = ")',
    'launcher/src-tauri/Cargo.lock': r'(name = "larp-launcher"\nversion = ")',
}


def run(*args):
    return subprocess.check_output(args, text=True, encoding='utf-8').strip()


def git(*args):
    return run('git', *args)


def latest(repo):
    release = json.loads(run('gh', 'api', f'repos/{repo}/releases/latest'))
    tag = release['tag_name']
    # Kerosene publishes its alpha series as normal GitHub releases.
    suffix = r'(?:-[0-9a-zA-Z.]+)?' if repo == KEROSENE else ''
    if release['draft'] or release['prerelease'] or not re.fullmatch(r'v\d+\.\d+\.\d+' + suffix, tag):
        raise ValueError(f'Unexpected {repo} release: {tag!r}')
    ref = f'refs/tags/{tag}'
    refs = {name: sha for sha, name in (s.split() for s in run(
        'git', 'ls-remote', f'https://github.com/{repo}.git', ref, ref + '^{}').splitlines())}
    commit = refs.get(ref + '^{}', refs[ref])
    if not re.fullmatch('[0-9a-f]{40}', commit):
        raise ValueError(f'Missing commit for {tag}')
    pin = dict(tag=tag, commit=commit)
    if repo == KEROSENE:
        name = f'Kerosene-{tag[1:]}-larp.zip'
        asset, = [a for a in release['assets'] if a['name'] == name]
        digest = asset['digest']
        if not re.fullmatch('sha256:[0-9a-f]{64}', digest or '') or not (0 < asset['size'] <= 64 << 20):
            raise ValueError(f'Invalid digest or size for {name}')
        pin['sha256'] = digest[7:]
    return pin


def updater_dependencies(name, text):
    # Both crates are already locked transitively. Add only the launcher's direct
    # dependencies, preserving upstream formatting and all other package entries.
    manifest = name.endswith('Cargo.toml')
    if manifest:
        # Reuse the upstream windows crate so the locked package set is unchanged.
        windows = re.search(r'^windows = \{ [^\n]*features = \[([^\n\]]+)\]', text, re.M)
        if not windows:
            raise ValueError(f'Unexpected Windows dependency in {name}')
        feature = '"Win32_Networking_WinHttp"'
        if feature not in windows[1]:
            text = text[:windows.end(1)] + f', {feature}' + text[windows.end(1):]
    header = (r'^\[dependencies\]$' if manifest else
              r'^name = "larp-launcher"\nversion = "[^"]+"\ndependencies = \[$')
    row = r'[\w-]+ = .+' if manifest else r' "[^"]+",'
    end = r'(?=\n+\[|\n*\Z)' if manifest else r'\n\]$'
    block = re.search(header + rf'((?:\n{row})+)' + end, text, re.M)
    if not block:
        raise ValueError(f'Unexpected launcher dependencies in {name}')
    lines = block[1].splitlines()[1:]
    for crate, version in [('hex', '0.4'), ('ring', '0.17')]:
        entry = f'{crate} = "{version}"' if manifest else f' "{crate}",'
        keys = [line.split()[0].strip('",') for line in lines]
        if crate in keys:
            if entry not in lines:
                raise ValueError(f'Unexpected {crate} dependency in {name}')
            continue
        index = next((i for i, key in enumerate(keys) if key > crate), len(keys))
        lines.insert(index, entry)
    return text[:block.start(1)] + '\n' + '\n'.join(lines) + text[block.end(1):]


def stamped(name, text, pin):
    version = pin['version']
    if name == 'CHANGELOG.md':
        title = (f"## {version} - VODKA + Kerosene\n\n"
                 f"Includes VODKA {pin['vodka']['tag']} and Kerosene {pin['kerosene']['tag']}. "
                 "Use the integrated launcher for updates.\n\n")
        if not text.startswith('# Changelog\n\n'):
            raise ValueError('Unexpected changelog format')
        return '# Changelog\n\n' + title + text[len('# Changelog\n\n'):]
    before = re.escape(pin['vodka']['tag'][1:])
    out, count = re.subn(VERSIONS[name] + before + '"', rf'\g<1>{version}"', text)
    if count != 1:
        raise ValueError(f'Expected one upstream version in {name}, found {count}')
    if name.endswith(('Cargo.toml', 'Cargo.lock')):
        return updater_dependencies(name, out)
    return out


def stamp(pin, previous=None):
    # Only replace files that consist of upstream content plus our version
    # and updater dependencies. A local dependency edit must never be lost in a routine merge.
    for name in [*VERSIONS, 'CHANGELOG.md']:
        if previous:
            raw = git('show', previous['vodka']['commit'] + ':' + name)
            if git('show', 'HEAD:' + name) != stamped(name, raw, previous):
                raise ValueError(f'Manual version conflict in {name}')
        raw = subprocess.check_output(['git', 'show', pin['vodka']['commit'] + ':' + name]).decode()
        Path(name).write_text(stamped(name, raw, pin), encoding='utf-8')
    LOCK.write_text(json.dumps(pin, indent=2) + '\n', encoding='utf-8')


def changed(old, new):
    if old['tag'] == new['tag'] and old != new:
        raise ValueError(f"Upstream moved {old['tag']} or replaced its asset")
    def order(pin):
        base, _, suffix = pin['tag'][1:].partition('-')
        return tuple(map(int, base.split('.'))), not suffix, suffix
    if order(new) < order(old):
        raise ValueError('Refusing an upstream downgrade')
    return old != new


def prepare(force=False):
    client = Muse(os.environ.pop('OPENCODE_GO_API_KEY', None))
    if git('status', '--porcelain'):
        raise RuntimeError('Start from a clean checkout')
    old = json.loads(LOCK.read_text())
    vodka, kerosene = latest(VODKA), latest(KEROSENE)
    core_update = changed(old['vodka'], vodka)
    plugin_update = changed(old['kerosene'], kerosene)
    if not (core_update or plugin_update or force):
        return old
    major, minor, patch = map(int, old['version'].split('.'))
    version = f'{major}.{minor + (patch + 1) // 65536}.{(patch + 1) % 65536}'
    pin = dict(version=version, vodka=vodka, kerosene=kerosene)
    if core_update:
        git('fetch', '--no-tags', f'https://github.com/{VODKA}.git', 'refs/tags/' + vodka['tag'])
        if git('rev-parse', 'FETCH_HEAD^{commit}') != vodka['commit']:
            raise ValueError('VODKA release moved during build')
        git('merge-base', '--is-ancestor', old['vodka']['commit'], vodka['commit'])
        # Preserve this fork's automation. Never import workflow changes
        # into a build that can be promoted without a manual code review.
        result = subprocess.run(['git', 'merge', '--no-ff', '--no-commit', vodka['commit']])
        if result.returncode not in (0, 1) or not Path('.git/MERGE_HEAD').exists():
            raise RuntimeError('Could not start release merge')
        # Never give the model version files. stamp() verifies the previous
        # fork-only edit and regenerates these from the exact upstream revision.
        git('restore', '--source=HEAD', '--staged', '--worktree', '--',
            '.github', 'integration', *VERSIONS, 'CHANGELOG.md')
    if core_update or plugin_update:
        conflicts = git('diff', '--name-only', '--diff-filter=U', '-z').rstrip('\0')
        maintain(Path.cwd(), old, pin, client, conflicts.split('\0') if conflicts else [])
    stamp(pin, old)
    git('add', '--', *VERSIONS, 'CHANGELOG.md', str(LOCK))
    conflicts = git('diff', '--name-only', '--diff-filter=U')
    if conflicts:
        raise RuntimeError('Resolve upstream conflicts before publishing:\n' + conflicts)
    git('commit', '-m', f"build: 同步 VODKA {vodka['tag']} 和 Kerosene {kerosene['tag']}，发布 v{version}")
    return pin


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--force', action='store_true', help='Bump even without upstream changes')
    args = parser.parse_args()
    pin = prepare(args.force)
    tag = 'v' + pin['version']
    print(json.dumps(pin, indent=2))
    if 'GITHUB_OUTPUT' in os.environ:
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as out:
            print('tag=' + tag, file=out)
            print('commit=' + git('rev-parse', 'HEAD'), file=out)
            print('kerosene=' + pin['kerosene']['commit'], file=out)
            print('vodka_tag=' + pin['vodka']['tag'], file=out)
            print('kerosene_tag=' + pin['kerosene']['tag'], file=out)
