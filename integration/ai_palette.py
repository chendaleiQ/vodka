"""Mirror the launcher's literal RGB presets into the F9/F10 and F4 defaults."""
from pathlib import Path
import re

LAUNCHER = 'launcher/src/palette.ts'
OVERLAY = 'crates/larp-gpu/src/overlay.rs'
PATCH = 'integration/kerosene.patch'
PRESETS = 'ember obsidian paper zinc chalk ink'.split()
KEYS = ('bg bg-elevated surface surface-hover border border-strong fg fg-muted fg-subtle '
        'accent accent-fg ok warn danger').split()
BYTE = r'0x[0-9a-fA-F]{2}'


def _block(source, pattern):
    matches = list(re.finditer(pattern, source, re.M | re.S))
    if len(matches) != 1:
        raise ValueError(f'Missing or ambiguous palette anchor: {pattern}')
    return matches[0][1]


def _rows(body, pattern, expected):
    """Require the entire table, including unique names. Reject expressions and spreads."""
    if re.sub(pattern, '', body).strip():
        raise ValueError('Unsupported palette syntax')
    pairs = [(k.strip("'"), v) for k, v in re.findall(pattern, body)]
    if len(pairs) != len(expected) or set(dict(pairs)) != set(expected):
        raise ValueError('Unexpected palette names or color keys')
    return dict(pairs)


def _presets(source):
    meta = _block(source, r'^export const THEME_TOKENS: ThemeTokenMeta\[\] = \[(.*?)^\]')
    _rows(meta, r"\{\s*key: '([a-z-]+)', label: '([^']*)', group: '(?:core|detail)' \},", KEYS)
    table = _block(source, r'^export const PALETTE_PRESETS: PalettePreset\[\] = \[(.*?)^\]')
    groups = _rows(table, r"\{\s*id: '(\w+)',\s*backendPreset: '(?:ember|obsidian|paper|zinc|chalk)',\s*name: '[^']*',\s*"
                          r"tagline: '[^']*',\s*scheme: '(?:dark|light)',\s*tokens: \{([^{}]*)\},\s*\},", PRESETS)
    colors = {}
    for name, body in groups.items():
        tokens = _rows(body, r"('[a-z-]+'|[a-z]+): '#([0-9a-fA-F]{6})',", KEYS)
        colors[name] = {key: rgb.lower() for key, rgb in tokens.items()}
    return colors


def _replace(source, before, after):
    if source.count(before) != 1:
        raise ValueError('Ambiguous palette block')
    return source.replace(before, after)


def _overlay(source, presets):
    table = _block(source, r'^impl OverlayPalette \{(.*?)^    fn from_preset\(')
    blocks = _rows(table, r'const ([A-Z]+): Self = Self \{([^{}]+)\};', [k.upper() for k in PRESETS])
    fields = [key.replace('-', '_') for key in KEYS]
    schema = _block(source, r'^pub struct OverlayPalette \{(.*?)^\}')
    _rows(schema, r'pub (\w+): (\[u8; 3\]),', fields)
    for name, body in blocks.items():
        rows = _rows(body, rf'(\w+): \[({BYTE}, {BYTE}, {BYTE})\],', fields)
        updated = body
        for key, old in rows.items():
            rgb = presets[name.lower()][key.replace('_', '-')]
            new = ', '.join('0x' + rgb[i:i + 2] for i in (0, 2, 4))
            updated = re.sub(rf'\b{key}: \[{old}\]', f'{key}: [{new}]', updated)
        prefix = f'const {name}: Self = Self {{'
        source = _replace(source, prefix + body, prefix + updated)
    return source


def _patch(source, presets):
    header = _block(source, r'^diff --git a/src/vodka\.h b/src/vodka\.h\r?\nnew file mode 100644\r?\n'
                            r'index [0-9a-f.]+\r?\n--- /dev/null\r?\n\+\+\+ b/src/vodka\.h\r?\n'
                            r'@@ -0,0 \+1,\d+ @@\r?\n((?:\+[^\n]*\n)+)')
    # Restore the patch prefixes byte-for-byte, including empty lines and CRLF.
    code = re.sub(r'^\+', '', header, flags=re.M)
    keys = _block(code, r'constexpr const char\* keys\[\] = \{(.*?)\};')
    enum = _block(code, r'enum Token \{ (.*?) \};')
    if (keys.split() != (', '.join(f'"{key}"' for key in KEYS)).split()
            or enum != 'Bg, Elevated, Surface, Hover, Border, Strong, Fg, Muted, Subtle, Accent, Ink, Ok, Warn, Danger, Count'):
        raise ValueError('Unexpected F4 token order')
    table = _block(code, r'Palette palette; \} presets\[\] = \{(.*?)\};')
    groups = _rows(table, r'\{"(\w+)", \{\{([^{}]+)\}\}\},', PRESETS)
    for name, body in groups.items():
        rgba = r'0x[0-9a-fA-F]{6}[fF]{2}'
        if not re.fullmatch(rf'{rgba}(?:,\s*{rgba}){{13}}', body):
            raise ValueError('Expected 14 opaque RGBA literals')
        colors = iter('0x' + presets[name][key] + 'ff' for key in KEYS)
        new = re.sub(rgba, lambda _: next(colors), body)
        prefix = '{"' + name + '", {{'
        code = _replace(code, prefix + body, prefix + new)
    return _replace(source, header, re.sub(r'^(?=.)', '+', code, flags=re.M | re.S))


def adapt(root: Path) -> list[str]:
    root = root.resolve()
    data = {}
    for name in (LAUNCHER, OVERLAY, PATCH):
        path = root / name
        if path.resolve() != path:
            raise ValueError(f'Unexpected symlink for {name}')
        data[name] = path.read_bytes().decode()
    presets = _presets(data[LAUNCHER])
    results = {OVERLAY: _overlay(data[OVERLAY], presets), PATCH: _patch(data[PATCH], presets)}
    changed = [name for name in results if results[name] != data[name]]
    for name in changed:
        (root / name).write_bytes(results[name].encode())
    return changed
