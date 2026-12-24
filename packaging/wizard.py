#!/usr/bin/env python3
"""PySide6 first-run setup wizard for the Groceryslim desktop package.

Run by ``groceryslim-setup --wizard`` (installed at
``/usr/lib/groceryslim/wizard.py``).  All pages beyond the data folder are
optional and safe to skip; answers are applied by :mod:`setup_model` so the
same flow can run headless via ``--non-interactive --answers FILE``.

Pages: store profile → data folder → starting catalogue (fresh / demo / import
with preview + backup) → barcode scanner check → local user/role → optional
cloud sync (async health check) → optional email/report schedule (connection
test) → finish summary (optionally open the apps).
"""
from __future__ import annotations

import html
import os
import smtplib
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

from PySide6 import QtCore, QtWidgets

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import setup_model as sm  # noqa: E402

WIZARD_QSS = """
QLineEdit, QComboBox, QSpinBox, QPlainTextEdit {
    padding: 4px 6px; border: 1px solid #c9c9cf; border-radius: 6px;
    background: #ffffff; color: #1c1c1e; selection-background-color: #2f6fed;
}
QPushButton {
    padding: 6px 14px; border: 1px solid #c9c9cf; border-radius: 6px;
    background: #ffffff; color: #1c1c1e;
}
QPushButton#primary {
    background: #2f6fed; border-color: #2f6fed; color: #ffffff;
}
QPushButton#primary:disabled { background: #b9c9f4; border-color: #b9c9f4; }
QLabel#error { color: #b3261e; }
QLabel#hint { color: #5b5b62; }
QGroupBox { font-weight: 600; }
"""


# ---------------------------------------------------------------------------
# Small helpers (kept testable without exec())
# ---------------------------------------------------------------------------

class _Worker(QtCore.QThread):
    done = QtCore.Signal(object)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self._fn = fn

    def run(self):
        try:
            result = self._fn()
        except Exception as exc:  # pragma: no cover - defensive
            result = (False, f"{type(exc).__name__}: {exc}")
        self.done.emit(result)


def _is_gtin(code: str) -> bool:
    code = str(code or "").strip()
    if not code.isdigit() or not (8 <= len(code) <= 14):
        return False
    total = sum(int(ch) * (3 if i % 2 == 0 else 1)
                for i, ch in enumerate(reversed(code[:-1])))
    return (10 - total % 10) % 10 == int(code[-1])


def _default_health_checker(url: str) -> tuple[bool, str]:
    url = str(url or "").strip().rstrip("/")
    if not url.lower().startswith(("http://", "https://")):
        return False, "Enter a URL starting with http:// or https://."
    try:
        req = urllib.request.Request(url + "/api/health",
                                      headers={"User-Agent": "GroceryslimSetup/1.0"})
        with urllib.request.urlopen(req, timeout=5) as response:
            status = int(getattr(response, "status", 200))
            if 200 <= status < 300:
                return True, f"Cloud service healthy (HTTP {status})."
            return False, f"Cloud service returned HTTP {status}."
    except urllib.error.HTTPError as exc:
        return False, f"Cloud service returned HTTP {exc.code}."
    except Exception as exc:
        return False, f"Could not reach cloud service: {type(exc).__name__}: {exc}"


def _default_email_tester(mail: dict) -> tuple[bool, str]:
    host = str(mail.get("smtp_host") or "").strip()
    if not host:
        return False, "Enter an SMTP host first."
    try:
        port = int(mail.get("smtp_port") or 465)
    except (TypeError, ValueError):
        return False, "SMTP port must be a number."
    security = str(mail.get("security") or "ssl").lower()
    username = str(mail.get("username") or "").strip()
    password = str(mail.get("password") or "")
    try:
        if security == "ssl":
            server = smtplib.SMTP_SSL(host, port, timeout=10)
        else:
            server = smtplib.SMTP(host, port, timeout=10)
        try:
            if security == "starttls":
                server.starttls()
            if username and password:
                server.login(username, password)
            server.noop()
        finally:
            try:
                server.quit()
            except Exception:
                pass
        return True, "SMTP connection and login succeeded."
    except Exception as exc:
        return False, f"SMTP connection failed: {type(exc).__name__}: {exc}"


class _Page(QtWidgets.QWizardPage):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._workers: list = []

    def stop_workers(self):
        for worker in list(self._workers):
            try:
                worker.wait(3000)
            except Exception:
                pass
        self._workers.clear()


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------

class StoreProfilePage(_Page):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setTitle("Store profile")
        self.setSubTitle("Give this installation a friendly name (optional).")
        lay = QtWidgets.QFormLayout(self)
        self.store_name_edit = QtWidgets.QLineEdit()
        self.store_name_edit.setPlaceholderText("e.g. Maple Street Co-op")
        self.store_name_edit.setMaxLength(120)
        self.location_edit = QtWidgets.QLineEdit()
        self.location_edit.setPlaceholderText("optional location / notes")
        self.location_edit.setMaxLength(120)
        lay.addRow("Store name:", self.store_name_edit)
        lay.addRow("Location:", self.location_edit)
        hint = QtWidgets.QLabel(
            "Local-first: nothing is sent anywhere unless you enable cloud sync "
            "or email reports on the later optional pages.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        lay.addRow(hint)

    def answers(self) -> dict:
        return {
            "store_name": self.store_name_edit.text().strip(),
            "location": self.location_edit.text().strip(),
        }


class DataFolderPage(_Page):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setTitle("Data folder")
        self.setSubTitle("Where your aisle databases, spoilage log, configs and backups live.")
        lay = QtWidgets.QVBoxLayout(self)
        self.default_path = str(sm.resolve_data_root())
        self.path_edit = QtWidgets.QLineEdit(self.default_path)
        browse = QtWidgets.QPushButton("Browse…")
        browse.clicked.connect(self._browse)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel("Folder:"))
        row.addWidget(self.path_edit, 1)
        row.addWidget(browse)
        lay.addLayout(row)
        self.info_label = QtWidgets.QLabel()
        self.info_label.setWordWrap(True)
        lay.addWidget(self.info_label)
        hint = QtWidgets.QLabel(
            "Recommended: keep the default per-user folder. Existing database "
            "files here are kept and backed up before any change; Tk-era data in "
            "apps/ is migrated automatically with a backup.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        lay.addStretch()
        self.path_edit.textChanged.connect(self._refresh_info)
        self._refresh_info()

    def path(self) -> Path:
        return Path(self.path_edit.text().strip() or self.default_path).expanduser()

    def _browse(self):
        chosen = QtWidgets.QFileDialog.getExistingDirectory(
            self, "Choose data folder", str(self.path()))
        if chosen:
            self.path_edit.setText(chosen)

    def _refresh_info(self):
        try:
            target = self.path()
        except Exception:
            self.info_label.setText("Invalid folder path.")
            return
        paths = sm.layout(target)
        preview = sm.database_preview(paths["databases"])
        parts = [f"databases: {preview['databases']} file(s), "
                 f"{preview['products']} product row(s)"]
        parts.append("spoilage log: present" if paths["spoilage_db"].is_file() else "spoilage log: new")
        if (target / "apps").is_dir():
            parts.append("legacy Tk-era data found (will be backed up + migrated)")
        self.info_label.setText("Existing data: " + " · ".join(parts))

    def validatePage(self) -> bool:
        try:
            target = self.path()
            if target.exists() and not target.is_dir():
                self.info_label.setText("That path is a file; choose a folder.")
                return False
            sm.ensure_layout(target)
            probe = target / "logs" / ".wizard-write-test"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink()
        except OSError as exc:
            self.info_label.setText(f"Cannot write to that folder: {exc}")
            return False
        wizard = self.wizard()
        if wizard is not None:
            wizard.set_chosen_data_dir(target)
        return True

    def answers(self) -> dict:
        return {"data_dir": str(self.path())}


class CataloguePage(_Page):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setTitle("Starting catalogue")
        self.setSubTitle("Start empty, try the synthetic demo, or import an existing folder of .db files.")
        lay = QtWidgets.QVBoxLayout(self)
        self.fresh_radio = QtWidgets.QRadioButton(
            "Start fresh — empty databases folder (safe default)")
        self.fresh_radio.setChecked(True)
        self.demo_radio = QtWidgets.QRadioButton("Seed a small synthetic demo catalogue")
        self.import_radio = QtWidgets.QRadioButton("Import existing SQLite aisle databases:")
        lay.addWidget(self.fresh_radio)
        lay.addWidget(self.demo_radio)
        self.overwrite_check = QtWidgets.QCheckBox(
            "Replace existing databases with the demo (existing files are moved to backups first)")
        lay.addWidget(self.overwrite_check)

        self.import_row = QtWidgets.QHBoxLayout()
        self.source_edit = QtWidgets.QLineEdit()
        self.source_edit.setPlaceholderText("Folder containing *.db files (e.g. an old databases folder)")
        browse = QtWidgets.QPushButton("Browse…")
        browse.clicked.connect(self._browse)
        self.import_row.addWidget(self.import_radio)
        self.import_row.addWidget(self.source_edit, 1)
        self.import_row.addWidget(browse)
        lay.addLayout(self.import_row)

        opts = QtWidgets.QHBoxLayout()
        opts.addWidget(QtWidgets.QLabel("Import action:"))
        self.import_mode_combo = QtWidgets.QComboBox()
        self.import_mode_combo.addItem("Copy files (keep originals)", "copy")
        self.import_mode_combo.addItem("Move files", "move")
        opts.addWidget(self.import_mode_combo)
        self.backup_check = QtWidgets.QCheckBox("Back up any existing files first")
        self.backup_check.setChecked(True)
        opts.addWidget(self.backup_check)
        opts.addStretch()
        lay.addLayout(opts)

        self.preview_label = QtWidgets.QLabel()
        self.preview_label.setWordWrap(True)
        refresh = QtWidgets.QPushButton("Refresh preview")
        refresh.clicked.connect(self.refresh_preview)
        pv = QtWidgets.QHBoxLayout()
        pv.addWidget(refresh)
        pv.addWidget(self.preview_label, 1)
        lay.addLayout(pv)
        self.error_label = QtWidgets.QLabel()
        self.error_label.setObjectName("error")
        self.error_label.setWordWrap(True)
        lay.addWidget(self.error_label)
        hint = QtWidgets.QLabel(
            "Fresh leaves an existing folder untouched. The preview reads only file "
            "counts and product row counts; no product data is copied anywhere else.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        lay.addStretch()
        for button in (self.fresh_radio, self.demo_radio, self.import_radio):
            button.toggled.connect(self._sync_enabled)
        self.source_edit.textChanged.connect(self.refresh_preview)
        self._sync_enabled()
        self.refresh_preview()

    def _browse(self):
        chosen = QtWidgets.QFileDialog.getExistingDirectory(self, "Choose databases folder")
        if chosen:
            self.import_radio.setChecked(True)
            self.source_edit.setText(chosen)

    def _sync_enabled(self):
        imported = self.import_radio.isChecked()
        self.source_edit.setEnabled(imported)
        self.import_mode_combo.setEnabled(imported)
        self.backup_check.setEnabled(imported)
        self.overwrite_check.setEnabled(self.demo_radio.isChecked())
        if hasattr(self, "preview_label"):
            self.refresh_preview()

    def _data_root(self) -> Path:
        wizard = self.wizard()
        if wizard is not None and hasattr(wizard, "chosen_data_dir"):
            return Path(wizard.chosen_data_dir)
        return sm.resolve_data_root()

    def refresh_preview(self):
        target = self._data_root()
        existing = sm.database_preview(sm.layout(target)["databases"])
        mode = self.answers().get("catalogue_mode")
        if mode == "import":
            src_text = self.source_edit.text().strip()
            if not src_text:
                self.preview_label.setText(
                    f"Import: choose a folder. Existing target: {existing['databases']} database(s), "
                    f"{existing['products']} product row(s).")
            else:
                src = Path(src_text).expanduser()
                if not src.is_dir():
                    self.preview_label.setText(f"Import folder not found: {src}")
                else:
                    src_preview = sm.database_preview(src)
                    self.preview_label.setText(
                        f"Import: {src_preview['databases']} database(s), "
                        f"{src_preview['products']} product row(s) to import. "
                        f"Existing target: {existing['databases']} database(s).")
        elif mode == "demo":
            self.preview_label.setText(
                f"Demo will create 2 synthetic databases (and back up the existing "
                f"{existing['databases']} database(s) if replace is checked).")
        else:
            self.preview_label.setText(
                f"Fresh: keep existing folders; currently {existing['databases']} database(s), "
                f"{existing['products']} product row(s).")

    def answers(self) -> dict:
        mode = "fresh"
        if self.demo_radio.isChecked():
            mode = "demo"
        elif self.import_radio.isChecked():
            mode = "import"
        return {
            "catalogue_mode": mode,
            "catalogue_source_dir": self.source_edit.text().strip(),
            "catalogue_import_mode": self.import_mode_combo.currentData() or "copy",
            "catalogue_backup": self.backup_check.isChecked(),
            "catalogue_overwrite": self.overwrite_check.isChecked(),
        }

    def validatePage(self) -> bool:
        answers = self.answers()
        data_root = self._data_root()
        combined = sm.normalize_answers(answers)
        # Catalogue-only validation (store/cloud/email defaults are fine).
        errors = []
        if combined["catalogue_mode"] == "import":
            errors = [e for e in sm.validate_answers(combined, data_root=data_root)
                      if "import" in e or "SQLite" in e or "database" in e]
        elif combined["catalogue_mode"] == "demo":
            errors = [e for e in sm.validate_answers(combined, data_root=data_root)
                      if "databases folder" in e]
        if errors:
            self.error_label.setText("; ".join(errors))
            return False
        self.error_label.setText("")
        return True


class ScannerPage(_Page):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setTitle("Barcode scanner check")
        self.setSubTitle("Optional: scan any product code with your HID barcode reader.")
        lay = QtWidgets.QVBoxLayout(self)
        lay.addWidget(QtWidgets.QLabel("Scan a barcode now (it works like a keyboard), or type a code and press Enter:"))
        self.scan_edit = QtWidgets.QLineEdit()
        self.scan_edit.setPlaceholderText("Scan or type a barcode…")
        self.scan_edit.returnPressed.connect(self._captured)
        lay.addWidget(self.scan_edit)
        self.result_label = QtWidgets.QLabel("No scan captured yet. You can skip this page.")
        self.result_label.setWordWrap(True)
        lay.addWidget(self.result_label)
        hint = QtWidgets.QLabel(
            "A wireless HID barcode reader needs no drivers. Skipping is fine — "
            "you can test again later in the app.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        lay.addStretch()

    def _captured(self):
        code = self.scan_edit.text().strip()
        if not code:
            self.result_label.setText("No code entered yet.")
            return
        if _is_gtin(code):
            self.result_label.setText(f"Captured valid barcode: {code}")
        elif code.isdigit() and 6 <= len(code) <= 14:
            self.result_label.setText(f"Captured scanner input: {code} (check digit not GTIN-valid)")
        else:
            self.result_label.setText(f"Captured text: {code} (not a GTIN digit code)")

    def answers(self) -> dict:
        return {"scanner_test_code": self.scan_edit.text().strip()}


class UserPage(_Page):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setTitle("Local user and role")
        self.setSubTitle("Optional local identity for permissions hints (sign-in happens in the app's Workflow window).")
        lay = QtWidgets.QFormLayout(self)
        self.username_edit = QtWidgets.QLineEdit()
        self.display_edit = QtWidgets.QLineEdit()
        self.role_combo = QtWidgets.QComboBox()
        for label, value in (("Admin", "admin"), ("Manager", "manager"),
                             ("Staff", "staff"), ("Read-only", "readonly")):
            self.role_combo.addItem(label, value)
        lay.addRow("Username (optional):", self.username_edit)
        lay.addRow("Display name (optional):", self.display_edit)
        lay.addRow("Role:", self.role_combo)
        hint = QtWidgets.QLabel(
            "Leave blank to skip. This only records local hints in setup.json; "
            "shared workflow accounts are managed in the cloud Workflow window.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        lay.addRow(hint)

    def answers(self) -> dict:
        return {"local_user": {
            "username": self.username_edit.text().strip(),
            "display_name": self.display_edit.text().strip(),
            "role": self.role_combo.currentData() or "admin",
        }}


class CloudPage(_Page):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setTitle("Cloud sync (optional)")
        self.setSubTitle("Connect the desktop apps to your Groceryslim Cloudflare Worker. Off by default.")
        lay = QtWidgets.QVBoxLayout(self)
        self.enable_check = QtWidgets.QCheckBox("Enable cloud sync for these desktop apps")
        lay.addWidget(self.enable_check)
        form = QtWidgets.QFormLayout()
        self.url_edit = QtWidgets.QLineEdit()
        self.url_edit.setPlaceholderText("https://your-worker.example.invalid")
        self.token_edit = QtWidgets.QLineEdit()
        self.token_edit.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)
        self.token_edit.setPlaceholderText("SYNC_TOKEN (stored only in config/cloud-sync.json)")
        form.addRow("Worker URL:", self.url_edit)
        form.addRow("Sync token:", self.token_edit)
        lay.addLayout(form)
        row = QtWidgets.QHBoxLayout()
        self.test_btn = QtWidgets.QPushButton("Test connection")
        self.test_btn.clicked.connect(self._start_check)
        row.addWidget(self.test_btn)
        self.status_label = QtWidgets.QLabel("Not tested yet — you can leave this page skipped.")
        self.status_label.setWordWrap(True)
        row.addWidget(self.status_label, 1)
        lay.addLayout(row)
        hint = QtWidgets.QLabel(
            "Skipping or leaving this unchecked never changes an existing "
            "config/cloud-sync.json. The token is written with owner-only "
            "permissions and is never logged.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        lay.addStretch()
        self.enable_check.toggled.connect(self._sync_enabled)
        self._sync_enabled()

    def _sync_enabled(self):
        enabled = self.enable_check.isChecked()
        self.url_edit.setEnabled(enabled)
        self.token_edit.setEnabled(enabled)
        self.test_btn.setEnabled(enabled)

    def _checker(self):
        wizard = self.wizard()
        return getattr(wizard, "health_checker", None) or _default_health_checker

    def test_connection(self) -> tuple[bool, str]:
        result = self._checker()(self.url_edit.text().strip())
        ok, msg = (bool(result[0]), str(result[1])) if isinstance(result, (tuple, list)) and len(result) == 2 else (False, str(result))
        self.status_label.setText(msg)
        return ok, msg

    def _start_check(self):
        if self._worker_running():
            return
        self.test_btn.setEnabled(False)
        self.status_label.setText("Checking cloud service…")
        worker = _Worker(self.test_connection, self)
        worker.done.connect(self._check_done)
        worker.finished.connect(lambda: self._sync_enabled())
        self._workers.append(worker)
        worker.start()

    def _worker_running(self) -> bool:
        return any(w.isRunning() for w in self._workers)

    def _check_done(self, result):
        ok, msg = (bool(result[0]), str(result[1])) if isinstance(result, (tuple, list)) and len(result) == 2 else (False, str(result))
        self.status_label.setText(msg)
        try:
            self._workers = [w for w in self._workers if w.isRunning()]
        except Exception:
            pass

    def answers(self) -> dict:
        enabled = self.enable_check.isChecked()
        return {"cloud": {
            "enabled": enabled,
            "url": self.url_edit.text().strip(),
            "token": self.token_edit.text().strip(),
        }}


class EmailPage(_Page):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setTitle("Email reports (optional)")
        self.setSubTitle("Schedule the daily expiring-items email. Off by default.")
        lay = QtWidgets.QVBoxLayout(self)
        self.enable_check = QtWidgets.QCheckBox("Enable email reports (SMTP)")
        lay.addWidget(self.enable_check)
        form = QtWidgets.QFormLayout()
        self.host_edit = QtWidgets.QLineEdit()
        self.host_edit.setPlaceholderText("smtp.example.invalid")
        self.port_spin = QtWidgets.QSpinBox()
        self.port_spin.setRange(1, 65535)
        self.port_spin.setValue(465)
        self.security_combo = QtWidgets.QComboBox()
        for label, value in (("SSL", "ssl"), ("STARTTLS", "starttls"), ("None", "none")):
            self.security_combo.addItem(label, value)
        self.username_edit = QtWidgets.QLineEdit()
        self.password_edit = QtWidgets.QLineEdit()
        self.password_edit.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)
        self.from_edit = QtWidgets.QLineEdit()
        self.from_edit.setPlaceholderText("sender@example.invalid")
        self.to_edit = QtWidgets.QLineEdit()
        self.to_edit.setPlaceholderText("recipient@example.invalid, …")
        self.time_edit = QtWidgets.QLineEdit("07:00")
        self.time_edit.setMaximumWidth(80)
        self.frequency_combo = QtWidgets.QComboBox()
        for label, value in (("2× a day", "twice_daily"), ("1× a day", "daily"),
                             ("1× every 3 days", "every_3_days"), ("1× a week", "weekly")):
            self.frequency_combo.addItem(label, value)
        self.daily_auto_check = QtWidgets.QCheckBox("Send automatically on the saved schedule")
        self.daily_auto_check.setChecked(True)
        form.addRow("SMTP host:", self.host_edit)
        form.addRow("Port:", self.port_spin)
        form.addRow("Security:", self.security_combo)
        form.addRow("Username:", self.username_edit)
        form.addRow("Password:", self.password_edit)
        form.addRow("From address:", self.from_edit)
        form.addRow("Recipients:", self.to_edit)
        form.addRow("Send time (24h):", self.time_edit)
        form.addRow("Frequency:", self.frequency_combo)
        form.addRow("", self.daily_auto_check)
        lay.addLayout(form)
        row = QtWidgets.QHBoxLayout()
        self.test_btn = QtWidgets.QPushButton("Test connection")
        self.test_btn.clicked.connect(self._start_check)
        row.addWidget(self.test_btn)
        self.status_label = QtWidgets.QLabel("Not tested yet — skip this page to configure later.")
        self.status_label.setWordWrap(True)
        row.addWidget(self.status_label, 1)
        lay.addLayout(row)
        hint = QtWidgets.QLabel(
            "Skipping or leaving this unchecked never overwrites an existing "
            "config/spoilage-mail.json (passwords stay untouched). The password "
            "is written owner-only when you enable email reports.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)
        lay.addStretch()
        self.enable_check.toggled.connect(self._sync_enabled)
        self._sync_enabled()

    def _sync_enabled(self):
        enabled = self.enable_check.isChecked()
        for widget in (self.host_edit, self.port_spin, self.security_combo,
                       self.username_edit, self.password_edit, self.from_edit,
                       self.to_edit, self.time_edit, self.frequency_combo,
                       self.daily_auto_check, self.test_btn):
            widget.setEnabled(enabled)

    def _tester(self):
        wizard = self.wizard()
        return getattr(wizard, "email_tester", None) or _default_email_tester

    def test_connection(self) -> tuple[bool, str]:
        result = self._tester()(self.answers()["email"])
        ok, msg = (bool(result[0]), str(result[1])) if isinstance(result, (tuple, list)) and len(result) == 2 else (False, str(result))
        self.status_label.setText(msg)
        return ok, msg

    def _start_check(self):
        if self._worker_running():
            return
        self.test_btn.setEnabled(False)
        self.status_label.setText("Testing SMTP connection…")
        worker = _Worker(self.test_connection, self)
        worker.done.connect(self._check_done)
        worker.finished.connect(lambda: self._sync_enabled())
        self._workers.append(worker)
        worker.start()

    def _worker_running(self) -> bool:
        return any(w.isRunning() for w in self._workers)

    def _check_done(self, result):
        ok, msg = (bool(result[0]), str(result[1])) if isinstance(result, (tuple, list)) and len(result) == 2 else (False, str(result))
        self.status_label.setText(msg)
        try:
            self._workers = [w for w in self._workers if w.isRunning()]
        except Exception:
            pass

    def answers(self) -> dict:
        enabled = self.enable_check.isChecked()
        return {"email": {
            "enabled": enabled,
            "smtp_host": self.host_edit.text().strip(),
            "smtp_port": self.port_spin.value(),
            "security": self.security_combo.currentData() or "ssl",
            "username": self.username_edit.text().strip(),
            "password": self.password_edit.text(),
            "from_addr": self.from_edit.text().strip(),
            "to_addrs": self.to_edit.text().strip(),
            "daily_time": self.time_edit.text().strip(),
            "frequency": self.frequency_combo.currentData() or "daily",
            "daily_auto": self.daily_auto_check.isChecked(),
        }}


class FinishPage(_Page):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setTitle("Finish")
        self.setSubTitle("Review your setup and finish. You can re-run this wizard any time via groceryslim-setup --wizard.")
        lay = QtWidgets.QVBoxLayout(self)
        self.summary_label = QtWidgets.QLabel()
        self.summary_label.setWordWrap(True)
        self.summary_label.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        lay.addWidget(self.summary_label)
        self.open_inventory_check = QtWidgets.QCheckBox("Open Barcode Inventory after finishing")
        self.open_inventory_check.setChecked(True)
        self.open_spoilage_check = QtWidgets.QCheckBox("Open Spoilage Tracker after finishing")
        lay.addWidget(self.open_inventory_check)
        lay.addWidget(self.open_spoilage_check)
        hint = QtWidgets.QLabel(
            "A backup copy of any previous setup config is kept under backups/. "
            "Your databases and settings stay in the data folder across upgrades and uninstall.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        lay.addWidget(hint)

    def initializePage(self):
        self.refresh_summary()

    def refresh_summary(self):
        wizard = self.wizard()
        if wizard is None:
            self.summary_label.setText("No setup wizard available.")
            return
        answers = wizard.collect_answers()
        data_root = Path(wizard.chosen_data_dir)
        paths = sm.layout(data_root)
        preview = sm.database_preview(paths["databases"])
        cat = answers.get("catalogue_mode")
        cloud = "enabled" if (answers.get("cloud") or {}).get("enabled") else "skipped/off"
        email = "enabled" if (answers.get("email") or {}).get("enabled") else "skipped/off"
        store = html.escape(answers.get("store_name") or "(unnamed store)")
        lines = [
            f"<b>Store:</b> {store}",
            f"<b>Data folder:</b> {html.escape(str(data_root))}",
            f"<b>Catalogue:</b> {html.escape(str(cat))} ({preview['databases']} database(s), "
            f"{preview['products']} product row(s))",
            f"<b>Cloud sync:</b> {cloud}",
            f"<b>Email reports:</b> {email}",
            f"<b>Config file:</b> {html.escape(str(paths['setup_config']))}",
        ]
        self.summary_label.setText("<br>".join(lines))

    def answers(self) -> dict:
        return {
            "open_inventory": bool(self.open_inventory_check.isChecked()),
            "open_spoilage": bool(self.open_spoilage_check.isChecked()),
        }


# ---------------------------------------------------------------------------
# Wizard
# ---------------------------------------------------------------------------

class SetupWizard(QtWidgets.QWizard):
    def __init__(self, install_root=None, data_root=None, health_checker=None,
                 email_tester=None, open_callback=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Groceryslim setup")
        self.resize(820, 620)
        self.setWizardStyle(QtWidgets.QWizard.WizardStyle.ModernStyle)
        self.setOption(QtWidgets.QWizard.WizardOption.NoBackButtonOnStartPage, True)
        self.setOption(QtWidgets.QWizard.WizardOption.HaveHelpButton, False)
        self.setStyleSheet(WIZARD_QSS)

        self.install_root_ = Path(install_root) if install_root else sm.install_root()
        resolved = Path(data_root) if data_root else sm.resolve_data_root()
        self.default_data_dir = sm.resolve_data_root()
        self.chosen_data_dir = resolved
        self.health_checker = health_checker or _default_health_checker
        self.email_tester = email_tester or _default_email_tester
        self.open_callback = open_callback
        self.result = None

        self.store_page = StoreProfilePage(self)
        self.data_page = DataFolderPage(self)
        self.catalogue_page = CataloguePage(self)
        self.scanner_page = ScannerPage(self)
        self.user_page = UserPage(self)
        self.cloud_page = CloudPage(self)
        self.email_page = EmailPage(self)
        self.finish_page = FinishPage(self)
        self.data_page.path_edit.setText(str(resolved))
        for page in (self.store_page, self.data_page, self.catalogue_page,
                     self.scanner_page, self.user_page, self.cloud_page,
                     self.email_page, self.finish_page):
            self.addPage(page)

    def set_chosen_data_dir(self, target):
        self.chosen_data_dir = Path(target).expanduser()
        self.catalogue_page.refresh_preview()

    def collect_answers(self) -> dict:
        merged: dict = {}
        for page in (self.store_page, self.data_page, self.catalogue_page,
                     self.scanner_page, self.user_page, self.cloud_page,
                     self.email_page, self.finish_page):
            try:
                merged.update(page.answers())
            except Exception:
                continue
        return merged

    def apply_setup(self) -> dict:
        answers = self.collect_answers()
        target = self.chosen_data_dir
        errors = sm.validate_answers(sm.normalize_answers(answers), install_root=self.install_root_,
                                     data_root=target)
        if errors:
            raise sm.SetupError("; ".join(errors))
        result = sm.apply_setup_answers(self.install_root_, target, answers)
        sm.set_data_location(target)
        self.result = result
        self.finish_page.refresh_summary()
        return result

    def accept(self):
        try:
            self.apply_setup()
        except sm.SetupError as exc:
            QtWidgets.QMessageBox.warning(self, "Setup problem", str(exc))
            return
        super().accept()

    def stop_workers(self):
        for page in (self.cloud_page, self.email_page):
            page.stop_workers()

    def closeEvent(self, event):
        self.stop_workers()
        super().closeEvent(event)

    def done(self, result):
        self.stop_workers()
        super().done(result)


def _open_app(app: str, env=None):
    env = os.environ.copy() if env is None else env
    launcher = HERE / "launcher.py"
    subprocess.Popen([sys.executable, str(launcher), "run", app],
                     env=env, start_new_session=True,
                     stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL)


def run_wizard(install_root=None, data_root=None, app=None, health_checker=None,
               email_tester=None, open_callback=None) -> int:
    app = app or QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    wizard = SetupWizard(install_root=install_root, data_root=data_root,
                         health_checker=health_checker, email_tester=email_tester,
                         open_callback=open_callback)
    code = wizard.exec()
    accepted = code == QtWidgets.QDialog.DialogCode.Accepted
    if accepted and wizard.result:
        opener = open_callback or _open_app
        if wizard.finish_page.open_inventory_check.isChecked():
            try:
                opener("inventory")
            except Exception:
                pass
        if wizard.finish_page.open_spoilage_check.isChecked():
            try:
                opener("spoilage")
            except Exception:
                pass
    return 0 if accepted else 1


if __name__ == "__main__":
    sys.exit(run_wizard())
