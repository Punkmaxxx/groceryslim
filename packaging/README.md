# Groceryslim — installed edition

This is the packaged desktop edition of **Groceryslim**: two local-first apps
for small co-op markets, sharing one store-owned SQLite catalogue. Nothing is
sent to the internet unless you configure it.

## What was installed

| Item | Location |
|---|---|
| App sources (read-only) | `/opt/groceryslim/apps/` |
| Launcher and setup helper | `/usr/lib/groceryslim/launcher.py` |
| Commands | `/usr/bin/groceryslim-inventory`, `groceryslim-spoilage`, `groceryslim-inventory-cli`, `groceryslim-spoilage-cli`, `groceryslim-setup` |
| App menu entries | "Barcode Inventory" and "Spoilage Tracker" |
| Icons | `/usr/share/icons/hicolor/` (16–256 px PNG + SVG) |
| Docs / license | `/usr/share/doc/groceryslim/` |

The optional web edition (Cloudflare Worker + D1 + PWA pages) source is
included under `/opt/groceryslim/apps/spoilage-tracker/web/` for separate
deployment — it is not started by the desktop apps.

## App store / App Center listing (AppStream)

The package installs AppStream metadata so software centers (GNOME Software /
App Center, KDE Discover, Bazaar, …) show a proper listing instead of a bare
package name:

- `/usr/share/metainfo/io.github.punkmaxxx.groceryslim.metainfo.xml`
- suite icon `groceryslim` in `/usr/share/icons/hicolor/` (16–256 px PNG + SVG)
  in addition to the two per-app icons

The metadata provides: name **Groceryslim**, summary and description,
**license AGPL-3.0-or-later**, developer *Groceryslim contributors*, app icon,
category *Office*, keywords, homepage/bugtracker URLs, release 0.1.0 and two
screenshots (stored in the repo under `packaging/screenshots/` and referenced
by URL). The screenshots are real captures of the desktop apps with synthetic
demo products and expirations (`capture_screenshots.py`, run under Xvfb). It
declares both installed desktop entries
(`groceryslim-inventory.desktop`, `groceryslim-spoilage.desktop`) as
launchables.

Why the "Potentially unsafe" / "unrestricted permissions" warning (and the
gear icon, "No Screenshots", "unknown publisher/license") still show in
Ubuntu App Center: its **local-file `.deb` preview does not read embedded
AppStream metadata, icons, screenshots or license** — it only shows Debian
package control metadata (name, version, size, description) and marks any
local third-party package as unsafe. This is a limitation of the local-file
install path and cannot be fixed by adding icons or AppStream data to the
`.deb`; the installed application-menu entries, icons and metadata under
`/usr/share/` are correct. A proper store-style listing (icon, screenshots,
license, publisher, no "potentially unsafe" badge) needs a real distribution
channel: a signed APT repository that publishes this AppStream/DEP-11 data,
a Flatpak/Flathub build, or a Snap Store package.

Validate/deploy helpers:

```bash
python3 packaging/icons/gen_icons.py             # regenerate all icons (+ suite icon)
xvfb-run -a -s "-screen 0 1600x1000x24" \
  python3 packaging/screenshots/capture_screenshots.py  # recapture real app screenshots
appstreamcli validate --no-net packaging/metainfo/io.github.punkmaxxx.groceryslim.metainfo.xml
```

## First start

Open **Barcode Inventory** or **Spoilage Tracker** from your applications menu,
or run:

```bash
groceryslim-setup
```

On first start the launcher creates your personal data folder and copies the
app files there (once per package version):

```
~/.local/share/groceryslim/
├── .version                 package version currently deployed
├── apps/
│   ├── barcode-inventory/   scanner app + `databases/` (your aisle databases)
│   └── spoilage-tracker/    expiry tracker + `spoilage.db` + local settings
└── (your data lives here and survives package upgrades)
```

- **Aisle databases** are plain SQLite files in
  `~/.local/share/groceryslim/apps/barcode-inventory/databases/`.
  Create a new one in the scanner app, or import an existing store catalogue.
- **Spoilage Tracker** finds those databases automatically and stores its own
  log in `~/.local/share/groceryslim/apps/spoilage-tracker/spoilage.db`.
- Optional email settings go in a local `spoilage-mail.json` inside the
  spoilage-tracker folder (see `spoilage-mail.example.json` there).
- **Barcode readers:** any wireless HID reader acts as a keyboard — no drivers.
- **Upgrades:** installing a newer `.deb` refreshes the code on next launch and
  keeps your databases, backups and local config files untouched.
- **Uninstall:** `sudo apt remove groceryslim` (or `purge`). Your data folder
  under `~/.local/share/groceryslim` is never deleted by the package.

## Command line

```bash
groceryslim-inventory            # inventory GUI
groceryslim-inventory-cli        # inventory terminal scanner
groceryslim-spoilage             # spoilage tracker GUI
groceryslim-spoilage-cli         # spoilage tracker terminal / reports
groceryslim-setup                # show paths and prepare the data folder
groceryslim-inventory --help     # forwarded to the app
```

## Troubleshooting

- **"Tkinter is required"** — install it: `sudo apt install python3-tk`.
- **No display found** — start from your desktop session, or use the `-cli`
  command in a terminal.
- **Custom data location** — set `GROCERYSLIM_DATA=/path/to/folder` before
  launching; the launcher also accepts `GROCERYSLIM_APP_SRC` for a custom
  install tree.
- **Where is my data?** — always in the data folder shown by
  `groceryslim-setup`; back it up by copying that folder.

This software is free software under the GNU Affero General Public License
v3.0 or later; see `/usr/share/doc/groceryslim/LICENSE`.
