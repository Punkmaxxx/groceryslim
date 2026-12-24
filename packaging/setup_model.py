#!/usr/bin/env python3
"""Headless setup logic for the Groceryslim desktop package.

Shared by the launcher CLI (``groceryslim-setup``) and the PySide6 first-run
wizard.  Everything here is standard-library only so it can run without
PySide6, is easy to test headlessly, and never prints or stores secrets in
logs/summaries.

Data layout (per-user, survives package upgrades/uninstall)::

    <data root>/                 $GROCERYSLIM_DATA or $XDG_DATA_HOME/groceryslim
                               or ~/.local/share/groceryslim
    ├── .version                  last deployed package version
    ├── .data-location            optional pointer to a custom data folder
    ├── databases/                aisle SQLite files + categories.json
    ├── data/                     spoilage.db (Spoilage Tracker store)
    ├── config/                   cloud-sync.json, spoilage-mail.json,
    │                             spoilage-sync.json, workflow-session.json,
    │                             setup.json
    ├── backups/                  pre-migration / pre-import / setup backups
    └── logs/                     optional support logs

App code is read-only under the install tree (``/opt/groceryslim/apps``); the
launcher passes the writable paths to the apps through environment overrides
(``BARCODE_DB_DIR``, ``SPOILAGE_STORE``, ``SPOILAGE_REFERENCE_DIR``,
``SPOILAGE_MAIL_CONFIG``, ``SPOILAGE_SYNC_CONFIG``, ``SPOILAGE_CLOUD_CONFIG``,
``BARCODE_SYNC_CONFIG`` and ``WORKFLOW_SESSION_PATH``).
"""
from __future__ import annotations

import datetime as _dt
import importlib.util
import json
import os
import re
import shutil
import sqlite3
import sys
from pathlib import Path

PACKAGE_NAME = "groceryslim"
SETUP_VERSION = 1
APP_NAMES = ("barcode-inventory", "spoilage-tracker")
FREQUENCIES = ("twice_daily", "daily", "every_3_days", "weekly")
ROLES = ("admin", "manager", "staff", "readonly")
SECURITY_MODES = ("ssl", "starttls", "none")


class SetupError(RuntimeError):
    """User-facing setup validation / apply error."""


# ---------------------------------------------------------------------------
# Data root + pointer helpers
# ---------------------------------------------------------------------------

def install_root(env=None) -> Path:
    env = os.environ if env is None else env
    raw = env.get("GROCERYSLIM_APP_SRC")
    if raw and str(raw).strip():
        return Path(raw).expanduser().resolve()
    return Path("/opt") / PACKAGE_NAME


def package_version(root: Path | None = None) -> str:
    root = root or install_root()
    try:
        return (root / "VERSION").read_text(encoding="utf-8").strip() or "unknown"
    except OSError:
        return "unknown"


def xdg_root(env=None) -> Path:
    """Default per-user data root without consulting a custom pointer."""
    env = os.environ if env is None else env
    base = env.get("XDG_DATA_HOME")
    if base and str(base).strip():
        return Path(base).expanduser() / PACKAGE_NAME
    return Path.home() / ".local" / "share" / PACKAGE_NAME


def pointer_path(env=None) -> Path:
    return xdg_root(env) / ".data-location"


def resolve_data_root(env=None) -> Path:
    """Resolve the active writable data root: env -> pointer -> XDG default."""
    env = os.environ if env is None else env
    raw = env.get("GROCERYSLIM_DATA")
    if raw and str(raw).strip():
        return Path(raw).expanduser().resolve()
    default = xdg_root(env)
    pointer = default / ".data-location"
    try:
        if pointer.is_file():
            target = pointer.read_text(encoding="utf-8").strip()
            if target:
                return Path(target).expanduser().resolve()
    except OSError:
        pass
    return default


def set_data_location(target, env=None) -> Path:
    """Persist a custom data folder pointer (no-op when GROCERYSLIM_DATA set)."""
    env = os.environ if env is None else env
    target = Path(target).expanduser().resolve()
    if env.get("GROCERYSLIM_DATA") and str(env.get("GROCERYSLIM_DATA")).strip():
        # Environment override always wins; never write a pointer to the real
        # home folder during tests/automation that use GROCERYSLIM_DATA.
        return target
    default = xdg_root(env).expanduser().resolve()
    pointer = default / ".data-location"
    if target == default:
        try:
            pointer.unlink()
        except FileNotFoundError:
            pass
        return target
    default.mkdir(parents=True, exist_ok=True)
    tmp = pointer.with_suffix(".tmp")
    tmp.write_text(str(target) + "\n", encoding="utf-8")
    os.chmod(tmp, 0o600)
    os.replace(tmp, pointer)
    return target


def layout(data_root) -> dict[str, Path]:
    root = Path(data_root).expanduser()
    config = root / "config"
    data = root / "data"
    backups = root / "backups"
    return {
        "root": root,
        "databases": root / "databases",
        "config": config,
        "data": data,
        "backups": backups,
        "logs": root / "logs",
        "spoilage_db": data / "spoilage.db",
        "cloud_sync": config / "cloud-sync.json",
        "spoilage_mail": config / "spoilage-mail.json",
        "spoilage_sync": config / "spoilage-sync.json",
        "workflow_session": config / "workflow-session.json",
        "setup_config": config / "setup.json",
    }


def ensure_layout(data_root) -> dict[str, Path]:
    paths = layout(data_root)
    for key in ("root", "databases", "config", "data", "backups", "logs"):
        paths[key].mkdir(parents=True, exist_ok=True)
    return paths


def _now_stamp(now=None) -> str:
    moment = now or _dt.datetime.now()
    if isinstance(moment, str):
        return moment
    return moment.strftime("%Y%m%d-%H%M%S")


def _now_iso(now=None) -> str:
    moment = now or _dt.datetime.now()
    if isinstance(moment, str):
        return moment
    return moment.isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# File helpers / safe copies
# ---------------------------------------------------------------------------

def atomic_write_json(path, data, mode: int = 0o600) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    try:
        os.chmod(tmp, mode)
    except OSError:
        pass
    os.replace(tmp, path)
    return path


def read_json(path) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return {}
    return data if isinstance(data, dict) else {}


def _copy_file(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    try:
        os.chmod(dst, 0o600)
    except OSError:
        pass


def _copy_tree(src: Path, dst: Path) -> int:
    count = 0
    for item in sorted(src.rglob("*")):
        rel = item.relative_to(src)
        target = dst / rel
        if item.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(item, target)
        count += 1
    return count


def backup_data_files(data_root, label: str, extra=None) -> Path | None:
    """Copy current user data files into ``backups/<label>/`` (best effort)."""
    paths = layout(data_root)
    backup_root = paths["backups"] / label
    copied = 0
    for key in ("databases", "data"):
        src = paths[key]
        if src.is_dir():
            target = backup_root / key
            copied += _copy_tree(src, target)
    for key in ("cloud_sync", "spoilage_mail", "spoilage_sync", "workflow_session",
                "setup_config"):
        src = paths[key]
        if src.is_file():
            _copy_file(src, backup_root / "config" / src.name)
            copied += 1
    for src in extra or []:
        src = Path(src)
        if src.is_file():
            _copy_file(src, backup_root / "extra" / src.name)
            copied += 1
    return backup_root if copied else None


# ---------------------------------------------------------------------------
# Legacy data migration (Tk-era layout: <data>/apps/<app>/...)
# ---------------------------------------------------------------------------

def _legacy_marker(data_root) -> Path:
    return Path(data_root) / ".legacy-migration.json"


def migrate_legacy(data_root, version: str = "unknown", now=None) -> dict:
    """Copy Tk-era user data from ``<data>/apps/<app>/`` into the new layout.

    Code files are never copied or deleted. User databases/configs/backups are
    first snapshotted under ``backups/legacy-<version>-<stamp>/`` and then copied
    into the new folders without overwriting files that already exist there.
    Runs once (marker recorded); legacy code folder is left untouched.
    """
    paths = ensure_layout(data_root)
    root = paths["root"]
    legacy = root / "apps"
    marker = _legacy_marker(root)
    if marker.is_file():
        return {"migrated": False, "reason": "already migrated", "backup": ""}
    if not legacy.is_dir():
        return {"migrated": False, "reason": "no legacy data", "backup": ""}

    leg_inv = legacy / "barcode-inventory"
    leg_spo = legacy / "spoilage-tracker"
    stamp = _now_stamp(now)
    backup = paths["backups"] / f"legacy-{version}-{stamp}"
    sources: dict[Path, Path] = {}
    db_sources = []
    legacy_dbs = leg_inv / "databases"
    if legacy_dbs.is_dir():
        for item in sorted(legacy_dbs.glob("*.db")):
            sources[item] = paths["databases"] / item.name
            db_sources.append(item)
        cats = legacy_dbs / "categories.json"
        if cats.is_file():
            sources[cats] = paths["databases"] / "categories.json"

    def _first(*candidates):
        for cand in candidates:
            if cand.is_file():
                return cand
        return None

    cloud = _first(leg_inv / "cloud-sync.json", leg_spo / "cloud-sync.json")
    if cloud is not None:
        sources[cloud] = paths["config"] / "cloud-sync.json"
    mail = _first(leg_spo / "spoilage-mail.json", leg_inv / "spoilage-mail.json")
    if mail is not None:
        sources[mail] = paths["config"] / "spoilage-mail.json"
    sync = _first(leg_spo / "spoilage-sync.json", leg_inv / "spoilage-sync.json")
    if sync is not None:
        sources[sync] = paths["config"] / "spoilage-sync.json"
    wf_inv = leg_inv / "workflow-session.json"
    wf_spo = leg_spo / "workflow-session.json"
    wf = None
    if wf_inv.is_file() and wf_spo.is_file():
        wf = wf_inv if wf_inv.stat().st_mtime >= wf_spo.stat().st_mtime else wf_spo
    else:
        wf = _first(wf_inv, wf_spo)
    if wf is not None:
        sources[wf] = paths["config"] / "workflow-session.json"
    spo_db = leg_spo / "spoilage.db"
    if spo_db.is_file():
        sources[spo_db] = paths["spoilage_db"]
        for suffix in ("-wal", "-shm"):
            side = Path(str(spo_db) + suffix)
            if side.is_file():
                sources[side] = Path(str(paths["spoilage_db"]) + suffix)

    copied = 0
    skipped = 0
    backup_copied = 0
    for src, dst in sources.items():
        try:
            _copy_file(src, backup / src.relative_to(legacy))
            backup_copied += 1
        except OSError:
            pass
        if dst.exists():
            skipped += 1
            continue
        try:
            _copy_file(src, dst)
            copied += 1
        except OSError:
            skipped += 1
    # Preserve any legacy per-app backups alongside the new backups folder.
    for app_dir in (leg_inv, leg_spo):
        old_backups = app_dir / "backups"
        if old_backups.is_dir():
            target = paths["backups"] / f"legacy-{app_dir.name}"
            if not target.exists():
                backup_copied += _copy_tree(old_backups, target)

    summary = {
        "migrated": True,
        "legacy_root": str(legacy),
        "backup": str(backup) if backup_copied else "",
        "copied": copied,
        "skipped_existing": skipped,
        "databases": len(db_sources),
    }
    atomic_write_json(marker, {
        "migrated_at": _now_iso(now),
        "version": version,
        "backup": summary["backup"],
        "copied": copied,
        "skipped_existing": skipped,
    }, mode=0o600)
    return summary


# ---------------------------------------------------------------------------
# Catalogue inspection / import / demo seeding
# ---------------------------------------------------------------------------

def database_preview(databases_dir) -> dict:
    """Return counts only (database files, products rows, categories)."""
    folder = Path(databases_dir)
    dbs = sorted(folder.glob("*.db")) if folder.is_dir() else []
    products = 0
    readable = 0
    for db in dbs:
        n = None
        try:
            con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=3.0)
            try:
                row = con.execute(
                    "SELECT COUNT(*) FROM sqlite_master WHERE type='table' "
                    "AND name='products'").fetchone()
                if row and row[0]:
                    n = int(con.execute("SELECT COUNT(*) FROM products").fetchone()[0])
                    readable += 1
            finally:
                con.close()
        except (sqlite3.Error, OSError, ValueError):
            n = None
        if n:
            products += n
    categories = 0
    cats = folder / "categories.json"
    if cats.is_file():
        try:
            data = json.loads(cats.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data = data.get("categories")
            if isinstance(data, list):
                categories = len(data)
        except (OSError, ValueError, TypeError):
            categories = 0
    return {"databases": len(dbs), "readable_databases": readable,
            "products": products, "categories": categories}


def import_databases(source_dir, data_root, mode: str = "copy",
                     backup: bool = True, now=None) -> dict:
    source = Path(source_dir).expanduser().resolve()
    if not source.is_dir():
        raise SetupError(f"Import folder not found: {source}")
    mode = str(mode or "copy").strip().lower()
    if mode not in ("copy", "move"):
        raise SetupError("Import mode must be 'copy' or 'move'.")
    dbs = sorted(source.glob("*.db"))
    cats = source / "categories.json"
    if not dbs and not cats.is_file():
        raise SetupError(
            f"No SQLite database files (*.db) found in {source}. "
            "Pick the folder that contains the aisle .db files.")
    paths = ensure_layout(data_root)
    target_dir = paths["databases"]
    if source == target_dir.resolve():
        preview = database_preview(target_dir)
        return {"mode": mode, "source": str(source), "copied": [],
                "backup": "", "summary": preview}
    backup_path = ""
    if backup:
        existing = backup_data_files(data_root, f"setup-import-{_now_stamp(now)}")
        backup_path = str(existing) if existing else ""
    copied = []
    files = list(dbs) + ([cats] if cats.is_file() else [])
    for item in files:
        dst = target_dir / item.name
        dst.parent.mkdir(parents=True, exist_ok=True)
        if mode == "move":
            shutil.move(str(item), str(dst))
        else:
            shutil.copy2(item, dst)
        copied.append(item.name)
    preview = database_preview(target_dir)
    return {"mode": mode, "source": str(source), "copied": copied,
            "backup": backup_path, "summary": preview}


def _load_inventory_db_module(install_root: Path):
    mod_path = Path(install_root) / "apps" / "barcode-inventory" / "inventory_db.py"
    if not mod_path.is_file():
        raise SetupError(f"Barcode Inventory data module not found at {mod_path}")
    spec = importlib.util.spec_from_file_location("_groceryslim_inventory_db", mod_path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _valid_gtin13(seed: int) -> str:
    body = "999" + f"{seed:09d}"
    total = sum(int(ch) * (3 if i % 2 == 0 else 1)
                for i, ch in enumerate(reversed(body)))
    check = (10 - total % 10) % 10
    return body + str(check)


def seed_demo_databases(install_root, data_root, overwrite: bool = False,
                        now=None) -> dict:
    paths = ensure_layout(data_root)
    target = paths["databases"]
    existing = sorted(target.glob("*.db"))
    backup_path = ""
    if existing:
        if not overwrite:
            raise SetupError(
                "The databases folder already contains .db files. "
                "Choose Fresh/Import or enable demo overwrite (existing files "
                "are moved to backups first).")
        backup = paths["backups"] / f"demo-pre-{_now_stamp(now)}"
        backup.mkdir(parents=True, exist_ok=True)
        for item in existing:
            shutil.move(str(item), str(backup / item.name))
        if (target / "categories.json").is_file():
            shutil.move(str(target / "categories.json"),
                        str(backup / "categories.json"))
        backup_path = str(backup)
    idb = _load_inventory_db_module(Path(install_root))
    registry = idb.DatabaseRegistry(base_dir=target)
    demo = registry.open("Default")
    try:
        demo.record_scan(_valid_gtin13(1), {
            "title": "Demo Sparkling Water 1 L", "brand": "Demo Brand",
            "vendor": "Demo Vendor", "category": "Beverages", "size": "1 L",
            "srp": 1.49, "cost": 0.75, "lookup_status": "found",
        }, ["demo"], 3)
        demo.record_scan(_valid_gtin13(2), {"lookup_status": "not_found"}, [], 1)
    finally:
        demo.close()
    aisle = registry.open("Demo Aisle")
    try:
        aisle.record_scan(_valid_gtin13(3), {
            "title": "Demo Oat Crackers", "brand": "Demo Brand",
            "vendor": "Demo Vendor", "category": "Crackers", "size": "8 oz",
            "srp": 3.99, "cost": 2.10, "lookup_status": "found",
        }, ["demo"], 2)
    finally:
        aisle.close()
    registry.set_order(["Default", "Demo Aisle"])
    return {"mode": "demo", "backup": backup_path,
            "summary": database_preview(target)}


# ---------------------------------------------------------------------------
# Answers schema / validation / apply
# ---------------------------------------------------------------------------

def default_answers() -> dict:
    return {
        "store_name": "",
        "location": "",
        "catalogue_mode": "fresh",
        "catalogue_source_dir": "",
        "catalogue_import_mode": "copy",
        "catalogue_backup": True,
        "catalogue_overwrite": False,
        "scanner_test_code": "",
        "local_user": {"username": "", "display_name": "", "role": "admin"},
        "cloud": {"enabled": False, "url": "", "token": ""},
        "email": {
            "enabled": False, "smtp_host": "", "smtp_port": 465,
            "security": "ssl", "username": "", "password": "",
            "from_addr": "", "to_addrs": "", "daily_time": "07:00",
            "frequency": "daily", "daily_auto": True,
            "subject_prefix": "Spoilage report",
        },
    }


def _as_bool(value, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    if text in ("1", "true", "yes", "y", "on"):
        return True
    if text in ("0", "false", "no", "n", "off", ""):
        return False
    return default


def normalize_answers(raw: dict | None) -> dict:
    base = default_answers()
    if not isinstance(raw, dict):
        return base
    for key in ("store_name", "location", "catalogue_mode", "catalogue_source_dir",
                "catalogue_import_mode", "scanner_test_code"):
        if key in raw and raw[key] is not None:
            base[key] = str(raw[key]).strip()
    base["catalogue_mode"] = base["catalogue_mode"].lower() or "fresh"
    base["catalogue_import_mode"] = base["catalogue_import_mode"].lower() or "copy"
    base["catalogue_backup"] = _as_bool(raw.get("catalogue_backup"), True)
    base["catalogue_overwrite"] = _as_bool(raw.get("catalogue_overwrite"), False)
    user = raw.get("local_user") if isinstance(raw.get("local_user"), dict) else {}
    base["local_user"] = {
        "username": str(user.get("username") or "").strip(),
        "display_name": str(user.get("display_name") or "").strip(),
        "role": str(user.get("role") or "admin").strip().lower() or "admin",
    }
    cloud = raw.get("cloud") if isinstance(raw.get("cloud"), dict) else {}
    base["cloud"] = {
        "enabled": _as_bool(cloud.get("enabled"), False),
        "url": str(cloud.get("url") or "").strip(),
        "token": str(cloud.get("token") or "").strip(),
    }
    mail = raw.get("email") if isinstance(raw.get("email"), dict) else {}
    to_addrs = mail.get("to_addrs", [])
    if isinstance(to_addrs, (list, tuple)):
        to_addrs = ", ".join(str(x).strip() for x in to_addrs if str(x).strip())
    base["email"] = {
        "enabled": _as_bool(mail.get("enabled"), False),
        "smtp_host": str(mail.get("smtp_host") or "").strip(),
        "smtp_port": mail.get("smtp_port", 465),
        "security": str(mail.get("security") or "ssl").strip().lower() or "ssl",
        "username": str(mail.get("username") or "").strip(),
        "password": str(mail.get("password") or ""),
        "from_addr": str(mail.get("from_addr") or "").strip(),
        "to_addrs": str(to_addrs).strip(),
        "daily_time": str(mail.get("daily_time") or "07:00").strip() or "07:00",
        "frequency": str(mail.get("frequency") or "daily").strip().lower() or "daily",
        "daily_auto": _as_bool(mail.get("daily_auto"), True),
        "subject_prefix": str(mail.get("subject_prefix") or "Spoilage report").strip()
                          or "Spoilage report",
    }
    return base


def _split_emails(raw) -> list[str]:
    if isinstance(raw, (list, tuple)):
        items = raw
    else:
        items = re.split(r"[,;\s]+", str(raw or ""))
    return [str(e).strip() for e in items if str(e).strip()]


def validate_answers(answers: dict, install_root=None, data_root=None) -> list[str]:
    out: list[str] = []
    if len(answers.get("store_name", "")) > 120:
        out.append("store name is too long (max 120 characters)")
    if len(answers.get("location", "")) > 120:
        out.append("location is too long (max 120 characters)")
    mode = answers.get("catalogue_mode") or "fresh"
    if mode not in ("fresh", "demo", "import"):
        out.append("catalogue mode must be fresh, demo or import")
    if mode == "import":
        src = Path(answers.get("catalogue_source_dir") or "").expanduser()
        if not answers.get("catalogue_source_dir"):
            out.append("choose the folder with the existing .db files")
        elif not src.is_dir():
            out.append(f"import folder not found: {src}")
        elif not sorted(src.glob("*.db")) and not (src / "categories.json").is_file():
            out.append(f"no SQLite database files (*.db) found in {src}")
        if answers.get("catalogue_import_mode") not in ("copy", "move"):
            out.append("import mode must be copy or move")
    if mode == "demo" and data_root is not None:
        target = layout(data_root)["databases"]
        if list(target.glob("*.db")) and not answers.get("catalogue_overwrite"):
            out.append("databases folder already contains .db files; enable overwrite "
                       "(existing files are backed up) or choose import/fresh")
    user = answers.get("local_user") or {}
    if user.get("role") and user.get("role") not in ROLES:
        out.append("user role must be admin, manager, staff or readonly")
    cloud = answers.get("cloud") or {}
    if cloud.get("enabled"):
        url = cloud.get("url", "")
        if not re.match(r"^https?://", url):
            out.append("cloud sync URL must start with http:// or https://")
        if not cloud.get("token"):
            out.append("cloud sync token is required when cloud sync is enabled")
    mail = answers.get("email") or {}
    if mail.get("enabled"):
        if not mail.get("smtp_host"):
            out.append("SMTP host is required when email reports are enabled")
        if not (mail.get("from_addr") or mail.get("username")):
            out.append("sender address or SMTP username is required for email reports")
        if not _split_emails(mail.get("to_addrs")):
            out.append("at least one email recipient is required")
        try:
            port = int(mail.get("smtp_port"))
            if not (1 <= port <= 65535):
                raise ValueError
        except (TypeError, ValueError):
            out.append("SMTP port must be a number between 1 and 65535")
        if mail.get("security") not in SECURITY_MODES:
            out.append("email security must be ssl, starttls or none")
        if not re.match(r"^([01]?\d|2[0-3]):[0-5]\d$", mail.get("daily_time", "")):
            out.append("daily email time must be HH:MM (24-hour)")
        if mail.get("frequency") not in FREQUENCIES:
            out.append("email frequency must be twice_daily, daily, every_3_days or weekly")
    return out


def apply_setup_answers(install_root, data_root, raw_answers: dict | None = None,
                        now=None, migrate: bool = True) -> dict:
    """Validate + apply first-run answers; safe to call headlessly."""
    install_root = Path(install_root).expanduser()
    data_root = Path(data_root).expanduser()
    version = package_version(install_root)
    paths = ensure_layout(data_root)
    migrated = migrate_legacy(data_root, version=version, now=now) if migrate else {
        "migrated": False, "reason": "skipped", "backup": ""}
    answers = normalize_answers(raw_answers)
    errors = validate_answers(answers, install_root=install_root, data_root=data_root)
    if errors:
        raise SetupError("; ".join(errors))

    # Back up the previous setup.json (if any) before rewriting it.
    prev_setup = paths["setup_config"]
    if prev_setup.is_file():
        try:
            _copy_file(prev_setup, paths["backups"] / f"setup-{_now_stamp(now)}.json")
        except OSError:
            pass

    summary = database_preview(paths["databases"])
    catalogue_info: dict = {"mode": answers["catalogue_mode"], "summary": summary}
    mode = answers["catalogue_mode"]
    if mode == "demo":
        res = seed_demo_databases(install_root, data_root,
                                  overwrite=answers["catalogue_overwrite"], now=now)
        catalogue_info["summary"] = res["summary"]
        catalogue_info["backup"] = res.get("backup", "")
    elif mode == "import":
        res = import_databases(answers["catalogue_source_dir"], data_root,
                               mode=answers["catalogue_import_mode"],
                               backup=answers["catalogue_backup"], now=now)
        catalogue_info["summary"] = res["summary"]
        catalogue_info["backup"] = res.get("backup", "")
        catalogue_info["source"] = res.get("source", "")
        catalogue_info["import_mode"] = res.get("mode", "copy")
    else:
        # Fresh: create folders and leave any existing files untouched; never wipe.
        catalogue_info["summary"] = database_preview(paths["databases"])

    cloud_info = {"enabled": False, "configured": False}
    cloud_cfg = answers.get("cloud") or {}
    if cloud_cfg.get("enabled"):
        existing = read_json(paths["cloud_sync"])
        existing["url"] = cloud_cfg.get("url", "").rstrip("/")
        existing["token"] = cloud_cfg.get("token", "")
        user = answers.get("local_user") or {}
        if user.get("display_name") or user.get("username"):
            existing.setdefault("operator",
                                user.get("display_name") or user.get("username"))
        if answers.get("store_name"):
            existing.setdefault("device", answers["store_name"])
        atomic_write_json(paths["cloud_sync"], existing, mode=0o600)
        cloud_info = {"enabled": True, "configured": True}

    email_info = {"enabled": False, "configured": False}
    mail_cfg = answers.get("email") or {}
    if mail_cfg.get("enabled"):
        existing = read_json(paths["spoilage_mail"])
        # Preserve any existing keys and only overwrite fields the user set.
        for key in ("smtp_host", "username", "from_addr", "subject_prefix"):
            if mail_cfg.get(key):
                existing[key] = mail_cfg[key]
        if mail_cfg.get("password"):
            existing["password"] = mail_cfg["password"]
        existing["smtp_port"] = int(mail_cfg.get("smtp_port") or 465)
        existing["security"] = mail_cfg.get("security") or "ssl"
        existing["to_addrs"] = _split_emails(mail_cfg.get("to_addrs"))
        existing["daily_time"] = mail_cfg.get("daily_time") or "07:00"
        existing["frequency"] = mail_cfg.get("frequency") or "daily"
        existing["daily_auto"] = bool(mail_cfg.get("daily_auto", True))
        atomic_write_json(paths["spoilage_mail"], existing, mode=0o600)
        email_info = {"enabled": True, "configured": True}

    local_user = answers.get("local_user") or {}
    if not any([local_user.get("username"), local_user.get("display_name")]):
        local_user = {}

    setup_doc = {
        "setup_version": SETUP_VERSION,
        "app_version": version,
        "data_root": str(paths["root"]),
        "store_name": answers.get("store_name", ""),
        "location": answers.get("location", ""),
        "catalogue": catalogue_info,
        "scanner_test_code": answers.get("scanner_test_code", ""),
        "local_user": local_user,
        "cloud_sync_enabled": cloud_info["enabled"],
        "email_enabled": email_info["enabled"],
        "applied_at": _now_iso(now),
    }
    atomic_write_json(paths["setup_config"], setup_doc, mode=0o600)
    return {
        "data_root": str(paths["root"]),
        "setup_config": str(paths["setup_config"]),
        "catalogue": catalogue_info,
        "cloud_sync": cloud_info,
        "email": email_info,
        "migrated": migrated,
        "app_version": version,
    }


# ---------------------------------------------------------------------------
# Redacted diagnostics
# ---------------------------------------------------------------------------

def _pyside6_version() -> str:
    try:
        spec = importlib.util.find_spec("PySide6")
        if spec is None:
            return "not installed"
        import PySide6  # noqa: F401
        return str(getattr(PySide6, "__version__", "installed"))
    except Exception as exc:
        return f"unavailable ({type(exc).__name__})"


def _tk_available() -> bool:
    try:
        import tkinter  # noqa: F401
        return True
    except Exception:
        return False


def diagnostics_text(install_root=None, data_root=None, env=None) -> str:
    env = os.environ if env is None else env
    root = Path(install_root) if install_root else install_root_from_env(env)
    data = Path(data_root) if data_root else resolve_data_root(env)
    version = package_version(root)
    paths = layout(data)
    preview = database_preview(paths["databases"])
    lines = [
        "Groceryslim diagnostics (redacted — no secrets, config contents or product data)",
        f"package version: {version}",
        f"install root: {root}",
        f"data folder: {paths['root']}",
    ]
    try:
        paths["root"].mkdir(parents=True, exist_ok=True)
        probe = paths["logs"] / ".write-test"
        paths["logs"].mkdir(parents=True, exist_ok=True)
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        writable = True
    except OSError as exc:
        writable = False
        lines.append(f"data folder writable: no ({type(exc).__name__})")
    if writable:
        lines.append("data folder writable: yes")
    lines.extend([
        f"PySide6: {_pyside6_version()}",
        f"Tkinter (legacy UI only): {'available' if _tk_available() else 'not installed'}",
        "desktop app sources: "
        + ", ".join(f"{name}={'yes' if (root / 'apps' / name).is_dir() else 'no'}"
                    for name in APP_NAMES),
        f"databases: {preview['databases']} file(s), {preview['products']} product row(s)",
        f"spoilage database present: {'yes' if paths['spoilage_db'].is_file() else 'no'}",
        "config files present: "
        + ", ".join(f"{name}={'yes' if paths[key].is_file() else 'no'}"
                    for key, name in (
                        ("cloud_sync", "cloud-sync.json"),
                        ("spoilage_mail", "spoilage-mail.json"),
                        ("spoilage_sync", "spoilage-sync.json"),
                        ("workflow_session", "workflow-session.json"),
                        ("setup_config", "setup.json"),
                    )),
        f"legacy Tk-era data folder present: "
        f"{'yes' if (paths['root'] / 'apps').is_dir() else 'no'}",
    ])
    return "\n".join(lines)


def install_root_from_env(env=None) -> Path:
    env = os.environ if env is None else env
    raw = env.get("GROCERYSLIM_APP_SRC")
    if raw and str(raw).strip():
        return Path(raw).expanduser().resolve()
    return Path("/opt") / PACKAGE_NAME
