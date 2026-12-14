"""Adapt literal declarations in newly added launcher control rules only."""
from __future__ import annotations

from pathlib import Path
import re
import subprocess

FILES = ('launcher/src/shell.css', 'launcher/src/mods.css', 'launcher/src/style.css',
         'launcher/src/pages/first-run.css', 'launcher/src/pages/settings/settings.css',
         'launcher/src/pages/saves.css', 'launcher/src/pages/system.css')
# Skip nested rules, comments, global elements, variables, positioning, icons
# and media dimensions. Keep any property already using a theme variable.
RULE = re.compile(r'(?:^|(?<=[{}]))\s*([.#][\w-]+(?:[ .#:>\w-]*[\w-])?)\s*\{([^{}]*)\}', re.M)
PROP = re.compile(r'(?:^|(?<=;))\s*([\w-]+)\s*:\s*([^;\n]+?)\s*(?=;|$)')
CONTROL = re.compile(r'(?:^|[-_.# ])(?:btn|button|dialog|modal|card|field|panel|label|control|setting|'
                     r'title|hint|row|tab|toast|badge|switch|slider|input|select|menu)(?=$|[-_.: ])')
COLORS = {
    'color': ['fg', 'fg-muted', 'accent', 'accent-fg', 'ok', 'warn', 'danger'],
    'background': ['bg', 'bg-elevated', 'surface', 'surface-hover', 'accent'],
    'border-color': ['border', 'border-strong', 'accent'],
}


def _options(prop, value):
    if prop == 'background-color':
        prop = 'background'
    if prop in COLORS and re.fullmatch(r'#(?:[\da-fA-F]{3}|[\da-fA-F]{6})|black|white', value):
        return [f'var(--{token})' for token in COLORS[prop]]
    if prop == 'border-radius' and re.fullmatch(r'(?:[2-9]|1[0-2])px', value):
        return ['var(--r-in)', 'var(--r)']
    if prop == 'font-family' and re.fullmatch(r"""[a-zA-Z "'\-,]+""", value) and not re.search('mono|icon|symbol', value, re.I):
        return ['var(--font-sans)', 'var(--font-display)']
    if prop == 'font-size' and re.fullmatch(r'(?:1[1-9]|2[0-9]|30)px', value):
        if value not in ('14px', '16px', '24px'):
            return ['14px', '16px'] if int(value[:-2]) < 20 else ['16px', '24px']
    return []


def _plan(before, current):
    existing = {m[1] for m in RULE.finditer(before)}
    for rule in RULE.finditer(current):
        selector, body = rule.groups()
        if (selector in existing or len(selector) > 120 or not CONTROL.search(selector)
                or '/*' in body or re.search(r'kofi|fluxer|wordmark|icon|logo|brand', selector, re.I)):
            continue
        for match in PROP.finditer(body):
            prop, value = match.groups()
            choices = _options(prop, value)
            if choices:
                a, b = match.span(2)
                yield (rule.start(2) + a, rule.start(2) + b), (selector, prop, value, choices)


def adapt(root: Path, choose_style) -> list[str]:
    root = root.resolve()
    changed = []
    for name in FILES:
        path = root / name
        if path.resolve() != path or not path.is_file() or path.stat().st_size > 2 << 20:
            raise ValueError(f'Unexpected stylesheet: {name}')
        before = subprocess.check_output(['git', 'show', 'HEAD:' + name], cwd=root).decode()
        data = path.read_bytes().decode()
        if before == data:
            continue
        plan = list(_plan(before, data))
        if not plan:
            continue
        replacements = []
        for i in range(0, len(plan), 12):
            controls = [entry for _, entry in plan[i:i + 12]]
            for value, control in zip(choose_style(controls), controls, strict=True):
                if value not in control[3]:
                    raise ValueError('Unknown UI style outside the VODKA theme')
                replacements.append(value)
        for ((a, b), _), value in reversed(list(zip(plan, replacements, strict=True))):
            data = data[:a] + value + data[b:]
        path.write_bytes(data.encode())
        changed.append(name)
    return changed
