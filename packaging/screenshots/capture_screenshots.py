#!/usr/bin/env python3
"""Capture the Groceryslim app-store screenshots from the real desktop apps.

Runs the actual Barcode Inventory and Spoilage Tracker GUIs from a temporary
copy of apps/ (with synthetic demo products and expirations — no store data),
grabs each window under Xvfb, and frames it as a 1280x800 store screenshot.

Usage (needs xvfb-run, or any X display, plus a Python with PySide6 for the
Qt app windows — set GROCERYSLIM_QT_PYTHON if that is not the current one):
  GROCERYSLIM_QT_PYTHON=/path/to/pyside6-python \
    xvfb-run -a -s "-screen 0 1600x1000x24" \
    python3 packaging/screenshots/capture_screenshots.py

Outputs packaging/screenshots/inventory.png and spoilage.png.
Requires Pillow + DejaVu Sans fonts; captures the default PySide6/Qt UI.
"""
from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import date, timedelta
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageGrab

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
W, H = 1280, 800

FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"

BG_TOP = (245, 245, 247)
BG_BOT = (228, 230, 236)

# Synthetic demo catalogue — invented brands and generic product names.
DEMO_PRODUCTS = [
    # title, brand, category, size, srp, cost, qty, shelf
    ("Sparkling Water 12 pk", "Northfield", "Beverages", "12 pack", 6.99, 4.35, 24, 18),
    ("Sea Salt Tortilla Chips", "Maple Row", "Snacks", "8 oz", 5.29, 3.54, 12, 7),
    ("Cheddar Shreds", "Green Hills", "Dairy", "8 oz", 4.99, 3.20, 7, 4),
    ("Medium Cheddar Block", "Sunny Orchard", "Dairy", "8 oz", 5.49, 3.61, 18, 12),
    ("Organic String Cheese", "Valley Farm", "Dairy", "8 oz", 6.49, 4.25, 9, 6),
    ("Cream Cheese with Chives", "Dairy Lane", "Dairy", "8 oz", 5.99, 3.80, 5, 3),
    ("Organic Vegenaise", "Riverbend", "Grocery", "16 oz", 7.29, 4.90, 11, 8),
    ("Prepared Horseradish", "Harbor Hill", "Grocery", "6 oz", 4.49, 2.70, 14, 9),
    ("Classic Sauerkraut", "Oakfield", "Grocery", "16 oz", 4.29, 2.55, 22, 15),
    ("Garlic Sauerkraut", "Oakfield", "Grocery", "16 oz", 4.79, 2.85, 16, 10),
    ("Whole Wheat Bread", "Hearthside", "Bakery", "24 oz", 4.99, 2.95, 6, 4),
    ("Corn Flakes", "Millbrook", "Grocery", "18 oz", 5.79, 3.65, 10, 7),
]

# (product index, days from today, units, location)
DEMO_EXPIRATIONS = [
    (2, -2, 2, "backstock"),
    (4, 0, 4, "shelf"),
    (6, 0, 3, "shelf"),
    (1, 1, 6, "backstock"),
    (5, 1, 3, "shelf"),
    (3, 2, 7, "backstock"),
    (8, 2, 5, "shelf"),
    (7, 4, 4, "backstock"),
    (9, 4, 6, "shelf"),
    (10, 6, 4, "backstock"),
]


def upc12(n: int) -> str:
    """Deterministic valid UPC-A (12 digits) for demo row n."""
    body = "0" + f"{1000000000 + n * 7919:010d}"[:10]
    body = body[:11].ljust(11, "0")
    total = sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(body))
    check = (10 - total % 10) % 10
    return body + str(check)


def load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def copy_apps(dst: Path) -> None:
    ignore = shutil.ignore_patterns("web", "__pycache__", "test_*.py", "*.pyc", ".git", "databases", "*.db", "*.db-*")
    app_root = REPO / "apps"
    for app in ("barcode-inventory", "spoilage-tracker"):
        shutil.copytree(app_root / app, dst / "apps" / app, ignore=ignore)


def seed_data(tmp: Path) -> tuple[Path, Path]:
    inv_dir = tmp / "apps" / "barcode-inventory"
    spo_dir = tmp / "apps" / "spoilage-tracker"
    inv_db_mod = load_module(inv_dir / "inventory_db.py", "demo_inventory_db")
    spo_db_mod = load_module(spo_dir / "spoilage_db.py", "demo_spoilage_db")

    base_dir = inv_dir / "databases"
    base_dir.mkdir(parents=True, exist_ok=True)
    registry = inv_db_mod.DatabaseRegistry(base_dir=base_dir)
    db_path = registry.path_for("default")
    db = inv_db_mod.InventoryDB(str(db_path))
    codes = []
    for i, (title, brand, cat, size, srp, cost, qty, shelf) in enumerate(DEMO_PRODUCTS):
        code = upc12(i + 1)
        codes.append(code)
        db.record_scan(
            code,
            info={
                "title": title, "brand": brand, "vendor": brand, "category": cat,
                "size": size, "srp": srp, "cost": cost,
                "description": "Demo catalogue item", "lookup_status": "found",
            },
            sources=["Open Food Facts"],
        )
        db.conn.execute(
            "UPDATE products SET quantity_on_hand=?, shelf_stock=?, back_stock=?, "
            "lookup_status='found' WHERE upc=?",
            (qty, shelf, max(0, qty - shelf), code),
        )
    # Keep the demo catalogue out of any pending lookup queue.
    try:
        db.conn.execute("DELETE FROM lookup_queue")
    except Exception:
        pass
    db.conn.commit()
    db.close()

    store_path = spo_dir / "spoilage.db"
    store = spo_db_mod.SpoilageStore(store_path)
    today = date.today()
    for pidx, delta, units, location in DEMO_EXPIRATIONS:
        store.add_entry(
            codes[pidx], (today + timedelta(days=delta)).isoformat(), units,
            source_db="Default", location=location, today=today, history=False,
        )
    store.close()
    return base_dir, store_path


def wait_and_grab(proc: subprocess.Popen, min_w: int, min_h: int, timeout: float = 30.0) -> Image.Image:
    deadline = time.time() + timeout
    prev_bbox = None
    while time.time() < deadline:
        time.sleep(0.8)
        if proc.poll() is not None:
            err = proc.stderr.read().decode("utf-8", "replace") if proc.stderr else ""
            raise RuntimeError(f"app exited early (rc={proc.returncode}):\n{err}")
        shot = ImageGrab.grab().convert("RGB")
        diff = ImageChops.difference(shot, Image.new("RGB", shot.size, (0, 0, 0)))
        bbox = diff.getbbox()
        if not bbox:
            continue
        w, h = bbox[2] - bbox[0], bbox[3] - bbox[1]
        if w < min_w or h < min_h:
            continue
        if bbox == prev_bbox:
            # Give Qt one more beat to finish drawing, then grab.
            time.sleep(0.5)
            shot = ImageGrab.grab().convert("RGB")
            return shot.crop(bbox)
        prev_bbox = bbox
    raise TimeoutError("timed out waiting for the app window")


def write_runner(tmp: Path, app: str, base_dir: Path, store_path: Path) -> Path:
    """Small PySide6 launcher that opens the real Qt window a little wider than
    its default geometry so every toolbar button/table column fits in the shot
    and clears the Activity Log of temporary demo paths."""
    runner = tmp / f"run_{app}.py"
    if app == "inventory":
        app_dir = tmp / "apps" / "barcode-inventory"
        code = f'''
import sys
sys.path.insert(0, {str(app_dir)!r})
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
import inventory_qt.app as ia
app = QApplication(sys.argv)
w = ia.InventoryMainWindow(
    databases_dir={str(base_dir)!r}, label="default", offline=True,
    spoilage_db_path={str(store_path)!r},
    spoilage_base_url="http://127.0.0.1:9",
    workflow_state_path={str(tmp / "no-workflow.json")!r},
    cloud_config_path={str(tmp / "no-cloud-sync.json")!r})
w.resize(1260, 880)
w.show()
def _tidy():
    w.clear_log()
QTimer.singleShot(300, _tidy)
QTimer.singleShot(900, _tidy)
sys.exit(app.exec())
'''
    else:
        app_dir = tmp / "apps" / "spoilage-tracker"
        code = f'''
import sys
sys.path.insert(0, {str(app_dir)!r})
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
import spoilage_qt.app as sa
app = QApplication(sys.argv)
w = sa.SpoilageMainWindow(
    store_path={str(store_path)!r}, reference_dir={str(base_dir)!r},
    parity=False,
    mail_config_path={str(tmp / "no-spoilage-mail.json")!r},
    sync_config_path={str(tmp / "no-spoilage-sync.json")!r},
    workflow_session_path={str(tmp / "no-workflow.json")!r},
    auto_timer=False)
w.resize(1280, 920)
w.show()
def _tidy():
    w._clear_log()
QTimer.singleShot(300, _tidy)
QTimer.singleShot(900, _tidy)
sys.exit(app.exec())
'''
    runner.write_text(code, encoding="utf-8")
    return runner


def _has_pyside(python: str) -> bool:
    if not python:
        return False
    try:
        return subprocess.run([python, "-c", "import PySide6"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=10).returncode == 0
    except Exception:
        return False


def qt_python() -> str:
    """Interpreter used to launch the Qt app windows (needs PySide6)."""
    wanted = (os.environ.get("GROCERYSLIM_QT_PYTHON")
              or os.environ.get("QT_PYTHON") or sys.executable)
    if _has_pyside(wanted):
        return wanted
    if wanted != sys.executable and _has_pyside(sys.executable):
        return sys.executable
    raise RuntimeError(
        "PySide6 not found in the screenshot launcher Python; set "
        "GROCERYSLIM_QT_PYTHON to a Python with PySide6 (the Qt apps are "
        "PySide6 by default).")


def capture_app(app: str, tmp: Path, base_dir: Path, store_path: Path) -> Image.Image:
    env = os.environ.copy()
    env.update({
        "USER": "demo",
        "LOGNAME": "demo",
        "PYTHONDONTWRITEBYTECODE": "1",
        "HOME": str(tmp / "home"),
        "XDG_CONFIG_HOME": str(tmp / "cfg"),
        "XDG_DATA_HOME": str(tmp / "share"),
        "QT_QPA_PLATFORM": "xcb",
        "BARCODE_DB_DIR": str(base_dir),
        "BARCODE_SYNC_CONFIG": str(tmp / "no-cloud-sync.json"),
        "WORKFLOW_SESSION_PATH": str(tmp / "no-workflow.json"),
        "SPOILAGE_SYNC_CONFIG": str(tmp / "no-spoilage-sync.json"),
        "SPOILAGE_MAIL_CONFIG": str(tmp / "no-spoilage-mail.json"),
        "SPOILAGE_CLOUD_CONFIG": str(tmp / "no-spoilage-sync.json"),
    })
    for key in ("GROCERYSLIM_DATA", "GROCERYSLIM_APP_SRC", "WAYLAND_DISPLAY",
                "SESSION_MANAGER"):
        env.pop(key, None)
    runner = write_runner(tmp, app, base_dir, store_path)
    if app == "inventory":
        app_dir = tmp / "apps" / "barcode-inventory"
        min_w, min_h = 1150, 800
    else:
        app_dir = tmp / "apps" / "spoilage-tracker"
        min_w, min_h = 1150, 850
    proc = subprocess.Popen([qt_python(), str(runner)], cwd=str(app_dir), env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        return wait_and_grab(proc, min_w, min_h)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)


def font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT_BOLD if bold else FONT_REG, size)


def compose(content: Image.Image, title: str) -> Image.Image:
    # Gradient backdrop
    canvas = Image.new("RGBA", (W, H))
    grad = Image.new("RGB", (1, H))
    for y in range(H):
        t = y / (H - 1)
        grad.putpixel((0, y), tuple(round(BG_TOP[i] + (BG_BOT[i] - BG_TOP[i]) * t) for i in range(3)))
    canvas.paste(grad.resize((W, H)), (0, 0))

    margin_x, margin_top = 56, 44
    titlebar_h = 40
    max_w = W - margin_x * 2
    max_h = H - margin_top * 2 - titlebar_h
    scale = min(max_w / content.width, max_h / content.height)
    cw, ch = max(1, round(content.width * scale)), max(1, round(content.height * scale))
    body = content.resize((cw, ch), Image.LANCZOS)
    fw, fh = cw, ch + titlebar_h
    x0 = (W - fw) // 2
    y0 = (H - fh) // 2

    # Shadow
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle(
        [x0 + 2, y0 + 8, x0 + fw - 2, y0 + fh + 10], radius=16, fill=(0, 0, 0, 85))
    canvas.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(16)))

    # Window frame
    win = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
    wd = ImageDraw.Draw(win)
    wd.rectangle([0, 0, fw, fh], fill=(44, 44, 47, 255))
    win.paste(body.convert("RGBA"), (0, titlebar_h))
    # Rounded corners mask
    mask = Image.new("L", (fw, fh), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, fw - 1, fh - 1], radius=16, fill=255)
    win.putalpha(mask)
    wd = ImageDraw.Draw(win)
    # Title bar dots + centered title
    for i, col in enumerate([(255, 95, 87), (255, 189, 46), (40, 200, 64)]):
        wd.ellipse([16 + i * 22, 14, 32 + i * 22, 30], fill=col + (255,))
    f = font(13, True)
    tw = wd.textlength(title, font=f)
    wd.text(((fw - tw) / 2, 11), title, fill=(235, 235, 240, 255), font=f)
    # Thin separator under title bar
    wd.line([0, titlebar_h - 1, fw, titlebar_h - 1], fill=(24, 24, 26, 255), width=1)
    canvas.alpha_composite(win, (x0, y0))
    return canvas.convert("RGB")


def main() -> None:
    here = HERE
    here.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="groceryslim-shots-", dir="/tmp"))
    for sub in ("home", "cfg", "share"):
        (tmp / sub).mkdir(parents=True, exist_ok=True)
    try:
        copy_apps(tmp)
        base_dir, store_path = seed_data(tmp)
        shots = {
            "inventory": ("inventory", "Barcode Inventory — Default"),
            "spoilage": ("spoilage", "Spoilage Tracker — Expiration log"),
        }
        for filename, (app, title) in shots.items():
            raw = capture_app(app, tmp, base_dir, store_path)
            out = compose(raw, title)
            path = here / f"{filename}.png"
            out.save(path, optimize=True)
            print(f"wrote {path} ({out.size[0]}x{out.size[1]}, {path.stat().st_size // 1024} KB)")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
