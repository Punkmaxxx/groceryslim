#!/usr/bin/env python3
"""Groceryslim launcher and first-run setup helper.

Installed with the .deb under /usr/lib/groceryslim and called from the
/usr/bin wrappers (groceryslim-inventory, groceryslim-spoilage, ...-cli,
groceryslim-setup).

On first launch for each user it copies the app sources from the read-only
install tree (/opt/groceryslim/apps) into a writable per-user data directory
($XDG_DATA_HOME/groceryslim or ~/.local/share/groceryslim), preserving any
existing user data (SQLite databases, backups, local config files) and
refreshing code files whenever the package version changes. Then it launches
the requested app from that directory.

Environment overrides (useful for testing or custom installs):
  GROCERYSLIM_APP_SRC   install tree containing apps/ and VERSION
                        (default: /opt/groceryslim)
  GROCERYSLIM_DATA      per-user data directory
                        (default: $XDG_DATA_HOME/groceryslim or
                         ~/.local/share/groceryslim)
"""
from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

PACKAGE_NAME = "groceryslim"
APPS = ("barcode-inventory", "spoilage-tracker")

# Files/dirs that are runtime user data and must never be overwritten by a
# package refresh (they are not present in the shipped source tree anyway).
USER_DATA_PARTS = {"databases", "backups", ".wrangler"}
USER_DATA_NAMES = {
    "cloud-sync.json",
    "spoilage-mail.json",
    "spoilage-sync.json",
    "workflow-session.json",
    "copos-mapping.json",
    ".brevo-api-key",
    ".cloudflare-dns-token",
    ".env",
}
SKIP_COPY_PARTS = {"web", "__pycache__", ".git", "node_modules"}
SKIP_SUFFIXES = (".pyc", ".pyo", ".db", ".db-shm", ".db-wal", ".sqlite", ".sqlite3")


def install_root() -> Path:
    env = os.environ.get("GROCERYSLIM_APP_SRC")
    if env:
        return Path(env).expanduser().resolve()
    return Path("/opt") / PACKAGE_NAME


def data_dir() -> Path:
    env = os.environ.get("GROCERYSLIM_DATA")
    if env:
        return Path(env).expanduser().resolve()
    base = os.environ.get("XDG_DATA_HOME")
    if base:
        return Path(base).expanduser() / PACKAGE_NAME
    return Path.home() / ".local" / "share" / PACKAGE_NAME


def package_version(root: Path | None = None) -> str:
    root = root or install_root()
    vfile = root / "VERSION"
    try:
        return vfile.read_text(encoding="utf-8").strip()
    except OSError:
        return "unknown"


def _skip_rel(rel: Path) -> bool:
    if any(part in SKIP_COPY_PARTS for part in rel.parts):
        return True
    name = rel.name
    if any(part in USER_DATA_PARTS for part in rel.parts):
        return True
    if name in USER_DATA_NAMES:
        return True
    if name.startswith("test_") and name.endswith(".py"):
        return True
    low = name.lower()
    return any(low.endswith(suf) for suf in SKIP_SUFFIXES)


def sync_apps(force: bool = False, quiet: bool = False) -> tuple[Path, bool]:
    """Ensure the per-user application tree matches the installed version."""
    root = install_root()
    src_apps = root / "apps"
    dest = data_dir()
    apps_dir = dest / "apps"
    marker = dest / ".version"
    version = package_version(root)

    if not src_apps.is_dir():
        raise SystemExit(
            f"Groceryslim install tree not found at {src_apps}.\n"
            "Reinstall the package or set GROCERYSLIM_APP_SRC to the directory "
            "containing apps/ (for example /opt/groceryslim)."
        )

    already = False
    if not force and marker.is_file():
        try:
            already = marker.read_text(encoding="utf-8").strip() == version
        except OSError:
            already = False
    already = already and all((apps_dir / app).is_dir() for app in APPS)
    if already:
        return dest, False

    first_time = not dest.exists()
    if not quiet:
        msg = "Setting up Groceryslim data folder" if first_time else "Updating Groceryslim app files"
        print(f"{msg} ({dest}) ...", flush=True)
    dest.mkdir(parents=True, exist_ok=True)
    apps_dir.mkdir(parents=True, exist_ok=True)

    copied = 0
    for app in APPS:
        src_dir = src_apps / app
        if not src_dir.is_dir():
            continue
        dst_dir = apps_dir / app
        for src_path in sorted(src_dir.rglob("*")):
            rel = src_path.relative_to(src_dir)
            if _skip_rel(rel):
                continue
            dst_path = dst_dir / rel
            if src_path.is_dir():
                dst_path.mkdir(parents=True, exist_ok=True)
                continue
            dst_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_path, dst_path)
            copied += 1

    # Aisle databases folder used by the scanner app and the spoilage tracker.
    (apps_dir / "barcode-inventory" / "databases").mkdir(parents=True, exist_ok=True)
    # Local config examples (if any) are already copied above.
    marker.write_text(version + "\n", encoding="utf-8")
    if not quiet:
        print(f"  copied {copied} files (version {version})", flush=True)
    return dest, True


def _app_paths(dest: Path) -> dict[str, Path]:
    apps = dest / "apps"
    return {
        "inventory": apps / "barcode-inventory",
        "spoilage": apps / "spoilage-tracker",
        "inventory_db": apps / "barcode-inventory" / "databases",
        "spoilage_db": apps / "spoilage-tracker" / "spoilage.db",
    }


def _check_tk() -> bool:
    try:
        import tkinter  # noqa: F401
        return True
    except Exception:
        return False


def cmd_setup() -> int:
    dest, _ = sync_apps()
    paths = _app_paths(dest)
    root = install_root()
    print()
    print("Groceryslim setup")
    print("=================")
    print(f"Installed source : {root}")
    print(f"Your data folder : {dest}")
    print(f"Aisle databases  : {paths['inventory_db']}  (plain SQLite files, one per aisle)")
    print(f"Spoilage log     : {paths['spoilage_db']}")
    print()
    print("Launch the apps:")
    print("  From your applications menu: 'Barcode Inventory' and 'Spoilage Tracker'")
    print("  From a terminal           : groceryslim-inventory | groceryslim-spoilage")
    print("  Command-line tools        : groceryslim-inventory-cli | groceryslim-spoilage-cli")
    print()
    print("Notes:")
    print("  * A wireless HID barcode reader works as a keyboard - no drivers needed.")
    print("  * Your databases and local settings stay in the data folder above and are")
    print("    never touched when the package is upgraded.")
    print("  * The desktop apps are local-only; nothing is sent anywhere by default.")
    if not _check_tk():
        print("  * Tkinter is missing - install it with: sudo apt install python3-tk")
    return 0


def cmd_run(app: str, cli: bool, extra: list[str]) -> int:
    if app in ("inventory", "barcode-inventory"):
        app = "inventory"
    elif app in ("spoilage", "spoilage-tracker"):
        app = "spoilage"
    else:
        print(f"Unknown app '{app}'. Use 'inventory' or 'spoilage'.", file=sys.stderr)
        return 2

    dest, _ = sync_apps()
    paths = _app_paths(dest)
    app_dir = paths[app]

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
    if not cli and not _check_tk():
        print("Tkinter is required for the graphical app.\n"
              "Install it with: sudo apt install python3-tk", file=sys.stderr)
        return 1
    if not cli and sys.platform.startswith("linux") and not (
            os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        print("No graphical display found (DISPLAY / WAYLAND_DISPLAY not set).\n"
              "Start this from your desktop session, or use the -cli command.",
              file=sys.stderr)
        return 1

    env = os.environ.copy()
    env.setdefault("SPOILAGE_REFERENCE_DIR", str(paths["inventory_db"]))
    env.setdefault("SPOILAGE_STORE", str(paths["spoilage_db"]))
    env.setdefault("PYTHONDONTWRITEBYTECODE", "1")

    os.chdir(app_dir)
    args = [sys.executable, str(script)] + list(extra)
    os.execve(sys.executable, args, env)
    return 0  # unreachable


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help", "help"):
        print(__doc__.strip())
        print("\nUsage: launcher.py {run <inventory|spoilage> [--cli] [app args...] | setup}")
        return 0
    cmd = args[0]
    if cmd == "setup":
        return cmd_setup()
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
