#!/usr/bin/env python3
"""Generate Groceryslim app icons (PNG sizes + matching SVG) for the .deb package.

Outputs (relative to this script's directory):
  png/<size>x<size>/groceryslim-inventory.png
  png/<size>x<size>/groceryslim-spoilage.png
  svg/groceryslim-inventory.svg
  svg/groceryslim-spoilage.svg

Requires Pillow (python3-pil). Run: python3 packaging/icons/gen_icons.py
"""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

HERE = Path(__file__).resolve().parent
SIZES = [256, 128, 64, 48, 32, 16]
CANVAS = 1024
RADIUS = 228
GREEN = (52, 199, 89, 255)
WHITE = (255, 255, 255, 255)


def _gradient(size: int, top: tuple[int, int, int], bottom: tuple[int, int, int]) -> Image.Image:
    """Vertical linear gradient, rendered small and upscaled smoothly."""
    steps = 128
    small = Image.new("RGB", (8, steps))
    px = small.load()
    for y in range(steps):
        t = y / (steps - 1)
        r = round(top[0] + (bottom[0] - top[0]) * t)
        g = round(top[1] + (bottom[1] - top[1]) * t)
        b = round(top[2] + (bottom[2] - top[2]) * t)
        for x in range(8):
            px[x, y] = (r, g, b)
    return small.resize((size, size), Image.BICUBIC).convert("RGBA")


def _tile(top, bottom) -> Image.Image:
    """Rounded-square app tile with a subtle inner sheen."""
    bg = _gradient(CANVAS, top, bottom)
    mask = Image.new("L", (CANVAS, CANVAS), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, CANVAS - 1, CANVAS - 1], radius=RADIUS, fill=255)
    tile = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    tile.paste(bg, (0, 0), mask)
    sheen = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    ImageDraw.Draw(sheen).rounded_rectangle(
        [54, 54, CANVAS - 55, CANVAS - 55], radius=RADIUS - 54,
        outline=(255, 255, 255, 34), width=10)
    tile = Image.alpha_composite(tile, sheen)
    tile.putalpha(mask)
    return tile


BARS = [(40, 18), (18, 18), (62, 18), (18, 18), (28, 18), (46, 18), (18, 18),
        (62, 18), (28, 18), (18, 18), (46, 18), (28, 18), (18, 18), (40, 0)]
BAR_HEIGHT = 440


def _bar_layout():
    total = sum(w + g for w, g in BARS) - BARS[-1][1]
    x = (CANVAS - total) // 2
    y0 = (CANVAS - BAR_HEIGHT) // 2 - 6
    spans = []
    for w, g in BARS:
        spans.append((x, w))
        x += w + g
    return spans, y0


def _scan_line_y(y0: int) -> int:
    return y0 + int(BAR_HEIGHT * 0.74)


def make_inventory() -> Image.Image:
    """Blue tile with a white barcode crossed by a green scan beam."""
    tile = _tile((58, 164, 255), (0, 94, 214))
    draw = ImageDraw.Draw(tile)
    spans, y0 = _bar_layout()
    for x, w in spans:
        draw.rounded_rectangle([x, y0, x + w, y0 + BAR_HEIGHT], radius=6, fill=WHITE)
    # Green scanner beam across the barcode.
    sy = _scan_line_y(y0)
    draw.rounded_rectangle([168, sy, CANVAS - 168, sy + 30], radius=15, fill=GREEN)
    return tile


def _leaf_polygon(cx: float, cy: float, length: float, width: float, angle_deg: float):
    """Classic leaf silhouette: two cubic Beziers meeting at pointed tips, rotated."""
    half = length / 2
    w = width * 0.62
    a = math.radians(angle_deg)

    def rot(x, y):
        return (cx + x * math.cos(a) - y * math.sin(a),
                cy + x * math.sin(a) + y * math.cos(a))

    def cubic(p0, p1, p2, p3, steps=18):
        pts = []
        for i in range(steps + 1):
            t = i / steps
            mt = 1 - t
            x = mt ** 3 * p0[0] + 3 * mt * mt * t * p1[0] + 3 * mt * t * t * p2[0] + t ** 3 * p3[0]
            y = mt ** 3 * p0[1] + 3 * mt * mt * t * p1[1] + 3 * mt * t * t * p2[1] + t ** 3 * p3[1]
            pts.append((x, y))
        return pts

    right = cubic((0, half), (w, half * 0.55), (w, -half * 0.55), (0, -half))
    left = cubic((0, -half), (-w, -half * 0.55), (-w, half * 0.55), (0, half))
    local = right + left[1:-1]
    return [rot(x, y) for x, y in local]


def _leaf_vein(cx: float, cy: float, length: float, angle_deg: float, frac: float = 0.6):
    """Short vein along the leaf's long axis (local y), rotated + translated."""
    half = length / 2 * frac
    a = math.radians(angle_deg)
    # local (0, y) -> (cx - y*sin(a), cy + y*cos(a))
    p0 = (cx + half * math.sin(a), cy - half * math.cos(a))
    p1 = (cx - half * math.sin(a), cy + half * math.cos(a))
    return p0, p1


def make_spoilage() -> Image.Image:
    """Amber tile with a white clock and a fresh-leaf badge."""
    tile = _tile((255, 184, 76), (232, 122, 0))
    draw = ImageDraw.Draw(tile)
    cx, cy, r = 500, 492, 248
    ring = 52
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=WHITE, width=ring)
    # Clock hands (10:10-ish) with a clean round hub.
    draw.line([cx, cy, cx, cy - 150], fill=WHITE, width=44)
    draw.line([cx, cy, cx + 118, cy + 76], fill=WHITE, width=48)
    draw.ellipse([cx - 42, cy - 42, cx + 42, cy + 42], fill=WHITE)
    # Fresh-leaf badge, overlapping the ring's lower-right.
    bx, by, br = 744, 752, 104
    draw.ellipse([bx - br, by - br, bx + br, by + br], fill=WHITE)
    leaf = _leaf_polygon(bx, by - 4, 132, 80, 32)
    draw.polygon(leaf, fill=GREEN)
    # Short white vein through the leaf.
    vp0, vp1 = _leaf_vein(bx, by - 4, 132, 32)
    draw.line([vp0[0], vp0[1], vp1[0], vp1[1]], fill=WHITE, width=6)
    return tile


def svg_inventory() -> str:
    spans, y0 = _bar_layout()
    rects = [f'<rect x="{x}" y="{y0}" width="{w}" height="{BAR_HEIGHT}" rx="6" fill="#ffffff"/>'
             for x, w in spans]
    sy = _scan_line_y(y0)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#3aa4ff"/>
      <stop offset="1" stop-color="#005ed6"/>
    </linearGradient>
  </defs>
  <rect width="1024" height="1024" rx="{RADIUS}" fill="url(#bg)"/>
  <rect x="54" y="54" width="916" height="916" rx="{RADIUS - 54}" fill="none" stroke="#ffffff" stroke-opacity="0.13" stroke-width="10"/>
  {''.join(rects)}
  <rect x="168" y="{sy}" width="688" height="30" rx="15" fill="#34c759"/>
</svg>
'''


def svg_spoilage() -> str:
    cx, cy, r = 500, 492, 248
    bx, by, br = 744, 752, 104
    pts = _leaf_polygon(bx, by - 4, 132, 80, 32)
    poly = " ".join(f"{round(x)}, {round(y)}" for x, y in pts)
    vp0, vp1 = _leaf_vein(bx, by - 4, 132, 32)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#ffb84c"/>
      <stop offset="1" stop-color="#e87a00"/>
    </linearGradient>
  </defs>
  <rect width="1024" height="1024" rx="{RADIUS}" fill="url(#bg)"/>
  <rect x="54" y="54" width="916" height="916" rx="{RADIUS - 54}" fill="none" stroke="#ffffff" stroke-opacity="0.13" stroke-width="10"/>
  <circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#ffffff" stroke-width="52"/>
  <line x1="{cx}" y1="{cy}" x2="{cx}" y2="{cy - 150}" stroke="#ffffff" stroke-width="44" stroke-linecap="round"/>
  <line x1="{cx}" y1="{cy}" x2="{cx + 118}" y2="{cy + 76}" stroke="#ffffff" stroke-width="48" stroke-linecap="round"/>
  <circle cx="{cx}" cy="{cy}" r="42" fill="#ffffff"/>
  <circle cx="{bx}" cy="{by}" r="{br}" fill="#ffffff"/>
  <polygon points="{poly}" fill="#34c759"/>
  <line x1="{round(vp0[0])}" y1="{round(vp0[1])}" x2="{round(vp1[0])}" y2="{round(vp1[1])}" stroke="#ffffff" stroke-width="6"/>
</svg>
'''


def make_groceryslim() -> Image.Image:
    """Suite icon: overlapping blue barcode tile and amber clock tile."""
    tile = _tile((60, 64, 74), (28, 30, 36))
    # Back tile (Barcode Inventory, blue)
    back = _tile((58, 164, 255), (0, 94, 214))
    back = back.resize((470, 470), Image.LANCZOS)
    bmask = Image.new("L", (470, 470), 0)
    ImageDraw.Draw(bmask).rounded_rectangle([0, 0, 469, 469], radius=120, fill=255)
    tile.alpha_composite(Image.composite(back, Image.new("RGBA", (470, 470), (0, 0, 0, 0)), bmask), (156, 186))
    # Barcode bars on the back tile
    draw = ImageDraw.Draw(tile)
    for i, w in enumerate([16, 8, 26, 8, 12, 20, 8, 26]):
        x = 238 + sum([16, 8, 26, 8, 12, 20, 8, 26][:i]) + i * 9
        draw.rounded_rectangle([x, 332, x + w, 520], radius=3, fill=WHITE)
    # Front tile (Spoilage Tracker, amber) with a soft shadow
    shadow = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle([396, 388, 862, 854], radius=118, fill=(0, 0, 0, 110))
    tile = Image.alpha_composite(tile, shadow.filter(ImageFilter.GaussianBlur(18)))
    front = _tile((255, 184, 76), (232, 122, 0)).resize((470, 470), Image.LANCZOS)
    fmask = Image.new("L", (470, 470), 0)
    ImageDraw.Draw(fmask).rounded_rectangle([0, 0, 469, 469], radius=120, fill=255)
    tile.alpha_composite(Image.composite(front, Image.new("RGBA", (470, 470), (0, 0, 0, 0)), fmask), (400, 392))
    draw = ImageDraw.Draw(tile)
    cx, cy, r = 635, 627, 112
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], outline=WHITE, width=26)
    draw.line([cx, cy, cx, cy - 68], fill=WHITE, width=22)
    draw.line([cx, cy, cx + 54, cy + 34], fill=WHITE, width=24)
    draw.ellipse([cx - 22, cy - 22, cx + 22, cy + 22], fill=WHITE)
    # Re-apply the outer tile mask so the mini tiles stay inside the rounded square
    mask = Image.new("L", (CANVAS, CANVAS), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, CANVAS - 1, CANVAS - 1], radius=RADIUS, fill=255)
    tile.putalpha(mask)
    return tile


def svg_groceryslim() -> str:
    bars = [16, 8, 26, 8, 12, 20, 8, 26]
    rects = []
    x = 238
    for i, w in enumerate(bars):
        rects.append(f'<rect x="{x}" y="332" width="{w}" height="188" rx="3" fill="#ffffff"/>')
        x += w + 9
    cx, cy, r = 635, 627, 112
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024">
  <defs>
    <linearGradient id="backbg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#3aa4ff"/><stop offset="1" stop-color="#005ed6"/>
    </linearGradient>
    <linearGradient id="frontbg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#ffb84c"/><stop offset="1" stop-color="#e87a00"/>
    </linearGradient>
  </defs>
  <rect x="0" y="0" width="1024" height="1024" rx="{RADIUS}" fill="#2c2e34"/>
  <rect x="156" y="186" width="470" height="470" rx="120" fill="url(#backbg)"/>
  {''.join(rects)}
  <rect x="396" y="388" width="466" height="466" rx="118" fill="#000000" fill-opacity="0.35"/>
  <rect x="400" y="392" width="470" height="470" rx="120" fill="url(#frontbg)"/>
  <circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#ffffff" stroke-width="26"/>
  <line x1="{cx}" y1="{cy}" x2="{cx}" y2="{cy - 68}" stroke="#ffffff" stroke-width="22" stroke-linecap="round"/>
  <line x1="{cx}" y1="{cy}" x2="{cx + 54}" y2="{cy + 34}" stroke="#ffffff" stroke-width="24" stroke-linecap="round"/>
  <circle cx="{cx}" cy="{cy}" r="22" fill="#ffffff"/>
</svg>
'''


def main() -> None:
    icons = {
        "groceryslim-inventory": (make_inventory(), svg_inventory()),
        "groceryslim-spoilage": (make_spoilage(), svg_spoilage()),
        "groceryslim": (make_groceryslim(), svg_groceryslim()),
    }
    (HERE / "svg").mkdir(parents=True, exist_ok=True)
    for name, (img, svg) in icons.items():
        for size in SIZES:
            d = HERE / "png" / f"{size}x{size}"
            d.mkdir(parents=True, exist_ok=True)
            out = img.resize((size, size), Image.LANCZOS)
            out.save(d / f"{name}.png", optimize=True)
        (HERE / "svg" / f"{name}.svg").write_text(svg, encoding="utf-8")
        img.save(HERE / f"{name}-1024.png", optimize=True)
    print("generated icons:", ", ".join(icons))


if __name__ == "__main__":
    main()
