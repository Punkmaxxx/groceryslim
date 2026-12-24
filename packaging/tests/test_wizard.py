"""Headless PySide6 tests for the Groceryslim first-run setup wizard.

Run with PySide6 available and QT_QPA_PLATFORM=offscreen:
    QT_QPA_PLATFORM=offscreen /path/to/venv/bin/python -m unittest \
        discover -s packaging/tests -p 'test_wizard.py'
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

PACKAGING = Path(__file__).resolve().parents[1]
REPO = PACKAGING.parent
if str(PACKAGING) not in sys.path:
    sys.path.insert(0, str(PACKAGING))

from PySide6 import QtWidgets  # noqa: E402

import setup_model as sm  # noqa: E402
import wizard as wz  # noqa: E402


def make_min_db(path: Path, rows=2):
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path))
    con.execute("""CREATE TABLE products (upc TEXT PRIMARY KEY, title TEXT,
                   brand TEXT, category TEXT, size TEXT, lookup_status TEXT)""")
    for n in range(rows):
        con.execute("INSERT INTO products VALUES (?, ?, ?, ?, ?, 'found')",
                    (f"99900000000{n}", f"Demo Product {n}", "Demo Brand",
                     "Demo", "1 ea"))
    con.commit()
    con.close()


class WizardCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="gs-wizard-test-")
        self.tmp = Path(self._tmp.name)
        self.install_root = self.tmp / "install"
        (self.install_root / "apps" / "barcode-inventory").mkdir(parents=True)
        (self.install_root / "apps" / "spoilage-tracker").mkdir(parents=True)
        (self.install_root / "VERSION").write_text("9.9.9\n", encoding="utf-8")
        src_idb = REPO / "apps" / "barcode-inventory" / "inventory_db.py"
        shutil.copy2(src_idb, self.install_root / "apps" / "barcode-inventory" / "inventory_db.py")
        for rel in ("apps/barcode-inventory/scanner_app.py",
                    "apps/spoilage-tracker/spoilage_app.py"):
            (self.install_root / rel).write_text("# dummy\n", encoding="utf-8")
        self.data_dir = self.tmp / "data"
        self.xdg = self.tmp / "xdg"
        self._env = mock.patch.dict(os.environ, {
            "GROCERYSLIM_APP_SRC": str(self.install_root),
            "GROCERYSLIM_DATA": str(self.data_dir),
            "XDG_DATA_HOME": str(self.xdg),
            "HOME": str(self.tmp / "home"),
            "QT_QPA_PLATFORM": "offscreen",
        }, clear=False)
        self._env.start()

    def tearDown(self):
        self.wizard_deferred_cleanup()
        self._env.stop()
        self._tmp.cleanup()

    def wizard_deferred_cleanup(self):
        for win in list(getattr(self, "_wizards", [])):
            try:
                win.stop_workers()
                win.close()
                win.deleteLater()
            except Exception:
                pass
        QtWidgets.QApplication.processEvents()

    def make_wizard(self, **kwargs):
        defaults = dict(
            install_root=self.install_root,
            data_root=self.data_dir,
            health_checker=lambda url: (True, f"healthy: {url}"),
            email_tester=lambda mail: (True, f"smtp ok: {mail.get('smtp_host')}"),
            open_callback=lambda app: None,
        )
        defaults.update(kwargs)
        win = wz.SetupWizard(**defaults)
        if not hasattr(self, "_wizards"):
            self._wizards = []
        self._wizards.append(win)
        return win

    # -- pages / apply -----------------------------------------------------

    def test_pages_collect_and_apply_full_answers(self):
        win = self.make_wizard()
        win.store_page.store_name_edit.setText("Example Co-op")
        win.store_page.location_edit.setText("Demo row")
        win.data_page.path_edit.setText(str(self.data_dir))
        self.assertTrue(win.data_page.validatePage())

        win.catalogue_page.fresh_radio.setChecked(True)
        win.scanner_page.scan_edit.setText("9990000000017")  # any captured text
        win.scanner_page._captured()
        self.assertIn("Captured", win.scanner_page.result_label.text())
        win.user_page.username_edit.setText("tester")
        win.user_page.display_edit.setText("Test User")
        win.user_page.role_combo.setCurrentIndex(1)  # manager

        win.cloud_page.enable_check.setChecked(True)
        win.cloud_page.url_edit.setText("https://sync.example.invalid")
        win.cloud_page.token_edit.setText("cloud-token")
        ok, msg = win.cloud_page.test_connection()
        self.assertTrue(ok)
        self.assertIn("healthy", msg)
        self.assertIn("healthy", win.cloud_page.status_label.text())

        win.email_page.enable_check.setChecked(True)
        win.email_page.host_edit.setText("smtp.example.invalid")
        win.email_page.port_spin.setValue(587)
        win.email_page.security_combo.setCurrentIndex(1)  # starttls
        win.email_page.username_edit.setText("sender@example.invalid")
        win.email_page.password_edit.setText("mail-password-secret")
        win.email_page.from_edit.setText("sender@example.invalid")
        win.email_page.to_edit.setText("one@example.invalid, two@example.invalid")
        win.email_page.time_edit.setText("06:30")
        win.email_page.frequency_combo.setCurrentIndex(2)  # every_3_days
        win.email_page.daily_auto_check.setChecked(False)
        ok, msg = win.email_page.test_connection()
        self.assertTrue(ok)
        self.assertIn("smtp ok", msg)

        answers = win.collect_answers()
        self.assertEqual(answers["store_name"], "Example Co-op")
        self.assertEqual(answers["scanner_test_code"], "9990000000017")
        self.assertEqual(answers["local_user"]["role"], "manager")
        self.assertTrue(answers["cloud"]["enabled"])
        self.assertEqual(answers["email"]["frequency"], "every_3_days")

        result = win.apply_setup()
        self.assertEqual(result["data_root"], str(self.data_dir.resolve()))
        layout = sm.layout(self.data_dir)
        setup = sm.read_json(layout["setup_config"])
        self.assertEqual(setup["store_name"], "Example Co-op")
        self.assertEqual(setup["local_user"]["username"], "tester")
        self.assertNotIn("cloud-token", json.dumps(setup))
        self.assertNotIn("mail-password-secret", json.dumps(setup))
        cloud = sm.read_json(layout["cloud_sync"])
        self.assertEqual(cloud["url"], "https://sync.example.invalid")
        self.assertEqual(cloud["token"], "cloud-token")
        mail = sm.read_json(layout["spoilage_mail"])
        self.assertEqual(mail["to_addrs"], ["one@example.invalid", "two@example.invalid"])
        self.assertEqual(mail["security"], "starttls")
        self.assertEqual(mail["smtp_port"], 587)
        self.assertEqual(mail["daily_time"], "06:30")
        self.assertEqual(mail["frequency"], "every_3_days")
        self.assertFalse(mail["daily_auto"])
        self.assertIsNotNone(win.result)
        self.assertIn("Example Co-op", win.finish_page.summary_label.text())
        win.finish_page.open_inventory_check.setChecked(False)
        self.assertFalse(win.finish_page.answers()["open_inventory"])

    def test_skipped_cloud_and_email_preserve_existing_files(self):
        layout = sm.ensure_layout(self.data_dir)
        cloud_text = json.dumps({"url": "https://keep.example.invalid",
                                 "token": "keep-token"}, indent=2)
        mail_text = json.dumps({"smtp_host": "keep.example.invalid",
                                "password": "keep-password",
                                "to_addrs": ["keep@example.invalid"]}, indent=2)
        layout["cloud_sync"].write_text(cloud_text, encoding="utf-8")
        layout["spoilage_mail"].write_text(mail_text, encoding="utf-8")
        win = self.make_wizard()
        win.store_page.store_name_edit.setText("Skip Co")
        self.assertFalse(win.cloud_page.enable_check.isChecked())
        self.assertFalse(win.email_page.enable_check.isChecked())
        result = win.apply_setup()
        self.assertFalse(result["cloud_sync"]["enabled"])
        self.assertFalse(result["email"]["enabled"])
        self.assertEqual(layout["cloud_sync"].read_text(encoding="utf-8"), cloud_text)
        self.assertEqual(layout["spoilage_mail"].read_text(encoding="utf-8"), mail_text)

    def test_apply_setup_raises_validation_errors(self):
        win = self.make_wizard()
        win.store_page.store_name_edit.setText("X" * 200)
        self.assertEqual(len(win.store_page.store_name_edit.text()), 120)
        self.assertTrue(any("store name" in e for e in sm.validate_answers(
            sm.normalize_answers({"store_name": "X" * 121}))))
        win.store_page.store_name_edit.setText("Fine")
        win.cloud_page.enable_check.setChecked(True)
        win.cloud_page.url_edit.setText("not-a-url")
        win.cloud_page.token_edit.setText("")
        with self.assertRaises(sm.SetupError) as ctx:
            win.apply_setup()
        self.assertIn("http://", str(ctx.exception))
        self.assertIn("token", str(ctx.exception))

    def test_finish_summary_escapes_store_name(self):
        win = self.make_wizard()
        win.store_page.store_name_edit.setText("<b>Unsafe</b> & Co")
        win.finish_page.refresh_summary()
        summary = win.finish_page.summary_label.text()
        self.assertIn("&lt;b&gt;Unsafe&lt;/b&gt; &amp; Co", summary)
        self.assertNotIn("<b>Unsafe</b>", summary)
        self.assertIn(str(self.data_dir), summary)

    # -- catalogue page ----------------------------------------------------

    def test_catalogue_import_preview_validation_and_apply(self):
        source = self.tmp / "source-dbs"
        make_min_db(source / "aisle.db", rows=3)
        win = self.make_wizard()
        win.finish_page.open_inventory_check.setChecked(False)
        win.catalogue_page.import_radio.setChecked(True)
        win.catalogue_page.source_edit.setText(str(source))
        win.catalogue_page.refresh_preview()
        self.assertIn("1 database(s)", win.catalogue_page.preview_label.text())
        self.assertIn("3 product row(s)", win.catalogue_page.preview_label.text())
        self.assertTrue(win.catalogue_page.validatePage())
        self.assertEqual(win.catalogue_page.answers()["catalogue_mode"], "import")
        win.catalogue_page.import_mode_combo.setCurrentIndex(1)  # move
        result = win.apply_setup()
        self.assertEqual(result["catalogue"]["summary"]["databases"], 1)
        self.assertEqual(result["catalogue"]["summary"]["products"], 3)
        self.assertFalse((source / "aisle.db").exists())  # move

        bad = self.tmp / "missing-folder"
        win.catalogue_page.import_radio.setChecked(True)
        win.catalogue_page.source_edit.setText(str(bad))
        win.catalogue_page.refresh_preview()
        self.assertIn("not found", win.catalogue_page.preview_label.text())
        self.assertFalse(win.catalogue_page.validatePage())
        self.assertTrue(win.catalogue_page.error_label.text())

    def test_catalogue_demo_existing_requires_overwrite_and_fresh_ok(self):
        sm.ensure_layout(self.data_dir)
        make_min_db(sm.layout(self.data_dir)["databases"] / "existing.db")
        win = self.make_wizard()
        win.catalogue_page.demo_radio.setChecked(True)
        win.catalogue_page.overwrite_check.setChecked(False)
        self.assertFalse(win.catalogue_page.validatePage())
        self.assertIn("already contains", win.catalogue_page.error_label.text())
        win.catalogue_page.overwrite_check.setChecked(True)
        self.assertTrue(win.catalogue_page.validatePage())
        win.catalogue_page.fresh_radio.setChecked(True)
        self.assertTrue(win.catalogue_page.validatePage())
        self.assertIn("Fresh:", win.catalogue_page.preview_label.text())
        result = win.apply_setup()  # fresh leaves existing db untouched
        self.assertEqual(result["catalogue"]["summary"]["databases"], 1)

    def test_catalogue_demo_seed_via_apply(self):
        win = self.make_wizard()
        win.finish_page.open_inventory_check.setChecked(False)
        win.catalogue_page.demo_radio.setChecked(True)
        self.assertTrue(win.catalogue_page.validatePage())
        self.assertIn("Demo will create", win.catalogue_page.preview_label.text())
        result = win.apply_setup()
        self.assertEqual(result["catalogue"]["summary"]["databases"], 2)
        self.assertGreater(result["catalogue"]["summary"]["products"], 0)

    # -- data folder / scanner / workers ----------------------------------

    def test_data_folder_validation_accepts_folder_and_rejects_file(self):
        win = self.make_wizard()
        not_dir = self.tmp / "a-file"
        not_dir.write_text("x", encoding="utf-8")
        win.data_page.path_edit.setText(str(not_dir))
        self.assertFalse(win.data_page.validatePage())
        self.assertIn("file", win.data_page.info_label.text().lower())
        target = self.tmp / "chosen-data"
        win.data_page.path_edit.setText(str(target))
        self.assertTrue(win.data_page.validatePage())
        self.assertEqual(win.chosen_data_dir, target)
        self.assertTrue(target.is_dir())
        self.assertIn("databases:", win.data_page.info_label.text())

    def test_scanner_page_captured_validation(self):
        win = self.make_wizard()
        page = win.scanner_page
        # Valid GTIN-13 (999-prefixed, computed check digit)
        gtin = wz._valid_gtin13(42) if hasattr(wz, "_valid_gtin13") else "9990000000017"
        if not wz._is_gtin(gtin):
            body = "999000000042"
            total = sum(int(ch) * (3 if i % 2 == 0 else 1)
                        for i, ch in enumerate(reversed(body)))
            gtin = body + str((10 - total % 10) % 10)
        page.scan_edit.setText(gtin)
        page._captured()
        self.assertIn("valid barcode", page.result_label.text())
        page.scan_edit.setText("abc")
        page._captured()
        self.assertIn("not a GTIN", page.result_label.text())
        page.scan_edit.setText("")
        page._captured()
        self.assertIn("No code", page.result_label.text())

    def test_worker_thread_helpers_and_close(self):
        win = self.make_wizard()
        page = win.cloud_page
        page.enable_check.setChecked(True)
        page.url_edit.setText("https://x.invalid")
        page._start_check()
        for worker in list(page._workers):
            worker.wait(3000)
        QtWidgets.QApplication.processEvents()
        self.assertIn("healthy", page.status_label.text())
        # closeEvent/done should stop workers cleanly.
        win.close()
        self.assertTrue(win.finish_page.open_inventory_check.isChecked())


if __name__ == "__main__":
    unittest.main()
