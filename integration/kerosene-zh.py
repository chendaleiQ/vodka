"""Merge VODKA's Simplified Chinese additions into Kerosene's staged locales."""
import argparse
from pathlib import Path
import re

DICTIONARY = Path(__file__).with_suffix('.ini')
# Same supported printf conversions as Kerosene's runtime and validate_locales.py.
FORMAT = re.compile(r'%(?:%|[-+#0]*\d*(?:\.\d+)?(?:ll|l|z)?[diuoxXfFeEgGcs])')


def text_key(source):
    """Match i18n.cpp's FNV-1a over the original UTF-8 bytes, including spaces."""
    value = 14695981039346656037
    for byte in source.encode('utf-8'):
        value = ((value ^ byte) * 1099511628211) & 0xffffffffffffffff
    return f'text.{value:016X}'


def entries(data):
    pairs = {}
    for line in data.decode('utf-8-sig').splitlines():
        if not line.strip() or line.lstrip()[0] in '#;[' or '=' not in line:
            continue
        key, value = line.split('=', 1)
        key = key.strip()
        if key in pairs:
            raise ValueError(f'Duplicate locale key {key}')
        pairs[key] = value
    return pairs


def merge(en_bytes, zh_bytes):
    english, chinese = entries(en_bytes), entries(zh_bytes)
    additions, replacements, seen = [], {}, set()
    section = ''
    for line in DICTIONARY.read_text(encoding='utf-8').splitlines():
        if not line or line.startswith('#'):
            continue
        if line in ('[missing]', '[replace]', '[source]', '[category]'):
            section = line
            continue
        key, value = line.split('=', 1)
        if section == '[source]':
            key = text_key(key)
        elif section == '[category]':
            key = 'name.category.' + key
        elif not section or key not in english:
            raise ValueError(f'Review stale translation {key}')
        if key in seen or not value.strip():
            raise ValueError(f'Duplicate or empty translation {key}')
        seen.add(key)
        # Do not introduce conversions for a string missing from en-US.ini.
        source = english.get(key, '')
        if FORMAT.findall(source) != FORMAT.findall(value) or value.count('%') != source.count('%'):
            raise ValueError(f'Unsafe translation {key}')
        if section == '[replace]':
            if key not in chinese:
                raise ValueError(f'Review missing override target {key}')
            replacements[key] = value
        elif key not in chinese:
            additions.append(key + '=' + value)
    newline = '\r\n' if b'\r\n' in zh_bytes else '\n'
    lines = zh_bytes.decode('utf-8').splitlines()
    for index, line in enumerate(lines):
        key = line.partition('=')[0].strip()
        if key in replacements:
            lines[index] = key + '=' + replacements[key]
    if additions:
        lines += ['', '# VODKA Simplified Chinese additions', *additions]
    return (newline.join(lines) + newline).encode('utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('locales', type=Path, help='staged Kerosene data/locales directory')
    folder = parser.parse_args().locales
    output = folder / 'zh-CN.ini'
    output.write_bytes(merge((folder / 'en-US.ini').read_bytes(), output.read_bytes()))
