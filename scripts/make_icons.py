#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 PWA 图标（需要 Pillow）：python scripts/make_icons.py

输出到 web/icons/：
  icon-192.png / icon-512.png        圆角图标（purpose: any）
  icon-maskable-512.png              全出血图标，图形缩到安全区内（purpose: maskable）
  apple-touch-icon.png               180x180 全出血
  favicon-32.png
"""
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "web" / "icons"
BLUE = (37, 99, 235)
PURPLE = (124, 58, 237)
INK = (15, 23, 42)
IRIS = (30, 58, 138)


def gradient(size):
    """左上蓝 → 右下紫的平滑渐变。"""
    small = Image.new("RGB", (2, 2))
    small.putpixel((0, 0), BLUE)
    small.putpixel((1, 0), tuple((a + b) // 2 for a, b in zip(BLUE, PURPLE)))
    small.putpixel((0, 1), tuple((a + b) // 2 for a, b in zip(BLUE, PURPLE)))
    small.putpixel((1, 1), PURPLE)
    return small.resize((size, size), Image.BICUBIC)


def rounded_mask(size, radius):
    m = Image.new("L", (size, size), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, size - 1, size - 1], radius=radius, fill=255)
    return m


def lens_mask(size, w, h, cx, cy):
    """两个圆的交集 = 杏仁形的眼睛轮廓。"""
    d = (w * w / 4 - h * h / 4) / h
    r = d + h / 2
    top = Image.new("L", (size, size), 0)
    ImageDraw.Draw(top).ellipse([cx - r, cy - d - r, cx + r, cy - d + r], fill=255)
    bottom = Image.new("L", (size, size), 0)
    ImageDraw.Draw(bottom).ellipse([cx - r, cy + d - r, cx + r, cy + d + r], fill=255)
    return ImageChops.multiply(top, bottom)


def draw_icon(size, glyph_scale=1.0, rounded=True):
    img = gradient(size).convert("RGBA")
    cx = cy = size / 2
    w = size * 0.62 * glyph_scale
    h = size * 0.38 * glyph_scale

    eye = lens_mask(size, w, h, cx, cy)
    white = Image.new("RGBA", (size, size), (255, 255, 255, 255))
    img.paste(white, (0, 0), eye)

    draw = ImageDraw.Draw(img)
    ir = h * 0.36
    draw.ellipse([cx - ir, cy - ir, cx + ir, cy + ir], fill=IRIS)
    pr = ir * 0.52
    draw.ellipse([cx - pr, cy - pr, cx + pr, cy + pr], fill=INK)
    hr = ir * 0.22
    draw.ellipse([cx - ir * 0.42 - hr, cy - ir * 0.42 - hr,
                  cx - ir * 0.42 + hr, cy - ir * 0.42 + hr], fill=(255, 255, 255, 255))

    if rounded:
        img.putalpha(rounded_mask(size, int(size * 0.22)))
    return img


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    draw_icon(512).save(OUT / "icon-512.png")
    draw_icon(192).save(OUT / "icon-192.png")
    # maskable：全出血 + 图形缩到 80% 安全区内
    draw_icon(512, glyph_scale=0.78, rounded=False).save(OUT / "icon-maskable-512.png")
    draw_icon(180, rounded=False).save(OUT / "apple-touch-icon.png")
    draw_icon(64).resize((32, 32), Image.LANCZOS).save(OUT / "favicon-32.png")
    for p in sorted(OUT.glob("*.png")):
        with Image.open(p) as im:
            print(f"{p.name:28} {im.size[0]}x{im.size[1]} {im.mode}")


if __name__ == "__main__":
    main()
