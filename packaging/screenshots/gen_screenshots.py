#!/usr/bin/env python3
"""Generate AppStream screenshot mockups for the Groceryslim listings.

Draws two 1280x800 illustrative UI mockups (not real screenshots of a store's
data — generic sample rows) into packaging/screenshots/:
  inventory.png   Barcode Inventory window
  spoilage.png    Spoilage Tracker window

Requires Pillow and the DejaVu Sans fonts. Run:
  python3 packaging/screenshots/gen_screenshots.py
"""
from __future__ import annotations

import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
W, H = 1280, 800

FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    path = FONT_BOLD if bold else FONT_REG
    return ImageFont.truetype(path, size)


BG_TOP = (245, 245, 247)
BG_BOT = (232, 233, 238)
CARD = (255, 255, 255)
TEXT = (29, 29, 31)
SECONDARY = (110, 110, 115)
BORDER = (210, 210, 215)
ROW_ALT = (249, 249, 251)
ACCENT = (0, 122, 255)
GREEN = (52, 199, 89)
AMBER = (255, 159, 10)
RED = (255, 59, 48)
GREY = (142, 142, 147)


def make_canvas() -> Image.Image:
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    px = img.load()
    for y in range(H):
        t = y / (H - 1)
        c = tuple(round(BG_TOP[i] + (BG_BOT[i] - BG_TOP[i]) * t) for i in range(3))
        for x in range(W):
            px[x, y] = c + (255,)
    return img


def draw_window(img: Image.Image, title: str) -> tuple[ImageDraw.ImageDraw, int, int, int, int]:
    draw = ImageDraw.Draw(img)
    x0, y0, x1, y1 = 56, 40, W - 56, H - 40
    # drop shadow
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x0, y0 + 10, x1, y1 + 14], radius=18, fill=(0, 0, 0, 70))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(18)))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([x0, y0, x1, y1], radius=18, fill=CARD)
    # title bar
    d.rounded_rectangle([x0, y0, x1, y0 + 46], radius=18, fill=(246, 246, 248))
    d.rectangle([x0, y0 + 28, x1, y0 + 46], fill=(246, 246, 248))
    d.line([x0, y0 + 46, x1, y0 + 46], fill=BORDER, width=1)
    for i, col in enumerate([(255, 95, 87), (255, 189, 46), (40, 200, 64)]):
        d.ellipse([x0 + 18 + i * 24, y0 + 14, x0 + 36 + i * 24, y0 + 32], fill=col)
    tw = d.textlength(title, font=font(14, True))
    d.text(((x0 + x1) / 2 - tw / 2, y0 + 12), title, fill=TEXT, font=font(14, True))
    return d, x0, y0, x1, y1


def pill(d: ImageDraw.ImageDraw, x: int, y: int, text: str, fg, bg, f=None):
    f = f or font(12, True)
    tw = d.textlength(text, font=f)
    w = int(tw + 18)
    d.rounded_rectangle([x, y, x + w, y + 24], radius=12, fill=bg)
    d.text((x + 9, y + 4), text, fill=fg, font=f)
    return w


def button(d: ImageDraw.ImageDraw, x: int, y: int, text: str, primary=True, w: int | None = None):
    f = font(13, True)
    tw = d.textlength(text, font=f)
    w = int(w if w is not None else tw + 28)
    if primary:
        d.rounded_rectangle([x, y, x + w, y + 32], radius=9, fill=ACCENT)
        d.text((x + 14, y + 8), text, fill=(255, 255, 255), font=f)
    else:
        d.rounded_rectangle([x, y, x + w, y + 32], radius=9, fill=(242, 242, 247), outline=BORDER)
        d.text((x + 14, y + 8), text, fill=TEXT, font=f)
    return w


def buttons_right(d: ImageDraw.ImageDraw, x_right: int, y: int, specs: list[tuple[str, bool]]):
    """Draw a row of buttons right-aligned so nothing clips at the window edge."""
    widths = [int(d.textlength(text, font=font(13, True)) + 28) for text, _ in specs]
    total = sum(widths) + 10 * (len(widths) - 1)
    x = x_right - total
    for (text, primary), w in zip(specs, widths):
        button(d, x, y, text, primary, w)
        x += w + 10


def table(d: ImageDraw.ImageDraw, x0: int, y0: int, x1: int, cols: list[tuple[str, int]],
          rows: list[list], row_h: int = 40, status_col: int | None = None):
    # header
    d.rectangle([x0, y0, x1, y0 + 32], fill=(242, 242, 247))
    cx = x0 + 14
    for name, width in cols:
        d.text((cx, y0 + 8), name, fill=SECONDARY, font=font(11, True))
        cx += width
    y = y0 + 32
    for idx, row in enumerate(rows):
        if idx % 2:
            d.rectangle([x0, y, x1, y + row_h], fill=ROW_ALT)
        cx = x0 + 14
        for ci, ((name, width), val) in enumerate(zip(cols, row)):
            if ci == status_col:
                colors = {
                    "Found": (GREEN, (232, 248, 238)),
                    "Manual": (GREY, (240, 240, 243)),
                    "Expired": (RED, (255, 233, 231)),
                    "Today": (AMBER, (255, 243, 224)),
                    "Tomorrow": ((200, 150, 0), (255, 248, 220)),
                    "In 2 days": ((40, 150, 70), (232, 248, 238)),
                    "In 4 days": (GREY, (240, 240, 243)),
                }[val]
                pill(d, cx, y + 8, val, colors[0], colors[1], font(11, True))
            else:
                d.text((cx, y + 12), str(val), fill=TEXT, font=font(12))
            cx += width
        d.line([x0, y + row_h, x1, y + row_h], fill=(232, 232, 236), width=1)
        y += row_h
    return y


def make_inventory() -> Image.Image:
    img = make_canvas()
    d, x0, y0, x1, y1 = draw_window(img, "Barcode Inventory — Groceryslim")
    px = x0 + 28
    py = y0 + 68
    d.text((px, py), "Barcode Inventory", fill=TEXT, font=font(28, True))
    d.text((px, py + 38), "Produce  ·  142 products  ·  store-owned SQLite catalogue",
           fill=SECONDARY, font=font(14))
    buttons_right(d, x1 - 28, py + 4, [("+ New scan", True), ("Export", False), ("Sync", False)])

    # sidebar
    sx0, sy0, sx1, sy1 = x0 + 24, y0 + 136, x0 + 292, y1 - 24
    d.rounded_rectangle([sx0, sy0, sx1, sy1], radius=12, fill=(247, 247, 250), outline=(230, 230, 235))
    d.text((sx0 + 16, sy0 + 14), "DATABASES", fill=SECONDARY, font=font(11, True))
    dbs = [("Produce", 142, ACCENT), ("Chips & Crisps", 96, GREEN), ("Dairy", 118, AMBER),
           ("Bakery", 54, (175, 82, 222)), ("Frozen", 77, (0, 160, 190)), ("All databases", 487, GREY)]
    yy = sy0 + 44
    for i, (name, count, dot) in enumerate(dbs):
        if i == 0:
            d.rounded_rectangle([sx0 + 10, yy - 4, sx1 - 10, yy + 34], radius=8, fill=(232, 242, 255))
        d.ellipse([sx0 + 20, yy + 8, sx0 + 32, yy + 20], fill=dot)
        d.text((sx0 + 42, yy + 6), name, fill=TEXT, font=font(13, i == 0))
        tw = d.textlength(str(count), font=font(12))
        d.text((sx1 - 26 - tw, yy + 7), str(count), fill=SECONDARY, font=font(12))
        yy += 46
    d.text((sx0 + 16, sy1 - 44), "Local file: databases/produce.db",
           fill=SECONDARY, font=font(10))

    # table
    tx0, ty0, tx1 = x0 + 316, y0 + 136, x1 - 24
    cols = [("UPC", 122), ("Product", 206), ("Brand", 108), ("Size", 72),
            ("SRP", 64), ("Cost", 64), ("Qty", 44), ("Status", 84)]
    rows = [
        ["012000161001", "Sparkling Water 12 pk", "Northfield", "12 oz", "$6.99", "$4.35", "24", "Found"],
        ["400123456003", "Sea Salt Tortilla Chips", "Maple Row", "8 oz", "$5.29", "$3.54", "12", "Found"],
        ["070163994881", "Cheddar Shreds", "Green Hills", "8 oz", "$4.99", "$3.20", "7", "Manual"],
        ["072830001748", "Medium Cheddar Block", "Sunny Orchard", "8 oz", "$5.49", "$3.61", "18", "Found"],
        ["093966009545", "Organic String Cheese", "Valley Farm", "8 oz", "$6.49", "$4.25", "9", "Found"],
        ["810934031090", "Cream Cheese with Chives", "Dairy Lane", "8 oz", "$5.99", "$3.80", "5", "Manual"],
        ["049568180168", "Organic Vegenaise", "Riverbend", "16 oz", "$7.29", "$4.90", "11", "Found"],
        ["038261857620", "Prepared Horseradish", "Harbor Hill", "6 oz", "$4.49", "$2.70", "14", "Found"],
        ["859774007278", "Classic Sauerkraut", "Oakfield", "16 oz", "$4.29", "$2.55", "22", "Found"],
        ["869982000053", "Garlic Sauerkraut", "Oakfield", "16 oz", "$4.79", "$2.85", "16", "Found"],
    ]
    box_h = 12 + 32 + len(rows) * 36 + 12
    d.rounded_rectangle([tx0, ty0, tx1, ty0 + box_h], radius=12, outline=(230, 230, 235), fill=CARD)
    table(d, tx0 + 1, ty0 + 12, tx1 - 1, cols, rows, row_h=36, status_col=7)
    d.text((tx0 + 14, ty0 + box_h + 14),
           "Ready  ·  142 products in Produce  ·  scanner: HID keyboard-wedge  ·  offline-first",
           fill=SECONDARY, font=font(11))
    return img


def make_spoilage() -> Image.Image:
    img = make_canvas()
    d, x0, y0, x1, y1 = draw_window(img, "Spoilage Tracker — Groceryslim")
    px = x0 + 28
    py = y0 + 68
    d.text((px, py), "Spoilage Tracker", fill=TEXT, font=font(28, True))
    d.text((px, py + 38), "Expiration-date & incoming-stock log  ·  reference: Produce, Dairy, Grocery",
           fill=SECONDARY, font=font(14))
    buttons_right(d, x1 - 28, py + 4, [("Send email", True), ("Expiring report", False), ("Export", False)])

    # stat cards (counts match the sample table rows for the report window)
    cards = [("Expired", "1", RED, (255, 236, 234)), ("Today", "2", AMBER, (255, 244, 228)),
             ("Tomorrow", "2", (200, 150, 0), (255, 248, 222)), ("In 2 days", "2", (40, 150, 70), (232, 248, 238))]
    cw = ((x1 - x0 - 56) - 3 * 14) // 4
    cx = x0 + 28
    cy = y0 + 136
    for label, value, fg, bg in cards:
        d.rounded_rectangle([cx, cy, cx + cw, cy + 78], radius=12, fill=bg, outline=None)
        d.text((cx + 16, cy + 12), label, fill=fg, font=font(12, True))
        d.text((cx + 16, cy + 30), value, fill=TEXT, font=font(30, True))
        d.text((cx + 60, cy + 44), "lot" if value == "1" else "lots", fill=SECONDARY, font=font(11))
        cx += cw + 14

    # table
    tx0, ty0, tx1 = x0 + 28, cy + 98, x1 - 28
    cols = [("Status", 110), ("Expires", 120), ("UPC", 150), ("Product", 270),
            ("Brand", 150), ("Stock", 70), ("Source", 110)]
    rows = [
        ["Expired", "2026-12-19", "070163994881", "Cheddar Shreds", "Green Hills", "2", "Dairy"],
        ["Today", "2026-12-21", "093966009545", "Organic String Cheese", "Valley Farm", "4", "Dairy"],
        ["Today", "2026-12-21", "049568180168", "Organic Vegenaise", "Riverbend", "3", "Grocery"],
        ["Tomorrow", "2026-12-22", "400123456003", "Sea Salt Tortilla Chips", "Maple Row", "6", "Produce"],
        ["Tomorrow", "2026-12-22", "810934031090", "Cream Cheese with Chives", "Dairy Lane", "3", "Dairy"],
        ["In 2 days", "2026-12-23", "072830001748", "Medium Cheddar Block", "Sunny Orchard", "7", "Dairy"],
        ["In 2 days", "2026-12-23", "859774007278", "Classic Sauerkraut", "Oakfield", "5", "Grocery"],
        ["In 4 days", "2026-12-25", "038261857620", "Prepared Horseradish", "Harbor Hill", "4", "Grocery"],
        ["In 4 days", "2026-12-25", "869982000053", "Garlic Sauerkraut", "Oakfield", "6", "Grocery"],
    ]
    d.rounded_rectangle([tx0, ty0, tx1, y1 - 24], radius=12, outline=(230, 230, 235), fill=CARD)
    table(d, tx0 + 1, ty0 + 12, tx1 - 1, cols, rows, row_h=40, status_col=0)
    d.text((tx0 + 14, y1 - 40),
           "Reference databases: ../barcode-inventory/databases  ·  local log: spoilage.db  ·  daily report at 07:00",
           fill=SECONDARY, font=font(11))
    return img


def main() -> None:
    HERE.mkdir(parents=True, exist_ok=True)
    for name, img in (("inventory", make_inventory()), ("spoilage", make_spoilage())):
        out = img.convert("RGB").resize((W, H), Image.LANCZOS)
        path = HERE / f"{name}.png"
        out.save(path, optimize=True)
        print("wrote", path, f"{path.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
