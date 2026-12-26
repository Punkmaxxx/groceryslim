#!/usr/bin/env python3
"""Subprocess worker for cross-app integration tests.

Each scenario runs in its own process so the ports' generic module names
(``app``, ``models``, ``dialogs``, ``bridge`` …) never collide on sys.path.
Usage: ``port_ops.py <scenario> <tmpdir>`` — prints one JSON object on stdout.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

# Valid synthetic GTIN-13 (private 999 prefix — not a real store product).
def _gtin13(prefix12: str) -> str:
    digits = [int(c) for c in prefix12]
    total = sum(d * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(digits)))
    return prefix12 + str((10 - total % 10) % 10)


UPC = _gtin13("999000200001")


def _jsonable(value):
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    try:
        return dict(value)  # sqlite3.Row
    except Exception:
        return str(value)


_APP_PACKAGES = {
    "inventory": ("inventory", "inventory_qt"),
    "spoilage": ("spoilage", "spoilage_qt"),
}


def _ensure_repo_app(name: str) -> Path:
    from suiteqt.upstream import repo_dir
    repo_key, package = _APP_PACKAGES[name]
    app_dir = repo_dir(repo_key) / package
    if str(app_dir) not in sys.path:
        sys.path.insert(0, str(app_dir))
    return app_dir


def inventory_setup(tmp: Path) -> dict:
    """Create an aisle database with a synthetic product via the inventory port."""
    _ensure_repo_app("inventory")
    from PySide6.QtWidgets import QApplication
    from suiteqt.theme import apply_theme
    from app import InventoryMainWindow

    qt = QApplication.instance() or QApplication([])
    apply_theme(qt)
    dbdir = tmp / "databases"
    dbdir.mkdir(parents=True, exist_ok=True)
    opened: list[tuple[str, dict]] = []

    def open_link(link, info):
        opened.append((link, dict(info)))
        return True, "captured for test"

    w = InventoryMainWindow(
        databases_dir=str(dbdir), spoilage_db_path=str(tmp / "spoilage.db"),
        offline=True, open_link_callback=open_link)
    try:
        created_ok, created_label = w.create_database("Dairy")
        ok, row = w.manual_add_product({
            "upc": UPC, "title": "Integration Milk", "brand": "TestFarm",
            "vendor": "TestVendor", "category": "Dairy", "size": "1 gal",
            "srp": 3.49, "cost": 1.20, "quantity_on_hand": 0,
            "shelf_stock": 0, "back_stock": 0,
        })
        row = row if isinstance(row, dict) else (w.db.get(UPC) or {})
        return {
            "created_ok": created_ok, "label": created_label,
            "db_path": str(w.db_path), "upc": UPC,
            "add_ok": bool(ok), "title": row.get("title"),
            "quantity_on_hand": row.get("quantity_on_hand"),
        }
    finally:
        w.prepare_close()
        w.close()
        qt.processEvents()


def spoil_inventory_setup(tmp: Path) -> dict:
    """Spoilage port logs delivery lots; parity must mirror onto the inventory DB."""
    _ensure_repo_app("spoilage")
    from PySide6.QtWidgets import QApplication
    from suiteqt.theme import apply_theme
    from app import SpoilageMainWindow

    qt = QApplication.instance() or QApplication([])
    apply_theme(qt)
    w = SpoilageMainWindow(
        store_path=str(tmp / "spoilage.db"), reference_dir=str(tmp / "databases"),
        parity=True, mail_config_path=str(tmp / "mail.json"),
        sync_config_path=str(tmp / "sync.json"),
        workflow_session_path=str(tmp / "workflow-session.json"),
        auto_timer=False)
    try:
        product = w.catalog.lookup(UPC)
        if not product:
            return {"error": "reference catalog did not find the inventory product"}
        ok1, rec1 = w.save_entry(product, None, "2027-01-10", 5, "shelf")
        ok2, rec2 = w.save_entry(product, None, "2027-01-10", 2, "backstock")
        # Same parity mirror the delivery dialogs call after saving an entry.
        parity = w._sync_inventory_stock(UPC, product.get("source") or "", log=True)
        stock = w.store.stock_by_location(UPC)
        return {
            "source": product.get("source"), "title": product.get("title"),
            "saved": [ok1, ok2],
            "stock": _jsonable(stock),
            "parity": _jsonable(parity),
        }
    finally:
        w.close()
        qt.processEvents()


def inventory_verify_and_override(tmp: Path) -> dict:
    """Inventory port reads spoilage dated stock + applies an audit override."""
    _ensure_repo_app("inventory")
    from PySide6.QtWidgets import QApplication
    from suiteqt.theme import apply_theme
    from app import InventoryMainWindow
    from dialogs import InventoryAuditDialog

    qt = QApplication.instance() or QApplication([])
    apply_theme(qt)
    captured: list[tuple[str, dict]] = []

    def open_link(link, info):
        captured.append((link, dict(info)))
        return True, "captured for test"

    w = InventoryMainWindow(
        databases_dir=str(tmp / "databases"), spoilage_db_path=str(tmp / "spoilage.db"),
        offline=True, label="Dairy", open_link_callback=open_link)
    try:
        row = w.db.get(UPC) or {}
        sp = w._spoilage_stock_for(UPC)
        before = {"shelf_stock": row.get("shelf_stock"),
                  "back_stock": row.get("back_stock"),
                  "quantity_on_hand": row.get("quantity_on_hand")}
        dlg = InventoryAuditDialog(w, UPC, row, spoilage=sp)
        dlg.qty_edit.setText("9")
        reviewed = dlg._review("enter")
        confirm_text = dlg.confirm_summary_label.text()
        dlg._confirm_override()
        row2 = w.db.get(UPC) or {}
        after = {"shelf_stock": row2.get("shelf_stock"),
                 "back_stock": row2.get("back_stock"),
                 "quantity_on_hand": row2.get("quantity_on_hand")}
        prompt = dlg.spoilage_prompt_label.text()
        stage_after = dlg.stage
        closed_after = bool(dlg._closed)
        sp_after = w._spoilage_stock_for(UPC)
        if not dlg._closed:
            dlg._open_spoilage_check()
        link, info = captured[0] if captured else ("", {})
        return {
            "before": before, "spoilage_stock": _jsonable(sp),
            "reviewed": bool(reviewed), "confirm_text": confirm_text,
            "after": after, "prompt": prompt, "spoilage_after": _jsonable(sp_after),
            "stage_after": stage_after, "closed_after": closed_after,
            "link": link, "args": _jsonable(info.get("args")),
            "link_info": _jsonable(info),
        }
    finally:
        w.prepare_close()
        w.close()
        qt.processEvents()


SCENARIOS = {
    "inventory_setup": inventory_setup,
    "spoil_inventory_setup": spoil_inventory_setup,
    "inventory_verify_and_override": inventory_verify_and_override,
}


def main() -> int:
    if len(sys.argv) != 3 or sys.argv[1] not in SCENARIOS:
        print(f"usage: {sys.argv[0]} <{'|'.join(SCENARIOS)}> <tmpdir>", file=sys.stderr)
        return 2
    result = SCENARIOS[sys.argv[1]](Path(sys.argv[2]))
    print(json.dumps(_jsonable(result)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
