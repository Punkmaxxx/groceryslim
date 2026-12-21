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
