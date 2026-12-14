"""Bake the launcher's Archivo (SIL OFL, see launcher/src/fonts/OFL.txt).

Run with Python, fonttools[woff] and Pillow. No font library or installed
system font is needed when building or running VODKA.
"""
from io import BytesIO
from math import ceil
from pathlib import Path
from struct import pack

from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont
from PIL import Image, ImageDraw, ImageFont

here = Path(__file__).resolve().parent
fonts = here.parents[3] / "launcher/src/fonts"
masks = bytearray()
offsets = bytearray()

for weight, width, name in [(600, 100, "archivo"), (800, 100, "archivo"), (900, 118, "archivo-italic")]:
    face = TTFont(fonts / f"{name}-latin.woff2")
    face.flavor = None
    instantiateVariableFont(face, {"wght": weight, "wdth": width}, inplace=True)
    data = BytesIO()
    face.save(data)
    font = ImageFont.truetype(BytesIO(data.getvalue()), 32)
    chars = ["VODKA"] if weight == 900 else map(chr, range(32, 127))
    for char in chars:
        advance = round(font.getlength(char) * 16)
        # Two pixels of overscan on each side allow for italic overhangs.
        image = Image.new("L", (ceil(advance / 16) + 4, 36))
        ImageDraw.Draw(image).text((2, 29), char, fill=255, font=font, anchor="ls")
        offsets += pack("<IH", len(masks), advance)
        masks += image.tobytes()

(here / "archivo.bin").write_bytes(offsets + masks)
