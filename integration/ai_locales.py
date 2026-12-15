"""Fill missing Simplified Chinese strings without running code from either upstream."""
from __future__ import annotations

import ast
import json
from pathlib import Path
import re
import runpy
import subprocess

# Load the trusted integration helper alongside this script, never from the candidate.
_zh = runpy.run_path(str(Path(__file__).with_name('kerosene-zh.py')))
entries, text_key, FORMAT = (_zh[name] for name in ('entries', 'text_key', 'FORMAT'))
INI = 'integration/kerosene-zh.ini'
CATALOG = 'launcher/src/locales/zh-CN.ts'
# Japanese first shipped after the fork added Delete binding and the signed mirror.
JAPANESE = 'launcher/src/locales/ja.ts'
JA_EXTRAS = {
    'Delete clears this binding.': 'Delete キーでこの割り当てを解除します。',
    'Bind Delete key': 'Delete キーを割り当てる',
    'Tencent Cloud': 'Tencent Cloud',
    'Check for updates (Tencent Cloud → GitHub)': '更新を確認 (Tencent Cloud → GitHub)',
    'VODKA v{0} — check for updates (Tencent Cloud → GitHub)': 'VODKA v{0} — 更新を確認 (Tencent Cloud → GitHub)',
}
NATIVE = 'launcher/src/locales/zh-CN/native.ts'
CONTROL = re.compile(r'[\x00-\x1f\x7f-\x9f\u2028-\u202e\u2066-\u2069]')
TOKENS = re.compile(r'\{\d+\}|</?[a-zA-Z]+>')
LITERAL = r"'(?:\\.|[^'\\\n])*'|" + r'"(?:\\.|[^"\\\n])*"'
BRAND = re.compile(r'Xbox|PlayStation|DLSS|XeSS|FSR|RCAS|CAS|NVIDIA Reflex|VODKA|HDR10|Series [XS]|USB|LS\+RS|[LR][SBT]|[A-Z]|MB|GB|MiB|GiB|vodka\.exe')


def _read(path):
    if path.resolve() != path or not path.is_file() or path.stat().st_size > 8 << 20:
        raise ValueError(f'Invalid locale or source file: {path.name}')
    return path.read_bytes().decode('utf-8')


def _code(data):
    return re.sub(rf'({LITERAL})|//[^\n]*|/\*.*?\*/', lambda m: m[1] or ' ', data, flags=re.S)


def _translations(context, sources, translate):
    texts = sorted(set(sources))
    if any(CONTROL.search(text) or not text.strip() or text == '__proto__' for text in texts):
        raise ValueError('Invalid locale input')
    # A bare counter such as "%d / %d" has no English wording to translate.
    result = {s: s for s in texts if not re.search('[a-zA-Z]', FORMAT.sub('', TOKENS.sub('', s)))}
    texts = [s for s in texts if s not in result]
    if not texts:
        return result
    values = translate(context, texts)
    for source, value in zip(texts, values, strict=True):
        if (not isinstance(value, str) or CONTROL.search(value) or not re.search(r'[\u3400-\u9fff]', value)
                or FORMAT.findall(value) != FORMAT.findall(source) or value.count('%') != source.count('%')
                or sorted(TOKENS.findall(value)) != sorted(TOKENS.findall(source))
                or any(value.count(c) != source.count(c) for c in '<>{}')
                or re.findall(r'<[^>]+>', value) != re.findall(r'<[^>]+>', source)
                or re.search(r'%(?:\d+\$)?(?:hh|ll|[hljztL])?n', value)):
            raise ValueError('Unsafe or incomplete Chinese translation')
        # Some labels are sentence fragments joined without a separate delimiter.
        leading = source[:len(source) - len(source.lstrip())]
        trailing = source[len(source.rstrip()):]
        result[source] = leading + value.strip() + trailing
    return result


def _kerosene(data, folder, translate):
    en, zh = [entries(_read(folder / f'data/locales/{name}.ini').encode()) for name in ('en-US', 'zh-CN')]
    objects = _read(folder / 'data/objects.txt').removeprefix('\ufeff')
    groups = {'name.category.' + row.partition('|')[0] for row in objects.splitlines()
              if '|' in row and not row.startswith('#')}
    output, seen, section = [], set(), ''
    additions = {'missing': {}, 'replace': {}, 'source': {}, 'category': {}}
    for raw in data.splitlines(keepends=True):
        line = raw.rstrip('\r\n')
        if line.startswith('['):
            section = line[1:-1]
            if section not in additions:
                raise ValueError('Unknown Kerosene translation section')
        elif line and not line.startswith('#'):
            name, value = line.split('=', 1)
            key = (text_key(name) if section == 'source' else
                   'name.category.' + name if section == 'category' else name)
            if section in ('missing', 'replace') and key not in en:
                continue  # retired upstream key
            if section == 'category' and key not in groups and key not in en:
                continue
            if key in seen or not value.strip():
                raise ValueError('Invalid local Kerosene dictionary')
            seen.add(key)
            if section == 'replace' and key not in zh:
                # Keep a curated translation even when the upstream drops its override target.
                additions['missing'][key] = value
                continue
        output.append(raw)

    pending = {}
    for key, source in en.items():
        if not (key in groups or key.startswith('text.') or
                (key.startswith('name.category.') and not re.fullmatch('[JL][0-9]+', source))):
            continue
        if key not in seen and not zh.get(key, '').strip():
            pending['replace' if key in zh else 'missing', key] = source
    for key in groups - en.keys() - seen - zh.keys():
        name = key.removeprefix('name.category.')
        pending['category', name] = name

    # Only simple, complete literals. Kerosene forbids printf when en-US.ini lacks the key.
    for path in sorted((folder / 'src').glob('*.cpp')):
        if path.stem in ('firstperson', 'updates'):
            continue
        for match in re.finditer(r'(?:i18n::tr|\.(?:link|toggle|action|integer|real|list|info))'
                                 r'\(\s*("(?:\\["\\]|[^"\\\n])*")\s*[,)]', _code(_read(path))):
            name = json.loads(match[1])
            key = text_key(name)
            if (key not in en and key not in seen and key not in zh and re.search('[a-zA-Z]', name)
                    and not any(c in name for c in '%=') and not name.startswith(('#', '['))):
                pending['source', name] = name

    translated = _translations('Kerosene F4 menu labels, hints and object categories', pending.values(), translate)
    for (section, name), source in pending.items():
        if not name or CONTROL.search(name) or name.startswith(('#', '[')) or '=' in name:
            raise ValueError('Unsafe Kerosene dictionary key')
        additions[section][name] = translated[source]
    newline = '\r\n' if '\r\n' in data else '\n'
    for section, items in additions.items():
        if items:
            output.append(newline + f'[{section}]' + newline)
            output.extend(f'{key}={items[key]}{newline}' for key in sorted(items))
    return ''.join(output)


def _catalog(data):
    # Launcher dictionaries are JSON objects in a TypeScript export.
    start = re.search(r'\bexport\s+default\s*\{', data)
    if not start:
        raise ValueError('Unknown launcher catalog layout')
    literal = data[start.end() - 1:data.rindex('}') + 1]
    return json.loads(re.sub(r',\s*}$', '}', literal))


def _previous(root, files):
    # During a release merge HEAD still holds the last integrated version.
    if not (root / '.git').exists():
        return {}
    names = subprocess.check_output(['git', 'diff', '--name-only', '-z', '--no-ext-diff', 'HEAD', '--',
                                     'launcher/src/locales', 'launcher/src-tauri/src'], cwd=root).decode().split('\0')
    result = {}
    for path in files:
        name = path.relative_to(root).as_posix()
        if name in names:
            previous = subprocess.run(['git', 'cat-file', 'blob', 'HEAD:' + name], cwd=root,
                                      stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            result[path] = previous.stdout.decode()
    return result


def _frontend(root):
    # Mirrors the common literal cases in launcher/tests/localization.test.mjs.
    pattern = re.compile(
        r"(?:\b(?:t|tx|backendText)\(\s*|\b(?:label|shortLabel|help|description|placeholder|title|"
        r"offHint|tagline|message|detail|pad):\s*)"
        rf"({LITERAL})(?=\s*[,}})\]])")
    source = root / 'launcher/src'
    for path in sorted([*source.glob('*.ts'), *(source / 'pages').rglob('*.ts')]):
        for match in pattern.finditer(_code(_read(path))):
            yield ast.literal_eval(match[1])
    settings = root / 'crates/larp-game/src/settings.rs'
    if settings.is_file():
        yield from re.findall(r'(?:label:\s*|untested\("[^"]+",\s*)"([^"\n]+)"', _code(_read(settings)))


def _rust(data):
    data = re.split(r'#\[cfg\(test\)\]\s*mod tests', data)[0]
    data = re.sub(r'(?ms)^#\[test\].*?^}', '', data)
    data = _code(data)
    messages = {json.loads(literal) for literal in re.findall(
        r'(?:\.context\(|anyhow!\(|bail!\(|ensure!\([^;]+?,\s*|output\.message\(|detail:\s*|'
        r'emit_progress\(\s*app,\s*"\w+",\s*(?:format!\()?)\s*("(?:\\["\\]|[^"\\\n])*")', data)
        if ' ' in literal}
    messages.update(json.loads(literal) for literal in re.findall(r'("(?:\\["\\]|[^"\\\n])*")\.into\(\)', data)
                    if re.search(r'0x[0-9A-F]{8}|exit 78', literal))
    return messages


def _quote(text):
    return json.dumps(text, ensure_ascii=False)


def _insert(data, marker, rows):
    if not rows:
        return data
    if data.count(marker) != 1:
        raise ValueError('Unexpected launcher locale layout')
    newline = '\r\n' if '\r\n' in data else '\n'
    return data.replace(marker, marker + newline + newline.join(rows), 1)


def _launcher(root, catalog, native, translate):
    locales = sorted((root / 'launcher/src/locales').glob('*.ts'))
    rust = sorted((root / 'launcher/src-tauri/src').rglob('*.rs'))
    previous = _previous(root, locales + rust)
    known = _catalog(catalog)
    backend = root / 'launcher/src/backend-text.ts'
    templates = {ast.literal_eval(m[1]) for m in re.finditer(
        rf'^\s*\[/[^\n]+/[gi]*,\s*({LITERAL})\]', _read(backend) if backend.is_file() else '', re.M)}
    required = {s for s in _frontend(root) if re.search('[a-zA-Z]', s) and not BRAND.fullmatch(s)}
    required.update(templates)
    # Older catalogs retain obsolete strings. Take only shared keys and new upstream additions.
    catalogs = []
    for path in locales:
        if path.name == 'zh-CN.ts':
            continue
        keys = set(_catalog(_read(path)))
        catalogs.append(keys)
        if path.stem in ('en', 'en-US'):
            required.update(keys)
        elif path in previous and previous[path]:
            required.update(keys - _catalog(previous[path]).keys())
    if catalogs:
        required.update(set.intersection(*catalogs))

    native_keys = {ast.literal_eval(m[1]) for m in re.finditer(rf'^\s*({LITERAL})\s*:', native, re.M)}
    fixed, patterns = set(), {}
    for path in rust:
        messages = _rust(_read(path))
        fixed.update(s for s in messages if '{' not in s and s not in native_keys
                     and s not in ('Downloading vodka-win64.zip', 'Downloading SHA256SUMS.txt'))
        if path not in previous:
            continue
        for source in messages - _rust(previous[path]):
            # One simple Rust argument only. Escape all literal regexp characters here.
            match = re.fullmatch(r'([^{}]{6,})\{\w*\}([^{}]*)', source)
            if match:
                template = match[1] + '{0}' + match[2]
                regex = '^' + re.escape(match[1]) + '(.+)' + re.escape(match[2]) + '$'
                prefix = '  [new RegExp(' + _quote(regex) + '), '
                if prefix not in native and template not in templates:
                    patterns[template] = prefix
    fixed -= known.keys() | required
    required -= known.keys()
    translated = _translations('VODKA launcher settings, labels and status messages', required, translate)
    rows = [f'  {_quote(s)}: {_quote(v)},' for s, v in translated.items()]
    catalog = _insert(catalog, 'export default {', rows)
    translated.update(_translations('VODKA launcher native errors and diagnostics',
                                     fixed | (patterns.keys() - known.keys() - required), translate))
    translated.update(known)
    rows = [f'  {_quote(s)}: {_quote(translated[s])},' for s in sorted(fixed)]
    native = _insert(native, 'const messages: Record<string, string> = {', rows)
    rows = [patterns[s] + _quote(translated[s].replace('$', '$$').replace('{0}', '$1')) + '],'
            for s in sorted(patterns)]
    if rows:
        # Handwritten cases retain priority over generated patterns.
        before, marker, rest = native.partition('const formatted: readonly [RegExp, string][] = [')
        body, close, after = rest.partition('\n]')
        if not marker or not close:
            raise ValueError('Unexpected native launcher format table')
        newline = '\r\n' if '\r\n' in native else '\n'
        native = before + marker + body.rstrip('\r') + newline + newline.join(rows) + newline + ']' + after
    return catalog, native


def adapt(root: Path, kerosene: Path, translate) -> list[str]:
    root = root.resolve()
    before = {name: _read(root / name) for name in (INI, CATALOG, NATIVE)}
    after = {INI: _kerosene(before[INI], kerosene.resolve(), translate)}
    after[CATALOG], after[NATIVE] = _launcher(root, before[CATALOG], before[NATIVE], translate)
    if (root / JAPANESE).is_file():
        before[JAPANESE] = data = _read(root / JAPANESE)
        existing = _catalog(data)
        rows = [f'  {_quote(k)}: {_quote(v)},' for k, v in JA_EXTRAS.items() if k not in existing]
        after[JAPANESE] = _insert(data, 'export default {', rows)
    changed = [name for name in after if after[name] != before[name]]
    for name in changed:
        (root / name).write_bytes(after[name].encode())
    return changed
