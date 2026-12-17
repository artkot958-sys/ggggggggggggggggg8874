#!/usr/bin/env python3
"""Генерация icon.png (Android) и app.ico (установщик Windows)."""
import os
from PIL import Image, ImageDraw

S = 256
im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(im)
d.rounded_rectangle((15, 15, 240, 240), radius=44, fill=(29, 81, 107, 255),
                    outline=(76, 194, 255, 255), width=8)
d.line([(68, 188), (128, 62), (188, 188)], fill=(240, 248, 255, 255), width=18)
d.line([(92, 150), (164, 150)], fill=(255, 190, 90, 255), width=16)

os.makedirs("mobile", exist_ok=True)
im.save("mobile/icon.png")
print("mobile/icon.png written")

im.save("app.ico", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("app.ico written")
