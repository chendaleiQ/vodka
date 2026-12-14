"""Bake the offline CJK fallback, or check coverage without any build tools.

Use Pillow, fonttools and NotoSansSC[wght].ttf from
https://github.com/google/fonts/tree/a85815a42757630ce188fdad368c2dfc444d4773/ofl/notosanssc
The SIL Open Font License is included in NotoSansSC-OFL.txt.
"""
import argparse
from hashlib import sha256
from pathlib import Path
import re
from struct import pack, unpack_from

HERE = Path(__file__).resolve().parent
OUT = HERE / 'chinese.bin'
SHA = 'a3041811a78c361b1de50f953c805e0244951c21c5bd412f7232ef0d899af0da'


def required():
    menu = HERE.parents[2] / 'larp-hle/src/settings/menu'
    paths = [HERE.parent / 'overlay.rs', *HERE.glob('*.rs'), HERE.parent / 'pipeline/make.rs',
             menu.with_suffix('.rs'), *menu.rglob('*.rs')]
    chars = set()
    for path in paths:
        for line in path.read_text(encoding='utf-8').splitlines():
            if line.lstrip().startswith('//'):
                continue
            for text in re.findall(r'"((?:[^"\\]|\\.)*)"', line):
                chars.update(c for c in text if ord(c) > 127)
    return sorted(chars)


def bake(path, chars):
    from fontTools.ttLib import TTFont
    from PIL import Image, ImageDraw, ImageFont
    if sha256(path.read_bytes()).hexdigest() != SHA:
        raise ValueError('Expected the pinned Noto Sans SC variable font')
    cmap = TTFont(path).getBestCmap()
    font = ImageFont.truetype(str(path), 32)
    font.set_variation_by_axes([550])
    table = bytearray()
    masks = bytearray()
    for char in chars:
        if ord(char) not in cmap:
            raise ValueError(f'Missing glyph U+{ord(char):04X}')
        image = Image.new('L', (36, 36))
        ImageDraw.Draw(image).text((2, 30), char, fill=255, font=font, anchor='ls')
        table += pack('<I', ord(char))
        masks += image.tobytes()
    OUT.write_bytes(table + masks)


def check(chars):
    data = OUT.read_bytes()
    count, remainder = divmod(len(data), 4 + 36 * 36)
    codes = unpack_from(f'<{count}I', data)
    if not count or remainder or list(codes) != sorted(set(codes)):
        raise ValueError('Invalid fallback atlas')
    missing = set(map(ord, chars)) - set(codes)
    if missing:
        raise ValueError('Rebake missing glyphs: ' + ', '.join(f'U+{c:04X}' for c in sorted(missing)))
    print(f'Checked {len(chars)} overlay characters against {count} bundled glyphs')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check', action='store_true')
    mode.add_argument('--font', type=Path)
    args = parser.parse_args()
    needed = required()
    if args.font:
        bake(args.font, needed)
    check(needed)
