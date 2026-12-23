# SPDX-License-Identifier: GPL-2.0-or-later
"""Bake the bundled OFL Barlow Bold uppercase scoreboard glyphs using Pillow."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

assets = Path(__file__).resolve().parents[1] / 'content/pak01'
font = ImageFont.truetype(str(assets/'fonts/Barlow-Bold.ttf'), 56)
atlas = Image.new('RGBA', (1024,512), (255,255,255,0))
draw = ImageDraw.Draw(atlas)
for code in range(33,127):
    x = (code % 16) * 64 + 32
    y = (code // 16) * 64 + 51
    draw.text((x,y), chr(code), font=font, anchor='ms', fill='white')
atlas.save(assets/'gfx/oq/board.png', optimize=True)
