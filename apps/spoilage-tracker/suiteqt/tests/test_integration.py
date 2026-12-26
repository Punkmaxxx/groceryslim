"""Cross-app integration tests for the PySide6 ports.

Each step runs as a subprocess through ``tests/_helpers/port_ops.py`` so that
the ports' top-level module names never collide in one interpreter, and every
step uses synthetic temp SQLite data only.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
HELPER = Path(__file__).resolve().parent / "port_ops.py"
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from suiteqt.upstream import import_from, repo_dir  # noqa: E402

APP_SCRIPTS = {
    "spoilage": ("spoilage", "spoilage_app.py"),
    "inventory": ("inventory", "scanner_app.py"),
}


def _has_repo(key: str) -> bool:
    try:
        return repo_dir(key).is_dir()
    except RuntimeError:
        return False


def _run_scenario(scenario: str, tmp: Path) -> dict:
    """Run one port scenario in its own process and parse the JSON result line."""
    env = dict(os.environ)
    env["QT_QPA_PLATFORM"] = "offscreen"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc = subprocess.run(
        [sys.executable, str(HELPER), scenario, str(tmp)],
        cwd=str(REPO), env=env, text=True, capture_output=True, timeout=120,
    )
    if proc.returncode != 0:
        raise AssertionError(
            f"scenario '{scenario}' failed ({proc.returncode}):\n"
            f"STDOUT:\n{proc.stdout[-3000:]}\nSTDERR:\n{proc.stderr[-4000:]}")
    lines = [line for line in proc.stdout.splitlines()
             if line.strip().startswith("{")]
    if not lines:
        raise AssertionError(
            f"scenario '{scenario}' produced no JSON:\n"
            f"STDOUT:\n{proc.stdout[-2000:]}\nSTDERR:\n{proc.stderr[-3000:]}")
    return json.loads(lines[-1])


class UpstreamSourceTests(unittest.TestCase):
    def test_all_upstream_data_layers_resolve_and_import(self):
        expected = {
            "spoilage": ("spoilage_db", "SpoilageStore"),
            "inventory": ("inventory_db", "InventoryDB"),
        }
        for repo_key, (module_name, symbol) in expected.items():
            if not _has_repo(repo_key):
                continue
            path = repo_dir(repo_key)
            self.assertTrue(path.is_dir(), repo_key)
            module = import_from(repo_key, module_name)
            self.assertTrue(hasattr(module, symbol), f"{module_name}.{symbol}")

    def test_every_port_cli_help_exits_clean(self):
        for app_name, (repo_key, script_name) in APP_SCRIPTS.items():
            if not _has_repo(repo_key):
                continue
            script = repo_dir(repo_key) / script_name
            self.assertTrue(script.is_file(), app_name)
            env = dict(os.environ)
            env["QT_QPA_PLATFORM"] = "offscreen"
            env["PYTHONDONTWRITEBYTECODE"] = "1"
            proc = subprocess.run(
                [sys.executable, str(script), "--help"],
                cwd=str(repo_dir(repo_key)), env=env, text=True,
                capture_output=True, timeout=60)
            self.assertEqual(proc.returncode, 0,
                             f"{app_name} --help failed: {proc.stderr[-1000:]}")
            self.assertIn("usage", (proc.stdout + proc.stderr).lower())


class SpoilageInventoryParityTests(unittest.TestCase):
    """spoilage port delivery -> stock parity mirror -> inventory port audit/override."""

    @unittest.skipUnless(_has_repo("inventory") and _has_repo("spoilage"),
                         "inventory / spoilage repos not present in this suite")
    def test_spoilage_mirrors_stock_and_inventory_audit_reads_it(self):
        with tempfile.TemporaryDirectory(prefix="suite-parity-") as td:
            tmp = Path(td)
            inv = _run_scenario("inventory_setup", tmp)
            self.assertTrue(inv["add_ok"], inv)

            sp = _run_scenario("spoil_inventory_setup", tmp)
            self.assertNotIn("error", sp, sp)
            self.assertEqual(sp["saved"], [True, True])
            stock = sp["stock"]
            self.assertEqual(int(stock["total"]), 7, stock)
            self.assertEqual(int(stock["shelf"]), 5, stock)
            self.assertEqual(int(stock["backstock"]), 2, stock)

            verify = _run_scenario("inventory_verify_and_override", tmp)
            # stock parity already mirrored into the Barcode Inventory DB before any audit
            self.assertEqual(verify["before"], {"shelf_stock": 5, "back_stock": 2,
                                                "quantity_on_hand": 7}, verify["before"])
            # inventory port reads dated spoilage stock from the shared spoilage DB
            ss = verify["spoilage_stock"]
            self.assertTrue(ss["ok"], ss)
            self.assertEqual((ss["shelf"], ss["backstock"], ss["total"]), (5, 2, 7), ss)
            self.assertEqual(ss["lots"], 2, ss)
            # audit override 7 -> 9 wrote shelf 7 / back 2 / total 9 and
            # automatically reconciled the local Spoilage Tracker lots
            self.assertTrue(verify["reviewed"])
            self.assertIn("7 → 9 units total", verify["confirm_text"])
            self.assertIn("Spoilage Tracker dated stock: 7 units total", verify["confirm_text"])
            self.assertEqual(verify["after"], {"shelf_stock": 7, "back_stock": 2,
                                               "quantity_on_hand": 9}, verify["after"])
            self.assertEqual(verify["prompt"], "")
            self.assertTrue(verify["closed_after"])
            spo_after = verify["spoilage_after"]
            self.assertTrue(spo_after["ok"], spo_after)
            self.assertEqual((spo_after["shelf"], spo_after["backstock"],
                              spo_after["total"]), (7, 2, 9), spo_after)
            self.assertEqual(spo_after["lots"], 2, spo_after)
            # no fallback prompt means no deep-link capture was needed
            self.assertEqual(verify["link"], "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
