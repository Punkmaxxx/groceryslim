# Groceryslim — installed edition

This is the packaged desktop edition of **Groceryslim**: two local-first apps
for small co-op markets sharing one store-owned SQLite catalogue. Nothing is
sent to the internet unless you configure cloud sync or email reports.

The desktop apps use **PySide6 (Qt 6)** by default; the previous Tk UI is kept
only as a one-release escape hatch (`--legacy-tk` or `GROCERY_UI=tk`, needs
`python3-tk`). The CLI tools remain standard-library Python.

## What was installed

| Item | Location |
|---|---|
| App sources (read-only) | `/opt/groceryslim/apps/` |
| Launcher, setup model + wizard | `/usr/lib/groceryslim/{launcher,setup_model,wizard}.py` |
| Commands | `/usr/bin/groceryslim-inventory`, `groceryslim-spoilage`, `groceryslim-inventory-cli`, `groceryslim-spoilage-cli`, `groceryslim-setup` |
| App menu entries | "Barcode Inventory" and "Spoilage Tracker" |
| Icons | `/usr/share/icons/hicolor/` (16–256 px PNG + SVG) |
| Docs / license | `/usr/share/doc/groceryslim/` |

The optional web edition (Cloudflare Worker + D1 + PWA pages) source is
included under `/opt/groceryslim/apps/spoilage-tracker/web/` for separate
deployment — it is not started by the desktop apps.

**Package dependencies:** `python3 (>= 3.10)`, `python3-pyside6.qtwidgets`
(pulls Qt 6 Core/Gui/Widgets) plus the Qt X11/Wayland runtime libraries
(`libegl1`, `libxkbcommon-x11-0`, `libxcb-*`, `libfontconfig1`, `libdbus-1-3`,
`libglib2.0`). `python3-tk` is only suggested for the legacy Tk escape hatch.
On the current Ubuntu release `python3-pyside6.qtwidgets` is 6.10.2; the
apps were developed and tested with PySide6 6.12.1, so verify on older distro
releases (for example 24.04) or build a vendor environment with
`PySide6-Essentials` + matching xcb/EGL libraries if you need a pinned version.

## Data folder (read-only code, writable per-user data)

Application code is never copied into your home folder. All writable data lives
in one per-user data folder, default:

```text
~/.local/share/groceryslim/        ($XDG_DATA_HOME/groceryslim)
├── .version                      last package version
├── .data-location                 only if you chose a custom folder in the wizard
├── databases/                     aisle SQLite files + categories.json
├── data/                          spoilage.db
├── config/                        cloud-sync.json, spoilage-mail.json,
│                                  spoilage-sync.json, workflow-session.json,
│                                  setup.json
├── backups/                       pre-migration / pre-import / setup backups
└── logs/
```

- **Aisle databases** are plain SQLite files in `<data folder>/databases/`.
  Create a new one in the scanner app, or import an existing store catalogue.
- **Spoilage Tracker** writes `<data folder>/data/spoilage.db` and reads the
  aisle databases as its reference catalogue.
- Optional configs (`cloud-sync.json`, `spoilage-mail.json`,
  `spoilage-sync.json`, `workflow-session.json`) live in `<data folder>/config/`
  with owner-only permissions; `setup.json` records the non-secret setup
  profile (store name, catalogue choice, flags) with schema version 1.
- The launcher passes these paths to the apps via environment overrides
  (`BARCODE_DB_DIR`, `BARCODE_SYNC_CONFIG`, `SPOILAGE_STORE`,
  `SPOILAGE_REFERENCE_DIR`, `SPOILAGE_MAIL_CONFIG`, `SPOILAGE_SYNC_CONFIG`,
  `SPOILAGE_CLOUD_CONFIG`, `WORKFLOW_SESSION_PATH`). You can override the data
  root with `GROCERYSLIM_DATA=/path/to/folder` and the install tree with
  `GROCERYSLIM_APP_SRC`; the `-cli` tools use the same paths. The launcher also
  accepts `GROCERYSLIM_PYTHON` (default `python3`) and `GROCERYSLIM_LIB`
  (default `/usr/lib/groceryslim`) for custom/testing installs.

## First-run setup

Open **Barcode Inventory** or **Spoilage Tracker** from your applications menu,
or run:

```bash
groceryslim-setup --wizard      # PySide6 setup wizard
groceryslim-setup               # show paths and prepare the data folder
groceryslim-setup --diagnostics # redacted support summary
```

Wizard pages (every page beyond the data folder is optional and skippable):

1. **Store profile** — store name and optional location/notes.
2. **Data folder** — default per-user folder, browse, writability check,
   detection of existing data and Tk-era legacy data. Choosing a custom folder
   stores a pointer in `.data-location`; `GROCERYSLIM_DATA` always wins.
3. **Starting catalogue** — fresh empty folder (safe default), synthetic demo
   catalogue, or import existing `*.db` files (copy vs move, optional backup of
   existing files, live database/product-row preview). Import never deletes
   existing files without backing them up; demo overwrite moves old DBs to
   `backups/` first.
4. **Barcode scanner check** — scan a test code (HID reader acts as a keyboard);
   skippable, no drivers needed.
5. **Local user and role** — optional hints in `setup.json` (workflow sign-in
   happens in the app's Workflow window).
6. **Cloud sync (optional)** — Worker URL + sync token, background health check
   on `<url>/api/health`; default off. Skipping leaves any existing
   `config/cloud-sync.json` untouched.
7. **Email reports (optional)** — SMTP host/port/security/user/password,
   sender, recipients, send time, frequency and auto-send; background SMTP
   connection/login test; default off. Skipping leaves existing
   `config/spoilage-mail.json` (and its password) untouched. Passwords/tokens
   are written owner-only (`0600`) and are never put in logs or `setup.json`.
8. **Finish** — summary of data folder, catalogue counts, cloud/email state,
   config path and optional checkboxes to open the two apps.

### Headless / non-interactive setup

```bash
groceryslim-setup --non-interactive \
  --answers /usr/share/doc/groceryslim/setup-answers.example.json
```

The JSON schema is shown in `setup-answers.example.json` (synthetic values
only — never commit real passwords/tokens). `data_dir` is optional; the same
validation, backups, safe config merges and file modes apply without a GUI.
Skipped optional sections never overwrite existing secrets.

### Diagnostics

`groceryslim-setup --diagnostics` prints a redacted support summary: package
version, install/data paths, writability, PySide6/Tk availability, app sources,
database/product counts, presence (not contents) of config files, spoilage DB
presence and legacy-folder detection. It never prints config values, tokens,
passwords or product data.

## Upgrades and legacy Tk-era migration

- Installing a newer `.deb` leaves `/opt` code read-only and preserves the data
  folder. On first launch after upgrading from the 0.1.x Tk-era layout (data
  inside `<data>/apps/<app>/`), the launcher snapshots the legacy files under
  `backups/legacy-<version>-<stamp>/` and copies databases/configs/spoilage
  log/legacy backups into the new layout without overwriting files already
  present. The old `apps/` folder is left untouched; remove it manually after
  verifying your data.
- **Uninstall:** `sudo apt remove groceryslim` (or `purge`). Your data folder
  (standard or custom pointer) is never deleted by the package.
- **Backups:** copy the whole data folder shown by `groceryslim-setup`;
  setup/import/demo actions also keep timestamped copies under `backups/`.

## App store / App Center listing (AppStream)

The package installs AppStream metadata so software centers (GNOME Software /
App Center, KDE Discover, Bazaar, …) show a proper listing:

- `/usr/share/metainfo/io.github.punkmaxxx.groceryslim.metainfo.xml`
- suite icon `groceryslim` in `/usr/share/icons/hicolor/` (16–256 px PNG + SVG)
  in addition to the two per-app icons
- license **AGPL-3.0-or-later**, developer *Groceryslim contributors*, category
  *Office*, keywords, homepage/bugtracker URLs, release 0.2.1 and two
  screenshots (stored in the repo under `packaging/screenshots/` and referenced
  by URL; captured from the real apps with synthetic demo data).

Why the "Potentially unsafe" / "unrestricted permissions" warning (and the
gear icon, "No Screenshots", "unknown publisher/license") still show in Ubuntu
App Center: its **local-file `.deb` preview does not read embedded AppStream
metadata, icons, screenshots or license** — it only shows Debian package
control metadata (name, version, size, description) and marks any local
third-party package as unsafe. This is a limitation of the local-file install
path and cannot be fixed by adding icons or AppStream data to the `.deb`; the
installed application-menu entries, icons and metadata under `/usr/share/` are
correct. A proper store-style listing needs a signed APT repository that
publishes this AppStream/DEP-11 data, a Flatpak/Flathub build, or a Snap
package.

Validate/build helpers:

```bash
packaging/build_deb.sh                          # -> dist/groceryslim_0.2.1_all.deb
sudo apt install ./dist/groceryslim_0.2.1_all.deb
appstreamcli validate --no-net packaging/metainfo/io.github.punkmaxxx.groceryslim.metainfo.xml
desktop-file-validate packaging/desktop/*.desktop
python3 packaging/icons/gen_icons.py             # regenerate icons (+ suite icon)
# screenshots (needs Xvfb, Pillow, DejaVu fonts and PySide6 in the venv):
#   GROCERYSLIM_QT_PYTHON=/path/to/pyside6-python \
  xvfb-run -a -s "-screen 0 1600x1000x24" python3 packaging/screenshots/capture_screenshots.py
```

## Tests (packaging, offline)

```bash
# stdlib launcher / setup-model tests (no PySide6 needed)
(cd packaging && python3 -m unittest tests.test_launcher -q)          # 13 tests
# wizard tests (PySide6 available; offscreen)
(cd packaging && QT_QPA_PLATFORM=offscreen <python-with-PySide6> \
  -m unittest tests.test_wizard -q)                                   # 10 tests
```

## Command line

```bash
groceryslim-inventory            # PySide6 inventory GUI
groceryslim-inventory-cli        # inventory terminal scanner
groceryslim-spoilage             # PySide6 spoilage tracker GUI
groceryslim-spoilage-cli         # spoilage tracker terminal / reports
groceryslim-setup                # show paths and prepare the data folder
groceryslim-setup --wizard       # first-run setup wizard
groceryslim-setup --diagnostics  # redacted support summary
groceryslim-inventory --help     # forwarded to the app (add --legacy-tk for Tk)
```

## Troubleshooting

- **"PySide6 is required"** — install `python3-pyside6.qtwidgets` (the `.deb`
  depends on it) or temporarily use `--legacy-tk` with `python3-tk`.
- **"Tkinter is missing" with `--legacy-tk`** — `sudo apt install python3-tk`,
  or drop `--legacy-tk` / `GROCERY_UI=tk` to use PySide6.
- **No display found** — start from your desktop session, or use the `-cli`
  command in a terminal; setup can run headless with `--non-interactive
  --answers FILE`.
- **Custom data location** — set `GROCERYSLIM_DATA=/path/to/folder` or choose
  it in the setup wizard (stored in `.data-location` under the default XDG
  data folder). `groceryslim-setup --diagnostics` shows the resolved path.
- **Where is my data?** — always in the data folder shown by `groceryslim-setup`
  (or `~/.local/share/groceryslim` by default); back it up by copying that
  folder. Tk-era data under `<data>/apps/` is migrated with a backup on first
  launch and left in place until you remove it.

This software is free software under the GNU Affero General Public License
v3.0 or later; see `/usr/share/doc/groceryslim/LICENSE`.
