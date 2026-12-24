#!/usr/bin/env python3
"""Groceryslim launcher, first-run setup and diagnostics helper.

Installed with the .deb under /usr/lib/groceryslim and called from the
/usr/bin wrappers (groceryslim-inventory, groceryslim-spoilage, ...-cli,
groceryslim-setup).

Application code stays read-only in the install tree (/opt/groceryslim/apps).
All writable data lives in one per-user data folder:

    ~/.local/share/groceryslim/        ($XDG_DATA_HOME/groceryslim)
    ├── databases/                     aisle SQLite files + categories.json
    ├── data/                          spoilage.db
    ├── config/                        cloud-sync.json, spoilage-mail.json,
    │                                  spoilage-sync.json, workflow-session.json,
    │                                  setup.json
    ├── backups/                       pre-migration / pre-import backups
    └── logs/

The launcher passes the data paths to the apps via environment overrides
(BARCODE_DB_DIR, BARCODE_SYNC_CONFIG, SPOILAGE_STORE,
SPOILAGE_REFERENCE_DIR, SPOILAGE_MAIL_CONFIG, SPOILAGE_SYNC_CONFIG,
SPOILAGE_CLOUD_CONFIG, WORKFLOW_SESSION_PATH). Tk-era installs that kept data
inside <data>/apps/<app>/ are migrated once (with a backup) automatically.

Environment overrides (useful for testing or custom installs):
  GROCERYSLIM_APP_SRC   install tree containing apps/ and VERSION
                        (default: /opt/groceryslim)
  GROCERYSLIM_DATA      per-user data directory
                        (default: $XDG_DATA_HOME/groceryslim or
                         ~/.local/share/groceryslim; a custom folder chosen in
                         the wizard is remembered in .data-location)
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import setup_model as sm  # noqa: E402

PACKAGE_NAME = sm.PACKAGE_NAME
APPS = sm.APP_NAMES


def install_root() -> Path:
    return sm.install_root()


def data_dir() -> Path:
    return sm.resolve_data_root()


def package_version(root: Path | None = None) -> str:
    return sm.package_version(root or install_root())


def _check_pyside6() -> bool:
    try:
        import PySide6  # noqa: F401
        return True
    except Exception:
        return False


def _check_tk() -> bool:
    try:
        import tkinter  # noqa: F401
        return True
    except Exception:
        return False


def _write_version_marker(dest: Path, version: str) -> bool:
    marker = dest / ".version"
    previous = ""
    try:
        previous = marker.read_text(encoding="utf-8").strip()
    except OSError:
        previous = ""
    if previous == version:
        return False
    try:
        marker.write_text(version + "\n", encoding="utf-8")
    except OSError:
        pass
    return True


def prepare_user_data(quiet: bool = False) -> tuple[Path, dict, dict]:
    """Create/refresh the user data layout and migrate legacy Tk-era data."""
    root = install_root()
    src_apps = root / "apps"
    if not src_apps.is_dir():
        raise SystemExit(
            f"Groceryslim install tree not found at {src_apps}.\n"
            "Reinstall the package or set GROCERYSLIM_APP_SRC to the directory "
            "containing apps/ (for example /opt/groceryslim)."
        )
    version = package_version(root)
    dest = data_dir()
    existed = dest.exists()
    paths = sm.ensure_layout(dest)
    migrated = sm.migrate_legacy(dest, version=version)
    changed = _write_version_marker(dest, version)
    if not quiet:
        if migrated.get("migrated"):
            msg = "Migrated existing Groceryslim data"
            if migrated.get("backup"):
                msg += f" (backup: {migrated['backup']})"
            print(f"{msg} -> {dest}", flush=True)
        elif not existed:
            print(f"Setting up Groceryslim data folder ({dest}) ...", flush=True)
        elif changed:
            print(f"Updated Groceryslim data layout ({dest})", flush=True)
    return dest, paths, migrated


def _code_apps() -> dict[str, Path]:
    apps = install_root() / "apps"
    return {
        "inventory": apps / "barcode-inventory",
        "spoilage": apps / "spoilage-tracker",
    }


def _data_paths(dest: Path) -> dict[str, Path]:
    return sm.layout(dest)


def _setup_env(paths: dict[str, Path]) -> dict[str, str]:
    root = install_root()
    env = os.environ.copy()
    env.setdefault("SPOILAGE_REFERENCE_DIR", str(paths["databases"]))
    env.setdefault("SPOILAGE_STORE", str(paths["spoilage_db"]))
    env.setdefault("SPOILAGE_MAIL_CONFIG", str(paths["spoilage_mail"]))
    env.setdefault("SPOILAGE_SYNC_CONFIG", str(paths["spoilage_sync"]))
    env.setdefault("SPOILAGE_CLOUD_CONFIG", str(paths["cloud_sync"]))
    env.setdefault("WORKFLOW_SESSION_PATH", str(paths["workflow_session"]))
    env.setdefault("BARCODE_DB_DIR", str(paths["databases"]))
    env.setdefault("BARCODE_SYNC_CONFIG", str(paths["cloud_sync"]))
    env.setdefault("SPOILAGE_APP", str(root / "apps" / "spoilage-tracker" / "spoilage_app.py"))
    env.setdefault("PYTHONDONTWRITEBYTECODE", "1")
    env.setdefault("PYTHONUTF8", "1")
    return env


def _qt_launch_args(app: str, paths: dict[str, Path]) -> list[str]:
    """Default CLI paths for the Qt GUI (env also covers --legacy-tk/Tk/CLI)."""
    if app == "inventory":
        return [
            "--databases-dir", str(paths["databases"]),
            "--spoilage-db", str(paths["spoilage_db"]),
            "--cloud-config", str(paths["cloud_sync"]),
            "--workflow-session", str(paths["workflow_session"]),
        ]
    return [
        "--store", str(paths["spoilage_db"]),
        "--reference-dir", str(paths["databases"]),
        "--mail-config", str(paths["spoilage_mail"]),
        "--sync-config", str(paths["spoilage_sync"]),
        "--workflow-session", str(paths["workflow_session"]),
    ]


def cmd_run(app: str, cli: bool, extra: list[str]) -> int:
    if app in ("inventory", "barcode-inventory"):
        app = "inventory"
    elif app in ("spoilage", "spoilage-tracker"):
        app = "spoilage"
    else:
        print(f"Unknown app '{app}'. Use 'inventory' or 'spoilage'.", file=sys.stderr)
        return 2

    root = install_root()
    src_apps = root / "apps"
    if not src_apps.is_dir():
        print(f"Groceryslim install tree not found at {src_apps}.\n"
              "Reinstall the package or set GROCERYSLIM_APP_SRC.", file=sys.stderr)
        return 1
    app_dir = _code_apps()[app]
    if not app_dir.is_dir():
        print(f"Missing application folder: {app_dir}", file=sys.stderr)
        return 1

    scripts = {
        ("inventory", False): "scanner_app.py",
        ("inventory", True): "barcode_scanner.py",
        ("spoilage", False): "spoilage_app.py",
        ("spoilage", True): "spoilage_cli.py",
    }
    script = app_dir / scripts[(app, cli)]
    if not script.is_file():
        print(f"Missing application file: {script}", file=sys.stderr)
        return 1

    legacy = (os.environ.get("GROCERY_UI", "").strip().lower() in ("tk", "tkinter")
              or "--legacy-tk" in extra)
    if not cli:
        if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
            if sys.platform.startswith("linux") or sys.platform.startswith("freebsd"):
                print("No graphical display found (DISPLAY / WAYLAND_DISPLAY not set).\n"
                      "Start this from your desktop session, or use the -cli command.",
                      file=sys.stderr)
                return 1
        if legacy:
            if not _check_tk():
                print("Legacy Tk UI requested but Tkinter is missing.\n"
                      "Install it with: sudo apt install python3-tk\n"
                      "or run without --legacy-tk / GROCERY_UI=tk to use PySide6.",
                      file=sys.stderr)
                return 1
        elif not _check_pyside6():
            hint = "sudo apt install python3-pyside6.qtwidgets"
            if _check_tk():
                hint += "\nor temporarily use the legacy UI: --legacy-tk (needs python3-tk)"
            print("PySide6 is required for the graphical app.\n"
                  f"Install it with: {hint}", file=sys.stderr)
            return 1

    dest, paths, _migrated = prepare_user_data()
    env = _setup_env(paths)

    app_args = list(extra)
    if not cli and not legacy:
        app_args = _qt_launch_args(app, paths) + app_args

    try:
        os.chdir(app_dir)
    except OSError as exc:
        print(f"Cannot enter application folder {app_dir}: {exc}", file=sys.stderr)
        return 1
    argv = [sys.executable, str(script)] + app_args
    os.execve(sys.executable, argv, env)
    return 0  # unreachable


def cmd_setup(argv: list[str]) -> int:
    args = list(argv or [])
    if args and args[0] in ("-h", "--help", "help"):
        print(
            "Usage: groceryslim-setup [--wizard | --diagnostics | "
            "--non-interactive --answers FILE]\n\n"
            "With no options: show paths and prepare/refresh the per-user data "
            "folder.\n"
            "  --wizard            launch the PySide6 first-run setup wizard\n"
            "  --diagnostics       print a redacted support/diagnostics summary\n"
            "  --non-interactive --answers FILE   apply answers from a JSON file "
            "without a GUI\n"
        )
        return 0
    if "--wizard" in args:
        try:
            import wizard  # noqa: WPS433
        except Exception as exc:
            print(f"PySide6 setup wizard unavailable ({type(exc).__name__}: {exc}).\n"
                  "Install it with: sudo apt install python3-pyside6.qtwidgets\n"
                  "or use: groceryslim-setup --non-interactive --answers FILE",
                  file=sys.stderr)
            return 1
        if sys.platform.startswith(("linux", "freebsd")) and not (
                os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
            if os.environ.get("QT_QPA_PLATFORM", "") not in ("offscreen", "minimal"):
                print("No graphical display found (DISPLAY / WAYLAND_DISPLAY not set).\n"
                      "Use the CLI setup instead: groceryslim-setup --non-interactive "
                      "--answers FILE", file=sys.stderr)
                return 1
        return int(wizard.run_wizard(install_root=install_root(),
                                     data_root=resolve_data_root_for_setup()))
    if "--diagnostics" in args:
        print(sm.diagnostics_text(install_root=install_root(), data_root=data_dir()))
        return 0
    if "--non-interactive" in args or "--answers" in args:
        path = None
        for index, item in enumerate(args):
            if item == "--answers" and index + 1 < len(args):
                path = args[index + 1]
                break
            if item.startswith("--answers="):
                path = item.split("=", 1)[1]
                break
        if not path:
            print("--answers FILE is required with --non-interactive", file=sys.stderr)
            return 2
        try:
            raw = json.loads(Path(path).expanduser().read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raise ValueError("answers file must contain a JSON object")
        except (OSError, ValueError) as exc:
            print(f"Cannot read answers file: {exc}", file=sys.stderr)
            return 1
        target_root = data_dir()
        if raw.get("data_dir"):
            target_root = sm.set_data_location(raw["data_dir"])
        try:
            result = sm.apply_setup_answers(install_root(), target_root, raw)
        except sm.SetupError as exc:
            print(f"Setup failed: {exc}", file=sys.stderr)
            return 1
        print(f"Setup complete for {result['data_root']}")
        cat = result.get("catalogue") or {}
        summary = cat.get("summary") or {}
        print(f"  catalogue: {cat.get('mode')} — {summary.get('databases', 0)} database(s), "
              f"{summary.get('products', 0)} product row(s)")
        print(f"  cloud sync configured: {'yes' if (result.get('cloud_sync') or {}).get('enabled') else 'no'}")
        print(f"  email reports configured: {'yes' if (result.get('email') or {}).get('enabled') else 'no'}")
        print(f"  setup config: {result.get('setup_config')}")
        return 0
    # Default: show paths and refresh the data folder.
    dest, paths, _migrated = prepare_user_data()
    root = install_root()
    print()
    print("Groceryslim setup")
    print("=================")
    print(f"Installed code   : {root}  (read-only)")
    print(f"Your data folder : {dest}")
    print(f"Aisle databases  : {paths['databases']}  (plain SQLite files, one per aisle)")
    print(f"Spoilage log     : {paths['spoilage_db']}")
    print(f"Config folder    : {paths['config']}")
    print(f"Backups          : {paths['backups']}")
    print()
    print("Launch the apps:")
    print("  From your applications menu: 'Barcode Inventory' and 'Spoilage Tracker'")
    print("  From a terminal           : groceryslim-inventory | groceryslim-spoilage")
    print("  Command-line tools        : groceryslim-inventory-cli | groceryslim-spoilage-cli")
    print("  First-run setup wizard    : groceryslim-setup --wizard")
    print("  Support diagnostics       : groceryslim-setup --diagnostics")
    print()
    print("Notes:")
    print("  * A wireless HID barcode reader works as a keyboard - no drivers needed.")
    print("  * Your databases, configs, backups and logs stay in the data folder above")
    print("    and are never touched when the package is upgraded.")
    print("  * The desktop apps are local-only; nothing is sent anywhere by default.")
    if not _check_pyside6():
        print("  * PySide6 is missing - install it with: sudo apt install python3-pyside6.qtwidgets")
        if _check_tk():
            print("    (Legacy Tk UI is available with --legacy-tk for one release.)")
    return 0


def resolve_data_root_for_setup() -> Path:
    return sm.resolve_data_root()


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help", "help"):
        print(__doc__.strip())
        print("\nUsage: launcher.py {run <inventory|spoilage> [--cli] [app args...] | "
              "setup [--wizard|--diagnostics|--non-interactive --answers FILE]}")
        return 0
    cmd = args[0]
    if cmd in ("setup", "wizard", "diagnostics"):
        rest = args[1:]
        if cmd == "wizard":
            rest = ["--wizard"] + rest
        elif cmd == "diagnostics":
            rest = ["--diagnostics"] + rest
        return cmd_setup(rest)
    if cmd == "version":
        print(package_version())
        return 0
    if cmd == "run":
        if len(args) < 2:
            print("launcher.py run <inventory|spoilage> [--cli] [app args...]", file=sys.stderr)
            return 2
        app = args[1]
        rest = args[2:]
        cli = False
        if rest and rest[0] == "--cli":
            cli = True
            rest = rest[1:]
        return cmd_run(app, cli, rest)
    print(f"Unknown command '{cmd}'", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
