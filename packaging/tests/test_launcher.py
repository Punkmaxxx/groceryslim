"""Offline tests for the Groceryslim launcher / setup model (stdlib only)."""
from __future__ import annotations

import io
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

PACKAGING = Path(__file__).resolve().parents[1]
REPO = PACKAGING.parent
if str(PACKAGING) not in sys.path:
    sys.path.insert(0, str(PACKAGING))

import launcher  # noqa: E402
import setup_model as sm  # noqa: E402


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


class PackagingCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="gs-pack-test-")
        self.tmp = Path(self._tmp.name)
        self.install_root = self.tmp / "install"
        (self.install_root / "apps" / "barcode-inventory").mkdir(parents=True)
        (self.install_root / "apps" / "spoilage-tracker").mkdir(parents=True)
        (self.install_root / "VERSION").write_text("9.9.9\n", encoding="utf-8")
        src_idb = REPO / "apps" / "barcode-inventory" / "inventory_db.py"
        shutil.copy2(src_idb, self.install_root / "apps" / "barcode-inventory" / "inventory_db.py")
        for rel in ("apps/barcode-inventory/scanner_app.py",
                    "apps/barcode-inventory/barcode_scanner.py",
                    "apps/spoilage-tracker/spoilage_app.py",
                    "apps/spoilage-tracker/spoilage_cli.py"):
            (self.install_root / rel).write_text("#!/usr/bin/env python3\n", encoding="utf-8")
        self.data_dir = self.tmp / "data"
        self.xdg = self.tmp / "xdg"
        self.home = self.tmp / "home"
        self._env = mock.patch.dict(os.environ, {
            "GROCERYSLIM_APP_SRC": str(self.install_root),
            "GROCERYSLIM_DATA": str(self.data_dir),
            "XDG_DATA_HOME": str(self.xdg),
            "HOME": str(self.home),
        }, clear=True)
        self._env.start()

    def tearDown(self):
        self._env.stop()
        self._tmp.cleanup()


class TestLauncherLayout(PackagingCase):
    def test_prepare_user_data_creates_dirs_and_version(self):
        dest, paths, migrated = launcher.prepare_user_data(quiet=True)
        self.assertEqual(dest, self.data_dir.resolve())
        for key in ("databases", "config", "data", "backups", "logs"):
            self.assertTrue(paths[key].is_dir(), key)
        self.assertEqual((dest / ".version").read_text(encoding="utf-8").strip(), "9.9.9")
        self.assertFalse(migrated.get("migrated"))

    def test_migration_copies_legacy_data_with_backup_once(self):
        legacy_inv = self.data_dir / "apps" / "barcode-inventory"
        legacy_spo = self.data_dir / "apps" / "spoilage-tracker"
        make_min_db(legacy_inv / "databases" / "produce.db", rows=3)
        (legacy_inv / "databases" / "categories.json").write_text(
            json.dumps({"categories": ["Demo", "Produce"]}), encoding="utf-8")
        (legacy_inv / "cloud-sync.json").write_text(
            json.dumps({"url": "https://sync.example.invalid", "token": "legacy-token"}),
            encoding="utf-8")
        (legacy_inv / "workflow-session.json").write_text("{}", encoding="utf-8")
        legacy_spo.mkdir(parents=True)
        (legacy_spo / "spoilage-mail.json").write_text("{}", encoding="utf-8")
        (legacy_spo / "spoilage-sync.json").write_text("{}", encoding="utf-8")
        conn = sqlite3.connect(str(legacy_spo / "spoilage.db"))
        conn.execute("CREATE TABLE expirations (id INTEGER PRIMARY KEY)")
        conn.commit()
        conn.close()
        (legacy_inv / "backups").mkdir()
        (legacy_inv / "backups" / "old.db").write_bytes(b"old")
        # Launcher runs migration once and preserves the legacy folder.
        dest, paths, migrated = launcher.prepare_user_data(quiet=True)
        self.assertTrue(migrated.get("migrated"))
        self.assertEqual(migrated.get("copied"), 7)
        self.assertTrue(paths["backups"].is_dir())
        self.assertGreaterEqual(len(list(paths["backups"].iterdir())), 1)
        self.assertTrue((paths["databases"] / "produce.db").is_file())
        self.assertTrue((paths["databases"] / "categories.json").is_file())
        self.assertEqual(sm.read_json(paths["cloud_sync"])["token"], "legacy-token")
        self.assertTrue(paths["spoilage_db"].is_file())
        self.assertTrue(paths["spoilage_mail"].is_file())
        self.assertTrue(paths["spoilage_sync"].is_file())
        self.assertTrue(paths["workflow_session"].is_file())
        self.assertTrue(legacy_inv.is_dir())  # code/legacy folder left untouched
        second = sm.migrate_legacy(dest, version="9.9.9")
        self.assertFalse(second.get("migrated"))
        self.assertEqual(second.get("reason"), "already migrated")

    def test_diagnostics_redacts_secrets(self):
        dest, paths, _ = launcher.prepare_user_data(quiet=True)
        (paths["cloud_sync"]).write_text(json.dumps({"token": "top-secret-token"}),
                                         encoding="utf-8")
        (paths["spoilage_mail"]).write_text(json.dumps({"password": "hunter2-secret"}),
                                            encoding="utf-8")
        text = sm.diagnostics_text(install_root=self.install_root, data_root=dest)
        self.assertNotIn("top-secret-token", text)
        self.assertNotIn("hunter2-secret", text)
        self.assertIn("Groceryslim diagnostics (redacted", text)
        self.assertIn("data folder writable: yes", text)
        self.assertIn("PySide6:", text)
        self.assertIn("cloud-sync.json=yes", text)

    def test_run_qt_injects_default_paths_and_env(self):
        captured = {}

        def fake_execve(path, argv, env):
            captured["path"] = path
            captured["argv"] = argv
            captured["env"] = env

        with mock.patch.object(launcher, "_check_pyside6", return_value=True), \
                mock.patch("launcher.os.chdir") as chdir, \
                mock.patch("launcher.os.execve", side_effect=fake_execve):
            os.environ["DISPLAY"] = ":99"
            rc = launcher.cmd_run("inventory", False, ["--label", "Dairy", "--legacy-note"])
        self.assertEqual(rc, 0)
        self.assertEqual(captured["path"], sys.executable)
        argv = captured["argv"]
        self.assertTrue(argv[1].endswith("apps/barcode-inventory/scanner_app.py"))
        self.assertIn("--databases-dir", argv)
        self.assertEqual(argv[argv.index("--databases-dir") + 1],
                         str(sm.layout(self.data_dir)["databases"]))
        self.assertEqual(argv[argv.index("--spoilage-db") + 1],
                         str(sm.layout(self.data_dir)["spoilage_db"]))
        self.assertIn("--cloud-config", argv)
        self.assertEqual(argv[-3:], ["--label", "Dairy", "--legacy-note"])
        env = captured["env"]
        layout = sm.layout(self.data_dir)
        self.assertEqual(env["BARCODE_DB_DIR"], str(layout["databases"]))
        self.assertEqual(env["BARCODE_SYNC_CONFIG"], str(layout["cloud_sync"]))
        self.assertEqual(env["SPOILAGE_STORE"], str(layout["spoilage_db"]))
        self.assertEqual(env["SPOILAGE_REFERENCE_DIR"], str(layout["databases"]))
        self.assertEqual(env["SPOILAGE_MAIL_CONFIG"], str(layout["spoilage_mail"]))
        self.assertEqual(env["SPOILAGE_SYNC_CONFIG"], str(layout["spoilage_sync"]))
        self.assertEqual(env["SPOILAGE_CLOUD_CONFIG"], str(layout["cloud_sync"]))
        self.assertEqual(env["WORKFLOW_SESSION_PATH"], str(layout["workflow_session"]))
        self.assertEqual(env["PYTHONUTF8"], "1")
        chdir.assert_called_once_with(self.install_root / "apps" / "barcode-inventory")

    def test_run_legacy_tk_and_cli_do_not_inject_qt_flags(self):
        captured = []

        def fake_execve(path, argv, env):
            captured.append((argv, env))

        with mock.patch.object(launcher, "_check_tk", return_value=True), \
                mock.patch("launcher.os.chdir"), \
                mock.patch("launcher.os.execve", side_effect=fake_execve):
            os.environ["DISPLAY"] = ":99"
            launcher.cmd_run("spoilage", False, ["--legacy-tk", "--store", "/tmp/x.db"])
            launcher.cmd_run("spoilage", True, ["--list"])
        legacy_argv, legacy_env = captured[0]
        self.assertEqual(legacy_argv[1:], 
                         [str(self.install_root / "apps/spoilage-tracker/spoilage_app.py"),
                          "--legacy-tk", "--store", "/tmp/x.db"])
        self.assertEqual(legacy_env["SPOILAGE_STORE"],
                         str(sm.layout(self.data_dir)["spoilage_db"]))
        cli_argv, cli_env = captured[1]
        self.assertEqual(cli_argv[1:],
                         [str(self.install_root / "apps/spoilage-tracker/spoilage_cli.py"),
                          "--list"])
        self.assertNotIn("--store", cli_argv)
        self.assertEqual(cli_env["SPOILAGE_CLOUD_CONFIG"],
                         str(sm.layout(self.data_dir)["cloud_sync"]))

    def test_noninteractive_setup_cli_writes_config(self):
        answers = self.tmp / "answers.json"
        answers.write_text(json.dumps({
            "store_name": "Example Co-op", "location": "Test row",
            "catalogue_mode": "fresh",
            "local_user": {"username": "tester", "display_name": "Test User",
                           "role": "manager"},
        }), encoding="utf-8")
        out = io.StringIO()
        with redirect_stdout(out):
            rc = launcher.cmd_setup(["--non-interactive", "--answers", str(answers)])
        self.assertEqual(rc, 0)
        setup = sm.read_json(sm.layout(self.data_dir)["setup_config"])
        self.assertEqual(setup["store_name"], "Example Co-op")
        self.assertEqual(setup["local_user"]["role"], "manager")
        self.assertIn("Setup complete", out.getvalue())
        # Invalid answers file returns a clean error.
        bad = self.tmp / "bad.json"
        bad.write_text(json.dumps({"cloud": {"enabled": True, "url": "not-a-url",
                                             "token": ""}}), encoding="utf-8")
        err = io.StringIO()
        with mock.patch("sys.stderr", err):
            rc2 = launcher.cmd_setup(["--non-interactive", "--answers", str(bad)])
        self.assertEqual(rc2, 1)
        self.assertIn("Setup failed", err.getvalue())


class TestSetupModel(PackagingCase):
    def test_apply_setup_writes_configs_with_private_modes_and_summary(self):
        raw = {
            "store_name": "Example Co-op",
            "location": "Demo",
            "catalogue_mode": "fresh",
            "cloud": {"enabled": True, "url": "https://sync.example.invalid/",
                      "token": "cloud-token-secret"},
            "email": {
                "enabled": True, "smtp_host": "smtp.example.invalid", "smtp_port": 587,
                "security": "starttls", "username": "sender@example.invalid",
                "password": "mail-password-secret", "from_addr": "sender@example.invalid",
                "to_addrs": "one@example.invalid, two@example.invalid",
                "daily_time": "06:30", "frequency": "every_3_days", "daily_auto": False,
            },
        }
        result = sm.apply_setup_answers(self.install_root, self.data_dir, raw)
        layout = sm.layout(self.data_dir)
        self.assertTrue(layout["cloud_sync"].is_file())
        cloud = sm.read_json(layout["cloud_sync"])
        self.assertEqual(cloud["url"], "https://sync.example.invalid")
        self.assertEqual(cloud["token"], "cloud-token-secret")
        self.assertEqual(layout["cloud_sync"].stat().st_mode & 0o777, 0o600)
        mail = sm.read_json(layout["spoilage_mail"])
        self.assertEqual(mail["to_addrs"], ["one@example.invalid", "two@example.invalid"])
        self.assertEqual(mail["smtp_port"], 587)
        self.assertEqual(mail["frequency"], "every_3_days")
        self.assertEqual(mail["daily_time"], "06:30")
        self.assertFalse(mail["daily_auto"])
        self.assertEqual(layout["spoilage_mail"].stat().st_mode & 0o777, 0o600)
        setup_text = layout["setup_config"].read_text(encoding="utf-8")
        setup = json.loads(setup_text)
        self.assertEqual(setup["store_name"], "Example Co-op")
        self.assertEqual(setup["setup_version"], 1)
        self.assertEqual(setup["app_version"], "9.9.9")
        self.assertEqual(setup["cloud_sync_enabled"], True)
        self.assertEqual(setup["email_enabled"], True)
        self.assertNotIn("cloud-token-secret", setup_text)
        self.assertNotIn("mail-password-secret", setup_text)
        self.assertEqual(layout["setup_config"].stat().st_mode & 0o777, 0o600)
        # Re-applying backs up the previous setup.json.
        sm.apply_setup_answers(self.install_root, self.data_dir,
                               {"store_name": "Second Co-op"})
        backups = list(layout["backups"].glob("setup-*.json"))
        self.assertEqual(len(backups), 1)
        self.assertIn("Example Co-op", backups[0].read_text(encoding="utf-8"))

    def test_skipping_cloud_and_email_preserves_existing_configs(self):
        layout = sm.ensure_layout(self.data_dir)
        cloud_text = json.dumps({"url": "https://keep.example.invalid",
                                 "token": "keep-token", "operator": "Keep"},
                                indent=2)
        mail_text = json.dumps({"smtp_host": "keep.example.invalid",
                                "password": "keep-password", "to_addrs": ["keep@example.invalid"]},
                               indent=2)
        layout["cloud_sync"].write_text(cloud_text, encoding="utf-8")
        layout["spoilage_mail"].write_text(mail_text, encoding="utf-8")
        sm.apply_setup_answers(self.install_root, self.data_dir, {"store_name": "Skip Co"})
        self.assertEqual(layout["cloud_sync"].read_text(encoding="utf-8"), cloud_text)
        self.assertEqual(layout["spoilage_mail"].read_text(encoding="utf-8"), mail_text)
        setup = sm.read_json(layout["setup_config"])
        self.assertFalse(setup["cloud_sync_enabled"])
        self.assertFalse(setup["email_enabled"])

    def test_import_copy_backup_and_move(self):
        source = self.tmp / "source-dbs"
        make_min_db(source / "aisle.db", rows=2)
        (source / "categories.json").write_text('{"categories": ["Demo"]}', encoding="utf-8")
        target = self.tmp / "data-copy"
        res = sm.apply_setup_answers(self.install_root, target, {
            "catalogue_mode": "import", "catalogue_source_dir": str(source),
            "catalogue_import_mode": "copy", "catalogue_backup": True,
        })
        self.assertEqual(res["catalogue"]["summary"]["databases"], 1)
        self.assertEqual(res["catalogue"]["summary"]["products"], 2)
        layout = sm.layout(target)
        self.assertTrue((layout["databases"] / "aisle.db").is_file())
        self.assertTrue((layout["databases"] / "categories.json").is_file())
        self.assertTrue((source / "aisle.db").is_file())  # copy keeps source
        # Second import backs up the existing target database first.
        source2 = self.tmp / "source2"
        make_min_db(source2 / "aisle2.db", rows=1)
        res2 = sm.apply_setup_answers(self.install_root, target, {
            "catalogue_mode": "import", "catalogue_source_dir": str(source2),
            "catalogue_import_mode": "copy", "catalogue_backup": True,
        })
        self.assertTrue(res2["catalogue"].get("backup"))
        backup_dir = Path(res2["catalogue"]["backup"])
        self.assertTrue((backup_dir / "databases" / "aisle.db").is_file())
        self.assertTrue((layout["databases"] / "aisle2.db").is_file())
        # Move removes source files from the import folder.
        target_move = self.tmp / "data-move"
        source3 = self.tmp / "source3"
        make_min_db(source3 / "moved.db", rows=1)
        sm.apply_setup_answers(self.install_root, target_move, {
            "catalogue_mode": "import", "catalogue_source_dir": str(source3),
            "catalogue_import_mode": "move", "catalogue_backup": True,
        })
        self.assertFalse((source3 / "moved.db").exists())
        self.assertTrue((sm.layout(target_move)["databases"] / "moved.db").is_file())

    def test_import_requires_db_files(self):
        empty = self.tmp / "empty-src"
        empty.mkdir()
        with self.assertRaises(sm.SetupError):
            sm.import_databases(empty, self.data_dir)
        with self.assertRaises(sm.SetupError):
            sm.import_databases(self.tmp / "missing", self.data_dir)

    def test_demo_seed_and_overwrite_backup(self):
        res = sm.apply_setup_answers(self.install_root, self.data_dir, {
            "catalogue_mode": "demo"})
        self.assertEqual(res["catalogue"]["summary"]["databases"], 2)
        self.assertGreater(res["catalogue"]["summary"]["products"], 0)
        layout = sm.layout(self.data_dir)
        self.assertEqual(len(list(layout["databases"].glob("*.db"))), 2)
        with self.assertRaises(sm.SetupError):
            sm.apply_setup_answers(self.install_root, self.data_dir,
                                   {"catalogue_mode": "demo"})
        res2 = sm.apply_setup_answers(self.install_root, self.data_dir, {
            "catalogue_mode": "demo", "catalogue_overwrite": True})
        self.assertTrue(res2["catalogue"].get("backup"))
        backup_dir = Path(res2["catalogue"]["backup"])
        self.assertEqual(len(list(backup_dir.glob("*.db"))), 2)

    def test_validation_rules(self):
        bad_cloud = {"cloud": {"enabled": True, "url": "ftp://x", "token": ""}}
        errs = sm.validate_answers(sm.normalize_answers(bad_cloud))
        self.assertTrue(any("http://" in e or "https://" in e for e in errs))
        self.assertTrue(any("token" in e for e in errs))
        bad_mail = {"email": {
            "enabled": True, "smtp_host": "", "smtp_port": 99999,
            "security": "bogus", "from_addr": "", "username": "",
            "to_addrs": "", "daily_time": "25:99", "frequency": "often"}}
        errs = sm.validate_answers(sm.normalize_answers(bad_mail))
        joined = " | ".join(errs)
        self.assertIn("SMTP host", joined)
        self.assertIn("recipient", joined)
        self.assertIn("SMTP port", joined)
        self.assertIn("security", joined)
        self.assertIn("HH:MM", joined)
        self.assertIn("frequency", joined)
        bad_user = {"local_user": {"role": "owner"}}
        self.assertTrue(any("role" in e for e in sm.validate_answers(sm.normalize_answers(bad_user))))
        bad_import = {"catalogue_mode": "import", "catalogue_source_dir": ""}
        self.assertTrue(any("folder" in e for e in sm.validate_answers(sm.normalize_answers(bad_import))))
        self.assertEqual(sm.validate_answers(sm.normalize_answers({})), [])

    def test_pointer_roundtrip_and_env_override(self):
        # env GROCERYSLIM_DATA wins and never writes the real XDG pointer.
        target = self.tmp / "custom-data"
        self.assertEqual(sm.set_data_location(target), target.resolve())
        self.assertFalse((self.xdg / "groceryslim" / ".data-location").exists())
        # without GROCERYSLIM_DATA, a custom pointer is honored.
        env = {"XDG_DATA_HOME": str(self.xdg), "HOME": str(self.home)}
        default = sm.xdg_root(env)
        custom = self.tmp / "other-data"
        sm.set_data_location(custom, env=env)
        pointer = default / ".data-location"
        self.assertTrue(pointer.is_file())
        self.assertEqual(sm.resolve_data_root(env), custom.resolve())
        sm.set_data_location(default, env=env)
        self.assertFalse(pointer.exists())
        self.assertEqual(sm.resolve_data_root(env), default.resolve())


if __name__ == "__main__":
    unittest.main()
