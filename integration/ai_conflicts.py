"""Resolve small presentation conflicts. Never apply model-authored code or patches."""
from __future__ import annotations

from graphlib import CycleError, TopologicalSorter
import json
from pathlib import Path
import re
import subprocess
import tempfile

PATCH = 'integration/kerosene.patch'
CSS = re.compile(r'launcher/src/(?:shell|style|mods|theme|pages/(?:first-run|saves|system|settings/settings))\.css')
LOCALE = re.compile(r'launcher/src/locales/(?:[a-z]{2}(?:-[A-Z]{2})?|zh-CN/native)\.ts')
ZH = 'crates/larp-hle/src/settings/menu/zh.rs'
HUD = 'crates/larp-gpu/src/overlay.rs'
UI = 'src/ui.cpp'
# The checked-in patch also creates vodka.h and moves two standalone features.
SOURCES = {'src/core.h', *('src/' + name + '.cpp' for name in
           'criminal i18n keybinds lab main pads player reset settings spooner ui vehcustom weather world'.split())}
MOVES = {f'src/{name}.cpp': f'standalone/{name}.cpp' for name in ('firstperson', 'updates')}
HEADER = 'src/vodka.h'
MAX_SIZE = 1 << 20
MARKER = re.compile(r'^(?:<{7}|>{7}|\|{7}|={7}$)', re.M)
STRING = r'"(?:[^"\\]|\\.)*"'
LITERAL = STRING + r"|'[^'\\]*'"
TRANSLATION = re.compile(fr'({LITERAL})\s*:\s*({LITERAL}),')
LABEL = re.compile(fr'({STRING}|ControlRow::\w+) => \({STRING}, {STRING}\),')
STYLE = re.compile(
    r'(--[a-z0-9-]+|(?:min-|max-)?(?:width|height)|(?:font|margin|padding|border)(?:-[a-z-]+)?|'
    r'gap|line-height|color|background(?:-color)?|letter-spacing|opacity):\s*'
    r'(?:var\(--[a-z0-9-]+\)|[\w\s.,#%"\'-])+;')
DIMENSION = re.compile(r'const (CELL_W|ROW_H|TITLE_H|RULE_H|MARGIN|CORNER_INSET): u32 = [0-9]{1,3};')
LAYOUT = re.compile(
    r'((?:(?:constexpr|const) )?(?:float|int) (?:k?(?:RowH|PadX|BannerH|TitleH|FontSize|Padding|Width|Height))'
    r'|th::(?:RowH|PadX|BannerH|TitleH|TextRow|TextTitle|BorderPx)) = [0-9]+(?:\.[0-9]*)?f?;')
PANEL = re.compile(r'(rect\(bx, by, bw, bh), (?:launcher \? th::Panel : )?0x[0-9A-Fa-f]{8}\);')


def _git(folder, *args, data=None, allowed=(0,)):
    result = subprocess.run(['git', '-c', 'core.autocrlf=false', *args], cwd=folder,
                            input=data, capture_output=True)
    if result.returncode not in allowed:
        raise ValueError(f'Git {args[0]} failed during conflict resolution ({result.returncode})')
    return result


def _path(folder, name, *, missing=False):
    path = folder
    for part in ('', *Path(name).parts):
        path /= part
        if path.is_symlink():
            raise ValueError(f'{name}: symbolic link is not allowed')
    if missing and not path.exists():
        return path
    if not path.is_file() or path.stat().st_size > MAX_SIZE or path.stat().st_nlink > 1:
        raise ValueError(f'{name}: missing, oversized or non-regular file')
    return path


def _text(name, data):
    if len(data) > MAX_SIZE or b'\0' in data:
        raise ValueError(f'{name}: oversized or binary file')
    try:
        value = data.decode('utf-8')
    except UnicodeDecodeError:
        raise ValueError(f'{name}: expected UTF-8') from None
    if MARKER.search(value):
        raise ValueError(f'{name}: existing conflict markers')
    return value


def _rows(name, text):
    rows = {}
    if not text:
        return rows
    for line in text.removesuffix('\n').split('\n'):
        row = line.strip()
        if LOCALE.fullmatch(name):
            match = TRANSLATION.fullmatch(row)
        elif name == HUD:
            match = DIMENSION.fullmatch(row)
        elif name == ZH:
            match = LABEL.fullmatch(row)
        elif name == UI:
            match = LAYOUT.fullmatch(row) or PANEL.fullmatch(row)
        else:
            match = STYLE.fullmatch(row)
        if not match:
            raise ValueError(f'{name}: expected presentation values only')
        key = match[1]
        if match.re is TRANSLATION:
            key, value = (json.loads(s) if s.startswith('"') else s[1:-1] for s in match.groups())
            if sorted(re.findall(r'\{\d+\}', key)) != sorted(re.findall(r'\{\d+\}', value)):
                raise ValueError(f'{name}: incompatible translation placeholders')
        if key in rows:
            raise ValueError(f'{name}: duplicated presentation key')
        rows[key] = line
    return rows


def _panel_delta(base, ours, theirs):
    # Git groups edits to the adjoining prompt and field into this hunk.
    # Transfer only the changed fallback RGB(A) literal into the same call.
    # All the other upstream lines must be identical to the base.
    old, left, right = [s.splitlines(keepends=True) for s in (base, ours, theirs)]
    if len(old) != len(right) or len(old) != len(left):
        return None
    changed = [i for i, line in enumerate(right) if line != old[i]]
    if len(changed) != 1:
        return None
    i = changed[0]
    if not all(PANEL.fullmatch(lines[i].strip()) for lines in (old, left, right)):
        return None
    if 'launcher ?' in old[i] or 'launcher ?' in right[i]:
        return None
    def themed(line):
        return line.replace('0x', 'launcher ? th::Panel : 0x')
    if left[i] != themed(old[i]):
        return None
    left[i] = themed(right[i])
    return ''.join(left)


def _decide(name, base, ours, theirs, choose):
    if max(map(len, (base, ours, theirs))) > 4096 or sum(s.count('\n') for s in (base, ours, theirs)) > 48:
        raise ValueError(f'{name}: conflict too large')
    if name == UI and (merged := _panel_delta(base, ours, theirs)) is not None:
        return merged
    before, left, right = (_rows(name, side) for side in (base, ours, theirs))
    if not before.keys() <= left.keys() & right.keys():
        raise ValueError(f'{name}: conflicting deletions require review')
    options = {}
    for key in left.keys() | right.keys():
        values = {left.get(key), right.get(key)} - {None}
        if len(values) > 1:
            values.discard(before.get(key))
        if name == UI and 'launcher ?' in left.get(key, ''):
            values = {left[key]}
        options[key] = values
    if all(len(v) == 1 for v in options.values()):
        # Independent insertions and adjacent edits need no model. Keep both orders.
        order = TopologicalSorter()
        for side in (left, right):
            previous = ()
            for key in side:
                order.add(key, *previous)
                previous = (key,)
        try:
            return ''.join(next(iter(options[key])) + '\n' for key in order.static_order())
        except CycleError:
            raise ValueError(f'{name}: incompatible row order') from None
    answer = choose(name, base, ours, theirs)
    if not isinstance(answer, str) or len(answer) > 8192 or '\r' in answer:
        raise ValueError(f'{name}: invalid conflict response')
    answer = answer.removesuffix('\n') + '\n'
    result = _rows(name, answer)
    if (result.keys() != options.keys() or any(line not in options[key] for key, line in result.items())
            or any([k for k in result if k in side] != list(side) for side in (left, right))):
        raise ValueError(f'{name}: decision added, reordered or dropped changes')
    return answer


def _merge(name, base, ours, theirs, choose):
    # Reconstruct from immutable inputs. Never parse the working tree's conflict markers.
    for data in (base, ours, theirs):
        _text(name, data)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for label, data in [('base', base), ('ours', ours), ('theirs', theirs)]:
            (work / label).write_bytes(data)
        result = _git(work, 'merge-file', '--diff3', '-p', 'ours', 'base', 'theirs', allowed=range(9))
    text = result.stdout.decode('utf-8')
    if result.returncode:
        if name in SOURCES - {UI}:
            raise ValueError(f'{name}: non-UI Kerosene conflict')
        pattern = r'^<<<<<<< ours\n(.*?)^\|{7} base\n(.*?)^=======\n(.*?)^>>>>>>> theirs\n'
        def replace(match):
            left, original, right = match.groups()
            return _decide(name, original, left, right, choose)
        text, count = re.subn(pattern, replace, text, flags=re.M | re.S)
        if count != result.returncode:
            raise ValueError(f'{name}: unsupported conflict markers')
    merged = text.encode('utf-8')
    _text(name, merged)
    return merged


def resolve(root: Path, conflicts: list[str], choose) -> list[str]:
    """Stage only regular both-modified UI files, after validating the entire batch."""
    if not conflicts:
        return []
    if len(set(conflicts)) != len(conflicts):
        raise ValueError('Duplicate unresolved files')
    # A single launcher change often touches all 13 translation catalogs.
    # Validate the whole batch before any model call, and keep the separate
    # limit on other presentation files. Never guess at executable code.
    other = [name for name in conflicts if not LOCALE.fullmatch(name)]
    blocked = [name for name in other if not (CSS.fullmatch(name) or name in (ZH, HUD))]
    if blocked:
        raise ValueError(f'Conflicts outside launcher/overlay UI allowlist, review required: {blocked!r}')
    if len(conflicts) - len(other) > 16 or len(other) > 12:
        raise ValueError('Too many unresolved catalogs or presentation files')
    pending = {}
    for name in conflicts:
        path = _path(root, name)
        stages = _git(root, 'ls-files', '-u', '-z', '--', name).stdout.split(b'\0')[:-1]
        blobs = []
        for stage, entry in enumerate(stages, 1):
            mode, oid, number = entry.partition(b'\t')[0].decode().split()
            if mode != '100644' or int(number) != stage or int(_git(root, 'cat-file', '-s', oid).stdout) > MAX_SIZE:
                raise ValueError(f'{name}: unsafe conflict stage')
            blobs.append(_git(root, 'cat-file', 'blob', oid).stdout)
        if len(blobs) != 3:
            raise ValueError(f'{name}: expected both-modified conflict')
        pending[path] = _merge(name, *blobs, choose)
    for path, merged in pending.items():
        path.write_bytes(merged)
    _git(root, 'add', '--', *conflicts)
    return list(conflicts)


def _patch_files(patch):
    text = _text(PATCH, patch)
    pairs = {}
    for line in text.splitlines():
        if not line.startswith('diff --git '):
            continue
        match = re.fullmatch(r'diff --git a/(\S+) b/(\S+)', line)
        if not match:
            raise ValueError('Unexpected patch path')
        src, dst = match.groups()
        if src in pairs or not (src == dst and src in SOURCES | {HEADER} or MOVES.get(src) == dst):
            raise ValueError(f'{src!r}: unexpected Kerosene patch target')
        pairs[src] = dst
    if not pairs or re.search(r'^(?:old mode|new mode|deleted file|copy |GIT binary|new file mode (?!100644))', text, re.M):
        raise ValueError('Unsupported Kerosene patch format')
    return pairs


def _snapshot(work, source, pairs):
    _git(work, 'init', '-q')
    for src, dst in pairs.items():
        if src != dst or src == HEADER:
            if _path(source, dst, missing=True).exists():
                raise ValueError(f'{dst}: upstream now owns integration path')
        if src != HEADER:
            data = _path(source, src).read_bytes()
            _text(src, data)
            (work / src).parent.mkdir(parents=True, exist_ok=True)
            (work / src).write_bytes(data)
    _git(work, 'add', '-f', '--all')
    return _git(work, 'write-tree').stdout.decode().strip()


def rebase_patch(root: Path, old: Path, new: Path, choose) -> list[str]:
    """Replay the trusted patch in isolated repositories without running upstream code."""
    path = _path(root, PATCH)
    patch = path.read_bytes()
    pairs = _patch_files(patch)
    with tempfile.TemporaryDirectory() as tmp:
        before, after = Path(tmp) / 'old', Path(tmp) / 'new'
        before.mkdir()
        after.mkdir()
        tree = _snapshot(after, new, pairs)
        apply = ('apply', '--ignore-space-change')
        stats = _git(after, *apply, '--numstat', '-z', data=patch).stdout
        targets = [entry.split(b'\t')[-1].decode() for entry in stats.split(b'\0')[:-1]]
        if sorted(targets) != sorted(pairs.values()):
            raise ValueError('Patch paths do not match the declared targets')
        if not _git(after, *apply, '--check', data=patch, allowed=(0, 1)).returncode:
            return []
        original = _snapshot(before, old, pairs)
        _git(before, *apply, '--index', data=patch)
        changed = _git(before, 'diff', '--cached', '--no-renames', '--name-only', '-z', original).stdout
        if set(changed.decode().split('\0')[:-1]) != pairs.keys() | set(pairs.values()):
            raise ValueError('Unexpected paths in Kerosene patch')
        for src, dst in pairs.items():
            local = _path(before, dst).read_bytes()
            _text(dst, local)
            if src != dst:
                if local != (old / src).read_bytes():
                    raise ValueError(f'{src}: expected pure rename')
                (after / dst).parent.mkdir(exist_ok=True)
                (after / src).rename(after / dst)
            elif src == HEADER:
                (after / dst).write_bytes(local)
            else:
                merged = _merge(src, (old / src).read_bytes(), local, (after / src).read_bytes(), choose)
                (after / src).write_bytes(merged)
        _git(after, 'add', '-f', '--all')
        updated = _git(after, 'diff', '--cached', '--find-renames=100%', '--no-ext-diff',
                       '--no-textconv', '--no-color', '--src-prefix=a/', '--dst-prefix=b/', tree).stdout
        if _patch_files(updated) != pairs:
            raise ValueError('Rebase dropped or changed Kerosene patch targets')
        _git(after, 'read-tree', '--reset', '-u', tree)
        _git(after, *apply, '--check', data=updated)
    path.write_bytes(updated)
    return [PATCH]
