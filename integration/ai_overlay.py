"""Update only Rust display dictionaries. Never execute code from the candidate."""
from __future__ import annotations

import json
from pathlib import Path
import re
import subprocess

SETTINGS = 'crates/larp-game/src/settings.rs'
BINDINGS = 'crates/larp-hle/src/modules/gameinput/mnk.rs'
MENU = 'crates/larp-hle/src/settings/menu.rs'
ZH = 'crates/larp-hle/src/settings/menu/zh.rs'
PERF = 'crates/larp-gpu/src/overlay/perf.rs'
STRING = r'"(?:[^"\\]|\\.)*"'


def _clean(source):
    # Keep comment markers inside literals, including URLs.
    return re.sub(rf'({STRING})|//[^\n]*|/\*.*?\*/', lambda m: m[1] or ' ', source, flags=re.S)


def _items(source):
    """Split one array, struct or call on outer commas, ignoring strings and nested calls."""
    depth = start = 0
    for token in re.finditer(STRING + r'|[][(){},]', source):
        ch = token[0]
        if ch in '[({':
            depth += 1
        elif ch in '])}':
            depth -= 1
        if depth < 0 or (depth == 0 and ch == ','):
            if item := source[start:token.start()].strip():
                yield item
            if depth < 0:
                return
            start = token.end()
    raise ValueError('Unterminated Rust menu definition')


def _pairs(source, name):
    """Extract only the literal labels and descriptions shown by description/control_row_view."""
    result = {}
    if name == 'control':
        view = source.split('fn control_row_view(', 1)[1].split('\n}', 1)[0]
        for m in re.finditer(r'ControlRow::(\w+)\s*=>\s*\(', view):
            label, _, _, about = _items(view[m.end():])
            result[m[1]] = (json.loads(label), json.loads(about))
    else:
        table = 'SETTINGS' if name == 'setting' else 'CONTROLS'
        body = re.search(rf'const {table}:.*?=\s*&\[', source, re.S)
        if not body:
            raise ValueError(f'Missing Rust {table} array')
        for item in _items(source[body.end():]):
            if m := re.match(r'untested\s*\(', item):
                key, label, about, *_ = _items(item[m.end():])
            elif m := re.match(r'(?:Setting|ControlMeta)\s*\{', item):
                fields = dict(field.split(':', 1) for field in _items(item[m.end():]))
                key, label, about = (fields[k] for k in ('key', 'label', 'about'))
            else:
                raise ValueError(f'Unsupported {table} definition')
            key = json.loads(key)
            if key in result:
                raise ValueError(f'Duplicate {table} key {key}')
            result[key] = (json.loads(label), json.loads(about))
    if not result:
        raise ValueError(f'No {name} definitions')
    return result


def _constant(source, name):
    value, = re.findall(rf'\bconst {name}:\s*\w+\s*=\s*(\d+);', source)
    return int(value)


def _fits(text, width, rows=1):
    # Mirror menu.rs::wrap, including word boundaries and Chinese punctuation.
    if rows == 1:
        return sum(1 if ch.isascii() else 2 for ch in text) <= width
    text = text.strip()
    for _ in range(rows):
        used = last_break = 0
        previous = ' '
        for i, ch in enumerate(text):
            if ((ch.isspace() or not ch.isascii() or not previous.isascii())
                    and ch not in '，。！？、）」' and previous not in '（「'):
                last_break = i
            used += 1 if ch.isascii() else 2
            if used > width:
                if i == 0:
                    return False
                text = text[last_break or i:].lstrip()
                break
            previous = ch
        else:
            return True
    return not text


def _translate(translate, limit, texts, fits, require_change):
    """Retry only overflows, always from the original rather than a lossy intermediate."""
    task, width, rows = limit
    pending = list(dict.fromkeys(texts))
    accepted = {}
    for attempt in range(2):
        if not pending:
            return accepted
        context = (f'{task}。简体中文，最多 {rows} 行，每行 {width} 列，ASCII 占一列，其余字符占两列。'
                   '不要插入换行，保留型号、数字、按键、条件和限制。')
        if attempt:
            context += '上次超出显示区域，请进一步缩短，避免长英文单词跨行。'
        for raw, text in zip(pending, translate(context, pending), strict=True):
            if not text or text != text.strip() or not text.isprintable():
                raise ValueError(f'Invalid text for {task}')
            if (require_change and raw == text) or (rows > 1 and text.isascii()):
                raise ValueError(f'Untranslated {task}')
            if fits(text):
                accepted[raw] = text
        pending = [raw for raw in pending if raw not in accepted]
    if pending:
        raise ValueError(f'{task} still overflows {width} columns x {rows} rows')
    return accepted


def _quote(text):
    return json.dumps(text, ensure_ascii=False)


def _update(source, name, entries, previous, limits, translate):
    """Edit only literal RHS values in one named match. Preserve custom translations and aliases."""
    start = source.index('fn ' + name + '(')
    marker = r'^    \}\)' if name == 'control' else r'^ +_ =>'
    fallback = re.search(marker, source[start:source.index('\n}', start)], re.M)
    if not fallback:
        raise ValueError(f'Unsupported {name} dictionary')
    end = start + fallback.start() - 1
    section = source[start:end]
    pattern = rf'(?m)^ +(ControlRow::\w+|{STRING}(?:\s*\|\s*{STRING})*)\s*=>\s*'
    pattern += rf'\(\s*({STRING}),\s*({STRING})\s*,?\s*\)' if len(limits) == 2 else rf'({STRING})'
    matches = {}
    for match in re.finditer(pattern, section):
        keys = [match[1].split('::')[1]] if name == 'control' else map(json.loads, re.findall(STRING, match[1]))
        for key in keys:
            if key in matches:
                raise ValueError(f'Duplicate {name} translation')
            matches[key] = match

    values = {}
    for i, limit in enumerate(limits):
        def fits(text):
            # Account for the surrounding text from menu.rs::effect_text.
            return _fits(f'下次启动生效（{text}）。' if name == 'reason' else text, *limit[1:])

        needed = {}
        for key, english in entries.items():
            match = matches.get(key)
            current = json.loads(match[2 + i]) if match else ''
            changed = key in previous and previous[key][i] != english[i]
            missing = current.isascii() if i == 1 else len(limits) == 1 and current == key
            if not current or changed or missing or not fits(current):
                needed[key] = english[i]
        translated = _translate(translate, limit, needed.values(), fits, len(limits) == 1)
        for key, raw in needed.items():
            values[key, i] = _quote(translated[raw])

    edits = {}
    additions = []
    for (key, i), value in values.items():
        if key in matches:
            edits[matches[key].span(2 + i)] = value
        elif i == 0:
            lhs = 'ControlRow::' + key if name == 'control' else _quote(key)
            rhs = f'({value}, {values[key, 1]})' if len(limits) == 2 else value
            indent = ' ' * (12 if name == 'chinese_label' else 8)
            additions.append(f'\n{indent}{lhs} => {rhs},')
    for (a, b), replacement in sorted(edits.items(), reverse=True):
        section = section[:a] + replacement + section[b:]
    return source[:start] + section + ''.join(additions) + source[end:]


def _literals(source, prefix):
    return {json.loads(raw): (json.loads(raw),) for raw in re.findall(prefix + rf'\s*({STRING})', source)}


def adapt(root: Path, kerosene: Path, translate) -> list[str]:
    root = root.resolve()

    def read(path):
        if (root / path).resolve() != root / path:
            raise ValueError(f'Unexpected symlink for {path}')
        return (root / path).read_text(encoding='utf-8')

    pinned = json.loads(read('integration/upstreams.json'))['vodka']['commit']
    if not re.fullmatch('[a-f0-9]{40}', pinned):
        raise ValueError('Invalid VODKA pin')

    def previous(path):
        return _clean(subprocess.check_output(['git', '-C', root, 'show', f'{pinned}:{path}']).decode())

    menu, settings = _clean(read(MENU)), _clean(read(SETTINGS))
    width = _constant(menu, 'COLUMNS') - 2
    value = _constant(menu, 'VALUE_AT')
    limits = [('F10 设置名称', value - _constant(menu, 'LABEL_AT') - 1, 1),
              ('F10 设置说明', width, _constant(menu, 'ABOUT_ROWS'))]
    zh, perf = read(ZH), read(PERF)
    for name, path, source in [('setting', SETTINGS, settings), ('binding', BINDINGS, _clean(read(BINDINGS))),
                               ('control', MENU, menu)]:
        zh = _update(zh, name, _pairs(source, name), _pairs(previous(path), name), limits, translate)

    settings = settings.split('#[cfg(test)]', 1)[0]
    options = _literals(settings, r'\bc\s*\(')
    options = {key: v for key, v in options.items() if not re.fullmatch(r'-?\d+(?:[./]\d+|%|x\d*)?', key)}
    zh = _update(zh, 'choice', options, {}, [('F10 设置选项', _constant(menu, 'WHEN_AT') - value - 1, 1)], translate)
    reasons = _literals(settings, r'When::Start\(')
    zh = _update(zh, 'reason', reasons, {}, [('F10 下次启动生效原因', width, _constant(menu, 'EFFECT_ROWS'))], translate)

    panel = _clean(perf).split('mod sampler {', 1)[1].split('#[cfg(test)]', 1)[0]
    metrics = _literals(panel, r'\b(?:line\(|(?:parts|out)\.push\(\()')
    metrics.pop('CPU', None)
    metrics.pop('GPU', None)
    # Reserve one separator and at least the full rate_and_time() column on F9.
    perf = _update(perf, 'chinese_label', metrics, {},
                   [('F9 性能指标', _constant(panel, 'COLUMNS') - 1 - len('120 fps    8.3 ms'), 1)], translate)

    changed = []
    for path, result in [(ZH, zh), (PERF, perf)]:
        if result != read(path):
            (root / path).write_text(result, encoding='utf-8')
            changed.append(path)
    return changed
