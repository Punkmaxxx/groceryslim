# Groceryslim — barcode scanner + spoilage tracker (no POS integration)

Groceryslim is the lightweight, POS-free edition of the Grocery Suite: just
the **barcode scanner / inventory app** and the **spoilage tracker** (desktop
apps and their web apps). It relies solely on the SQLite database the store
builds or imports itself — there is no point-of-sale integration of any kind.

This repository is a **generated, sanitized snapshot** of the two upstream
repos, with no databases, no store inventory data and no personal identifiers.
It is licensed under the GNU Affero General Public License v3.0 or later.

| Path | Source repo | What it is |
|---|---|---|
| `apps/barcode-inventory/` | `barcode-inventory` | Barcode scanner + inventory app: PySide6 (Qt 6) GUI by default (`inventory_qt/`; legacy Tk via `--legacy-tk` / `GROCERY_UI=tk`), CLI (`barcode_scanner.py`), per-aisle SQLite databases, online product lookup, data-quality tools, optional cloud-sync / workflow modules (disabled unless configured) |
| `apps/spoilage-tracker/` | `spoilage-tracker` | Expiry-date & incoming-stock tracker: PySide6 (Qt 6) GUI by default (`spoilage_qt/`; legacy Tk escape hatch), CLI (`spoilage_cli.py`), expiring reports, email, optional cloud backup |
| `apps/spoilage-tracker/web/` | `spoilage-tracker` (`web/`) | Cloudflare Worker + D1 + PWA web apps: **Groceryslim** landing page, `/spoilage/`, `/inventory/` — slim-branded pages, no POS area; deploy only if you want the cloud edition |

Both desktop apps ship the vendored shared `suiteqt/` PySide6 framework
(byte-identical copies; `suiteqt/tests/` has framework 36, workflow UI 14 and
slim integration 3 = 53 tests). Upstream data/logic modules stay untouched; the
`*_qt/` packages only replace the Tk UI layer and the legacy Tk UI remains
available for one release via `--legacy-tk` or `GROCERY_UI=tk`. The shared
`suiteqt` theme is a modern-minimal Graphite + Teal system (light / dark /
system, compact regular-weight controls, flat cards, wrapping dialog action
rows); legacy Tk shares the light palette.

The two app directories sit side by side exactly as they did as separate
checkouts, so `spoilage-tracker` finds `../barcode-inventory/databases`
unchanged.

**Deliberately not included:** `copos-sim` and `copos-bridge` (the CoPOS
terminal simulator and the inventory ↔ CoPOS translation/import/export tools),
and the later upstream **“Populate from CoPOS…”** feature (desktop dialog and
web lookup modal) is stripped from the snapshot by the `strip_changes` rules
in `scripts/sync_rules.json`. The store's own database — built with the scanner
or imported by the store — is the only data source; nothing here talks to a
POS.

**Slim overrides:** the sync also replaces a few Qt files with POS-free
versions kept in `slim-overrides/` (`inventory_qt/app.py`, its Qt test files,
and the shared `suiteqt/upstream.py`, `suiteqt/theme.py` and
`suiteqt/tests/` integration/port helper); the desktop CoPOS populate dialog
and its test are excluded by name, matching the reverse-applied Tk Commit.

**Slim web pages:** the cloud bundle gets its own `slim-web/` overlays — a new
**Groceryslim** landing page (`public/index.html` — two app cards, AGPL footer,
no CoPOS card) and landing stylesheet (`public/landing.css`), a slim service
worker (`public/sw.js`, shell `groceryslim-shell-v27`), and slim-branded titles
and nav for the `/spoilage/` and `/inventory/` pages. The CoPOS web area is
removed outright: `public/co-pos/**`, `src/copos_*.js`, the `/api/copos/*`
routes and imports in `src/index.js`, CoPOS page labels, CoPOS migrations
(`0010`, `0012`) and CoPOS web tests. See
`apps/spoilage-tracker/web/README.md` for the full list and deploy steps.

## Keeping this repo in sync while developing the individual repos

Your two individual repos remain the source of truth — keep developing them as
usual, then run from this repo root:

```bash
python3 scripts/sync_from_upstream.py          # sync tracked files + audit
python3 scripts/sync_from_upstream.py --check  # CI/drift check, writes nothing
```

The sync reads each upstream's *tracked* files at its **committed HEAD**
(`git ls-files`, content via `git show HEAD:<file>`), copies them into
`apps/<name>/`, applies the exclusion and redaction rules in
`scripts/sync_rules.json`, injects the shared `LICENSE` into both snapshots,
removes files that were synced before but are gone upstream, refreshes
`upstream.lock.json` and `.sync-manifest.json`, then runs the audit. Uncommitted
work-in-progress edits and untracked files stay out of the snapshot so it is
reproducible and always testable — commit your work in the individual repos
first, then sync. (Pass `--worktree` if you deliberately want uncommitted edits
included.) By default the repos are expected as siblings
(`../barcode-inventory`, `../spoilage-tracker`); use `--source-root <dir>`
elsewhere.

**Rule:** never make a real app-code change only inside `apps/…` — the next
sync overwrites it from upstream. Make app changes in the individual repos;
put monorepo-only work (future `suite/` hub, packaging and installer files)
outside `apps/` or in overlay files not listed in `.sync-manifest.json` (such
as the clean `apps/spoilage-tracker/web/README.md`).

## What gets stripped on every sync

- **Excluded paths:** internal dev logs (`HANDOFF.md`), the upstream cloud
  deployment diary (`web/README.md`, replaced here by a short clean README),
  `node_modules`, `backups/`, `databases/`, `seed.sql`, all database /
  spreadsheet files (`*.db*`, `*.sqlite*`, `*.xlsx` except the synthetic web
  test fixture), and every real config/secret file (`.env`,
  `.brevo-api-key`, `.cloudflare-dns-token`, `cloud-sync.json`,
  `spoilage-mail.json`, `spoilage-sync.json`, `workflow-session.json`,
  `copos-mapping.json`). The `*.example.json` templates are kept.
- **Redactions** (`scripts/sync_rules.json`): the author's email, username,
  personal domain and GitHub handle become placeholders; deployment UUIDs
  become `REDACTED-DEPLOYMENT-ID`; the old project/brand name and store aisle
  name become generic; service/cache names are renamed to `spoilage-tracker*`.
- **Placeholder hosts use `.invalid` (RFC 2606)** so they can never resolve.
  The default cloud/workflow URLs in `cloud_sync.py` and `workflow_client.py`
  point to `https://store.example.invalid`, so an unconfigured local-only
  install never calls anyone's deployment.
- **Web/POS stripping (Groceryslim-only):** excluded — `web/public/co-pos/**`,
  `web/src/copos_*.js`, `web/tests/copos*.test.mjs`, the synthetic
  `tests/fixtures/copos-itemdb.xlsx`, `migrations/0010_copos.sql`,
  `migrations/0012_drop_copos_from_main.sql`, desktop
  `copos_populate_qt.py` / `test_copos_populate_port.py`; redacted — CoPOS nav
  links,
  titles/nav rebranded to Groceryslim, `/api/copos/*` imports/routes in
  `src/index.js`, CoPOS page labels; overridden — `web/public/index.html`,
  `web/public/landing.css`, `web/public/sw.js` from `slim-web/` plus the
  POS-free desktop files in `slim-overrides/`;
  `web/wrangler.toml` from `templates/wrangler.toml` (single D1 database,
  `workers_dev = true`, placeholder id). The upstream “Populate from CoPOS…”
  commits are dropped with a reverse 3-way apply (`strip_changes`) so later
  upstream commits on the same files survive; conflicted files are resolved
  from `strip-resolutions/` (kept POS-free, latest features retained).
- `wrangler.toml` is generated from `templates/wrangler.toml`: no custom
  domain routes, `workers_dev = true`, placeholder D1 id.

Audit standalone any time: `python3 scripts/audit_clean.py` (exit 1 on any
identifier, data file or secret).

## Analytics Dashboard (2027-01-01 — latest, upstream only — CoPOS stripped)

Upstream spoilage-tracker adds read-only `/api/analytics` and web bridge Analytics tab; copos-bridge adds desktop analytics engine, Qt/Tk tabs and CLI `analytics`. Slim excludes `web/src/analytics.js` (public CoPOS libs stripped; no migration). Tests upstream web **203/203**, bridge **95/95** + integration **1/1** + Qt **52/52**; slim web **120/120**; ad-block-safe bridge hardening (`business_metrics.js`, default-visible login, boot guard, `/api/report-summary` alias); audit OK + sync UP TO DATE; upstream lock updated (`spoilage-tracker 42a7361`, `copos-bridge c6d42a7`); shell **`spoilage-tracker-shell-v99`**. No production rows modified.

## Full repo code audit (2027-01-01)

All suites were re-run after the Replenishment/Scenario waves and audit fixes: web **200/200**, copos-bridge **93/93** + integration **1/1**, bridge Qt **51/51**, barcode inventory **185/185** Tk / **199/199** Qt / **55/55** suiteqt, spoilage **74/74** Tk / **59/59** Qt / **54/54** suiteqt, copos-sim **47/47** Tk / **40/40** Qt / **54/54** suiteqt; staging `pyside6-conversion` `run_tests.sh` exit 0; this monorepo audit OK + sync UP TO DATE; slim web **120/120**. Audit fixes: Python `jsnum.py` JS-compatible half-up rounding parity across scenario/replenishment/sell-by/price-sync/count-reconcile/daily-close, normalized spoilage-lot remaining handling, canonical recent movement keys, and public-doc/example-config redaction of leaked deployment IDs/emails. Live `/api/health` 200, shell **`spoilage-tracker-shell-v93`**, unauth new APIs 401, D1 tables/columns for migrations 0025–0028 verified present, no production rows changed. Second independent audit pass: hardened ops-ledger sync/record and DQ dismiss/restore permissions, aisle-restricted filtering on shared catalog/new read APIs, mapping-registry validation/non-destructive replace, CSV formula guards, scenario UI guards, LIKE escaping and DQ sync race handling; aligned desktop/web PLU matching, inactive-item filtering, null-quantity lot handling, zero-price fallback, margin formula, strict UTC dates and count-export rounding; regression assertions added.

## Latest snapshot wave (2026-12-31)

- **Audit sync (2027-01-01, upstream only — CoPOS stripped):** upstream spoilage `099f866`, barcode `fcc3099`, copos-bridge `b0fd514`, copos-sim `967760b`, pyside6 `37f2a39`; public docs/example configs scrubbed of deployment IDs/emails; Python `jsnum.py` parity rounding lives in the bridge app (stripped from slim); slim tests **120/120**, audit OK, sync UP TO DATE.
- **Replenishment & Par Suggestions sync (2026-12-31, upstream only — CoPOS stripped):** upstream spoilage-tracker adds read-only `par-v1` replenishment API `GET /api/replenishment` and web Replenish tab (inventory + spoilage + CoPOS movement/sales/prices + fallback inventory-only, vendor rollup, JSON/CSV); copos-bridge adds mirrored `replenishment.py`, Qt/Tk Replenish tabs, CLI `replenish`. Slim excludes `web/src/replenishment.js` (public CoPOS libs stripped; no migration); slim web tests **120/120**.
- **Scenario Lab sync (2026-12-31, upstream only — CoPOS stripped):** upstream spoilage-tracker `2499eaf` adds migration 0028 `scenario_lab_runs`, read-only linear-v1 projection APIs (`/api/scenario-lab`, `/preview`, `/save`, `/runs`), web Scenario Lab tab (shared saved runs/load/delete/JSON/CSV); copos-bridge `fbd0075` adds local projection engine, Qt/Tk Scenario Lab preview/export, CLI `scenario`. Slim excludes `web/src/scenario_lab.js` and `migrations/0028_scenario_lab.sql` (public CoPOS libs stripped); UI shell-cache test regex generalized; slim web tests **120/120**; upstream spoilage `c200d4f`, barcode `c3689a8`, copos-bridge `fbd0075`, copos-sim `bc95d64`, pyside6-conversion `af2d492`.
- **Unified Operations Ledger sync (2026-12-31, upstream only — CoPOS stripped):** upstream spoilage-tracker `8842712` adds migration 0027 `ops_ledger`, real-time `activity_log` dual-write via dynamic core import (safe when excluded), `/api/ops-ledger` filters/pagination/summary/CSV, `/sync` idempotent backfill, `/record` explicit events, web Ops Ledger tab; copos-bridge `00e11a4` adds local audit preview engine, Qt/Tk Ops Ledger tab, CLI `ops-ledger`. Slim excludes `web/src/ops_ledger.js`, `web/src/ops_ledger_core.js`, `migrations/0027_ops_ledger.sql`; slim web tests **120/120**; upstream spoilage `8842712`, barcode `c3689a8`, copos-bridge `00e11a4`, copos-sim `bc95d64`, pyside6-conversion `af2d492`.
- **Data-Quality Work Inbox sync (2026-12-31, upstream only — CoPOS stripped):** upstream spoilage-tracker `a2573cc` adds migration 0026 (workflow task source/dedupe columns + dismissals), `/api/data-quality/inbox` APIs and web Work Inbox tab; copos-bridge `a06a7b5` adds local findings engine, CLI `data-quality`, Qt/Tk Work Inbox preview/export. Shared `workflow.js` gains default-safe source fields; slim excludes `web/src/data_quality_inbox.js` and `migrations/0026_data_quality_inbox.sql`; slim tests web **120/120** (workflow tests unchanged), shell `groceryslim-shell-v28`; upstream spoilage `a2573cc`, barcode `c3689a8`, copos-bridge `a06a7b5`, copos-sim `bc95d64`, pyside6-conversion `af2d492`.
- **Shared Mapping Registry sync (2026-12-31, upstream only — CoPOS stripped):** upstream spoilage-tracker `fad72fa` adds D1 migration 0025 + `/api/mapping-registry` + web Registry tab + registry alias matching/provenance; copos-bridge `7a15de2` adds `mapping_registry.py`, Qt/Tk Registry tab, CLI `registry` and matching integration. Slim rules exclude `web/src/mapping_registry.js` and `migrations/0025_mapping_registry.sql`; upstream `price_batches.js` now dynamic-imports provenance safely so POS-free slim still passes (tests web **120/120**; slim shell `groceryslim-shell-v28`; upstream spoilage `fad72fa`, barcode `c3689a8`, copos-bridge `7a15de2`, copos-sim `bc95d64`, pyside6-conversion `af2d492`).
- **Count Reconciliation + Price Sync sync (2026-12-31, upstream only — CoPOS stripped):** upstream spoilage-tracker `9b2ac70` adds web bridge Counts + Price Sync tabs, `src/count_reconcile.js`, `src/price_sync.js`, pure `counts_reconcile.js`/`price_sync.js`, reason-gated counts apply with Spoilage mirror and IPTMP price export; copos-bridge `47b3820` adds `count_reconcile.py`, `price_sync.py`, Qt/Tk Counts + Price Sync tabs and CLI, plus the CoPOS-has-no-working-inventory guardrail (CoPOS QOH reference-only, Qty import unchecked by default; Barcode Inventory owns real counts). `web/src/count_reconcile.js` and `web/src/price_sync.js` added to slim `exclude_globs` alongside `sell_by_risk.js`/CoPOS strips; slim code/assets unchanged (shell `groceryslim-shell-v28`; slim tests web **120/120**; upstream spoilage `9b2ac70`, barcode `c3689a8`, copos-bridge `47b3820`, copos-sim `bc95d64`, pyside6-conversion `af2d492`).
- **Daily Close + Sell-By Risk sync (2026-12-31, upstream only — CoPOS stripped):** upstream spoilage-tracker `b22e42e` adds the web bridge Daily Close / Sell-By Risk tabs, COPOS_DB daily-close source, Qty Spoiled reconciliation and sell-by risk API; copos-bridge `124d4bd` adds the Qt/Tk tabs, `daily_close.py`/`sell_by.py` and CLI. `web/src/sell_by_risk.js` is added to `exclude_globs` alongside the existing CoPOS strip rules so slim remains CoPOS-free; slim code/assets unchanged (shell `groceryslim-shell-v28`; slim tests web **120/120**; upstream spoilage `b22e42e`, barcode `c3689a8`, copos-bridge `124d4bd`, copos-sim `bc95d64`, pyside6-conversion `af2d492`).
- **CoPOS sim/bridge fidelity wave (upstream only — stripped from slim):** upstream spoilage-tracker `c7b92e4` adds the CoPOS 4.4 reference screens, identical key commands (`F10`, `.v`, `.o`, `ON`, `13`/Controller, `.q`), 3.21 Daily Sales Movement export, 10.10 App↔CoPOS audit, and spoilage-expiry export; copos-sim `bc95d64` and copos-bridge `1675195` carry the desktop parity and expiry mapping. All `/co-pos/**`, `src/copos_*.js`, CoPOS tests/migrations and desktop CoPOS apps are stripped from this snapshot as designed, so slim code/assets are unchanged (shell remains `groceryslim-shell-v28`; slim tests: web **120/120**, barcode Tk **176/176**, barcode Qt **178/178**, spoilage Tk **74/74**, spoilage Qt **59/59**; upstream spoilage `c7b92e4`, barcode `c3689a8`, copos-bridge `1675195`, copos-sim `bc95d64`, pyside6-conversion `af2d492`).

## Latest snapshot wave (2026-12-30)

- **Unknown-product handoff quick add (2026-12-30 — latest):** **Open Barcode Inventory** from the unknown-product dialog (`/inventory/?add=UPC` web, `--add-upc` desktop) now opens a minimal quick-add flow: a database dropdown starting at **Select database…** with **Add product** disabled until an aisle is chosen, a confirmation dialog, then a qty-0/no-details placeholder add that queues the online lookup, switches to the chosen database, and keeps the new row visible so you can see whether it was found automatically (no item edit dialog; requires `canCreateProducts` + `canWriteInventory` and a writable aisle). Slim shell `groceryslim-shell-v28`; slim tests: web **120/120**, barcode Tk **176/176**, barcode Qt **178/178**, spoilage Tk **74/74**, spoilage Qt **59/59**; upstream spoilage `bab950a`, barcode `c3689a8`, copos-bridge `b8be9d8`, copos-sim `3b6f8e0`, pyside6-conversion `af2d492`.
- **Unknown-product dialog + granular permissions (2026-12-30):** spoilage scans of unknown UPCs open the Barcode Inventory add handoff dialog (web → `/inventory/?add=UPC`; local Qt/Tk → `--add-upc`), with Cancel and permission-aware open button. Workflow Users dialog (web + Qt/Tk) has the 27-permission Admin/Manager/Staff/Read-only catalog with per-user overrides (D1 migration `0024_user_permissions.sql`), and server/desktop enforce create/remove/reset/metadata/import/audit/spoilage/price-batch/category-change permissions. Slim shell `groceryslim-shell-v27`; slim tests: web **119/119**, barcode Tk **176/176**, barcode Qt **176/176**, spoilage Qt **59/59**; upstream spoilage `7880c38`, barcode-inventory `266dd49`, copos-bridge `19814b3`, copos-sim `3b6f8e0`, pyside6-conversion `7e763b2`.
- **Alphabetical database dropdowns (2026-12-29 — latest):** database labels are sorted case-insensitively in every Qt/Tk dropdown/menu (inventory, spoilage, simulator/bridge) and every web DB/source list query, so selectors are A–Z regardless of saved `order.json`/`sort_order` (Edit databases reorder list still reflects manual order). Duplicate data-quality cleanup keeps the aisle-first keeper and multi-select batch delete; the movement Default-new check includes PLU aliases across every aisle DB. Slim tests: Tk **176/176**, Qt **176/176** (inventory) / **59/59** (spoilage), web **115/115**; shell `groceryslim-shell-v27`; upstream `f3bc1db` (spoilage), `9cafa30` (barcode-inventory), `98aacf7` (copos-bridge), `bcae4fe` (copos-sim).
- **Back-stocker (web-only, 2026-12-29):** the `/spoilage/` mode toggle now has a third **Back-stocker** button — scan a UPC, answer **How many did you stock on the shelf?** (backstock goes down by that amount; total fixed, Barcode Inventory untouched), save via `POST /api/expirations/backstock-move` (`move: N`); stripped panel hides toolbar/filters/dashboard/table/activity; slim shell `groceryslim-shell-v27`; web tests **114/114** (slim).
- **Daily movement shelf-first (2026-12-29):** movement import/apply (desktop Qt/Tk/CLI and web Worker) takes Qty Sold / Qty Spoiled out of shelf stock first and then backstock, using the Spoilage Tracker's current tracked shelf/back split when it agrees with the inventory total (e.g. after Back-stocker moves); inventory rows and spoilage lots end aligned. Tests: **69/69**, web **160/160** / slim **114/114**.
- **Negative stock in every aisle DB (2026-12-29):** movement matching prefers the proper aisle database over a stale Default duplicate (Default stays staging for unmatched sales sorted manually), so every aisle database receives movement updates and can go negative (shelf stock first, then backstock). Tests: copos-bridge **70/70**, web **161/161**, slim **114/114**; slim shell `groceryslim-shell-v27`.
- **Inventory/spoilage parity and mobile UX (updated):** inventory web gains desktop-ordered controls, selected-row bulk category, manual add, +1/−1 Qty and reset audit marks; spoilage web aligns Data menu/hidden thrown-away counts, restores the two-button **Delivery check-in** / **Inventory check** mode toggle, and lays out the Inventory-check total step (Back + Cancel check row, full-width blue Continue below) and lots step (Remove last + Cancel check row, full-width blue Add lot below) with exactly one Cancel check per step. Upstream spoilage-tracker `6496841`; shell `groceryslim-shell-v27`; web 114/114 and inventory Qt 176/176 and web 115/115 in the latest run.

## Linux `.deb` package (desktop edition)

`packaging/` builds a self-contained Debian/Ubuntu package for the desktop
edition — read-only app sources, launcher/setup model/PySide6 setup wizard,
menu entries, icons and docs:

```bash
packaging/build_deb.sh                        # -> dist/groceryslim_0.2.2_all.deb
sudo apt install ./dist/groceryslim_0.2.2_all.deb
```

`packaging/build_deb.sh --install` builds and installs in one step (needs
`dpkg-deb`, from the standard Debian tooling; optional `desktop-file-validate`
and `appstreamcli`).

- **Depends:** `python3 (>= 3.10)`, `python3-pyside6.qtwidgets`, and the Qt
  X11/Wayland runtime libraries (`libegl1`, `libxkbcommon-x11-0`,
  `libxkbcommon0`, `libxcb-cursor0`, `libxcb-xinerama0`, `libxcb-icccm4`,
  `libxcb-image0`, `libxcb-keysyms1`, `libxcb-randr0`,
  `libxcb-render-util0`, `libxcb-shape0`, `libglib2.0-0t64 | libglib2.0-0`,
  `libfontconfig1`, `libdbus-1-3`); `python3-tk` is suggested for the legacy
  Tk escape hatch. The current Ubuntu `python3-pyside6.qtwidgets` is 6.10.2;
  the apps are tested against PySide6 6.12.1 (verify older distro PySide6 or
  build a vendor environment if pinning is required).
- **Installed:** read-only sources under `/opt/groceryslim/apps/`; launcher,
  `setup_model.py` and PySide6 `wizard.py` under `/usr/lib/groceryslim/`;
  commands under `/usr/bin/` (`groceryslim-inventory`, `groceryslim-spoilage`,
  `groceryslim-inventory-cli`, `groceryslim-spoilage-cli`, `groceryslim-setup`);
  application-menu entries **Barcode Inventory** and **Spoilage Tracker**;
  icons in `/usr/share/icons/hicolor/` (16–256 px PNG + SVG); docs and
  `setup-answers.example.json` in `/usr/share/doc/groceryslim/`. Full guide:
  `packaging/README.md`.
- **Data folder (code read-only, data per-user):** `~/.local/share/groceryslim/`
  (`$XDG_DATA_HOME/groceryslim`) with `databases/`, `data/spoilage.db`,
  `config/` (cloud-sync.json, spoilage-mail.json, spoilage-sync.json,
  workflow-session.json, setup.json), `backups/` and `logs/`. Tk-era data kept
  under `<data>/apps/<app>/` is snapshotted to `backups/legacy-*` and migrated
  once; the launcher passes paths to the apps via environment overrides
  (`BARCODE_DB_DIR`, `BARCODE_SYNC_CONFIG`, `SPOILAGE_STORE`,
  `SPOILAGE_REFERENCE_DIR`, `SPOILAGE_MAIL_CONFIG`, `SPOILAGE_SYNC_CONFIG`,
  `SPOILAGE_CLOUD_CONFIG`, `WORKFLOW_SESSION_PATH`).
- **First-run setup:** `groceryslim-setup --wizard` opens the PySide6 wizard
  (store profile → data folder/migration → starting catalogue fresh/demo/import
  with preview + backups → scanner check → optional local user/role → optional
  cloud sync with health check → optional email/report schedule with SMTP test
  → finish summary + open apps). All pages beyond the data folder are
  skippable. Also `groceryslim-setup --diagnostics` (redacted support summary)
  and `groceryslim-setup --non-interactive --answers FILE` (headless, same
  validation/backups/safe config merge). With no options `groceryslim-setup`
  shows paths and prepares/migrates the data folder.
- **Packaging tests (offline):** `(cd packaging && python3 -m unittest
  tests.test_launcher -q)` **13/13**; `(cd packaging && QT_QPA_PLATFORM=offscreen
  <python-with-PySide6> -m unittest tests.test_wizard -q)` **10/10**.
- **Icons:** generated from `packaging/icons/gen_icons.py` (Pillow) into
  `packaging/icons/png/<size>/` and `packaging/icons/svg/` — blue barcode tile
  for Barcode Inventory, amber clock + fresh-leaf tile for Spoilage Tracker,
  and a dark suite tile (`groceryslim`) with both for the software-center
  listing.
- **App store listing (AppStream):** the package installs an AppStream
  metainfo file under `/usr/share/metainfo/` (see `packaging/metainfo/`) with
  name, description, AGPL-3.0-or-later license, developer, suite icon,
  categories, keywords and two screenshots captured from the real desktop
  apps with synthetic demo data (`packaging/screenshots/`), so
  software centers that index AppStream metadata (GNOME Software / Discover /
  App Center with the app coming from a repository) show a proper listing.
  Note: Ubuntu App Center's **local-file `.deb` preview ignores embedded
  icons, screenshots and license** and shows a generic package page (gear
  icon, "No Screenshots", "Potentially unsafe", unknown publisher/license) —
  that is a limitation of installing a local file, not of the package; the
  installed app-menu entries and icons are correct after installation.
  Removing that warning or getting a verified store listing needs a signed
  APT repository or a Flatpak/Snap build — see `packaging/README.md`.
- **Testing overrides:** `GROCERYSLIM_APP_SRC` (install tree),
  `GROCERYSLIM_DATA` (per-user data dir), `GROCERYSLIM_LIB` (launcher dir) and
  `GROCERYSLIM_PYTHON` (interpreter, default `python3`).

## Quick start (local, no cloud)

Requires Python 3.10+ and PySide6 6.12 for the desktop GUI (install in a venv:
`python3 -m venv .venv && .venv/bin/pip install "PySide6==6.12.1"`);
`python3-tk` is needed only for the one-release legacy Tk UI
(`--legacy-tk` / `GROCERY_UI=tk`). The CLI needs no extra packages.

```bash
cd apps/barcode-inventory
python3 scanner_app.py            # PySide6 inventory scanner GUI (legacy Tk: --legacy-tk; CLI: barcode_scanner.py)

cd ../spoilage-tracker
python3 spoilage_app.py           # PySide6 spoilage tracker GUI (legacy Tk: --legacy-tk; finds ../barcode-inventory/databases)
```

A wireless HID barcode reader acts as a keyboard — no drivers. Databases are
plain SQLite files created/imported by the store in
`apps/barcode-inventory/databases/`. Import an existing catalog (or start
scanning), and the spoilage tracker picks those databases up automatically as
its reference catalogue (override with `SPOILAGE_REFERENCE_DIR`).

## Verification of this snapshot

```bash
# data layer + legacy Tk UI
(cd apps/barcode-inventory  && xvfb-run -a python3 -m unittest test_inventory)   # 176 tests
(cd apps/spoilage-tracker   && xvfb-run -a python3 -m unittest test_spoilage)    # 72 tests
(cd apps/spoilage-tracker/web && node --test tests/*.test.mjs)                    # 119 tests

# PySide6 desktop UI + shared suiteqt (needs PySide6 6.12; offscreen)
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s apps/barcode-inventory/inventory_qt/tests   # 176
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s apps/spoilage-tracker/spoilage_qt/tests     # 59
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s apps/barcode-inventory/suiteqt/tests       # 53
QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s apps/spoilage-tracker/suiteqt/tests        # 53

# packaging (Linux .deb launcher/setup wizard; 13 stdlib + 10 PySide6 tests)
(cd packaging && python3 -m unittest tests.test_launcher -q)
(cd packaging && QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests.test_wizard -q)
```

All suites pass in the snapshot after sanitization (data/Tk 176/72, Qt
176/59/53, packaging 13+10, web 119/119 including the shared UI-parity tests;
web shell `groceryslim-shell-v27`). Spoilage Tracker adds a 14-day **Trash can**
(restore deleted entries, automatic purge after 14 days) and hides fully
thrown-away entries behind a default-off **Thrown away (N)** quick filter
(like the inventory **Not found (N)** filter). Inventory Tk 176 / Qt 176 exclude the
CoPOS-only tests and include the shared scanner burst-queue + right-click
manually-populated bulk actions, the hidden/view **Not found (N)** quick chip
(+ Product ▾ toggle in the Qt app) with unknown-last sorting, **Product ▾ →
Edit quantity in bulk…** (QSpinBox up/down counter + extra confirmation dialog;
matching web number-field modal + confirm), and the same web `/inventory/`
toggle/sorting; manually populated rows count as identified in desktop
header/all-database stats + Missing info and web header/server/Sync stats;
mobile web cards force `max-width:100%` containment + ellipsis so long titles
cannot widen the page or desktop-size dialogs; all Qt dropdowns (database/category combos and
menu buttons) share one congruent bundled triangular arrow image (`suiteqt/assets/arrow-down-{light,dark}.png`; native
indicator hidden; literal `▾` stripped), and QSpinBox/QDoubleSpinBox counters
use bundled `arrow-up-{light,dark}.png` + `arrow-down-{light,dark}.png`; see `slim-overrides/` and
`strip-resolutions/` for the POS-free files. GUI tests need a display
(`xvfb-run -a` headless for Tk; Qt tests use `QT_QPA_PLATFORM=offscreen`).

## License

This repository is free software under the **GNU Affero General Public License
v3.0 or later** (`AGPL-3.0-or-later`). The full text is in [`LICENSE`](LICENSE);
the same file is copied into each `apps/<name>/LICENSE` snapshot.

- Free to use, copy, modify, self-host and redistribute — no fee, no
  permission needed, no restriction on commercial use.
- If you distribute a modified version, or let other people use a modified
  version over a network (relevant to the web apps), you must make the modified
  source available under the same license (AGPL §13).
- No warranty. Published releases stay under the AGPL — nobody who receives a
  copy can close it or relicense it.

Third-party assets under `apps/spoilage-tracker/web/public/vendor/` are
MIT-licensed by their authors (see the `LICENSE-*.txt` files there).

## Next steps

Phase 0 packaging code work is next: a relocatable data-root/config helper
(`suite/`) with env wiring into both apps, a read-only-app-dir smoke test, and
a POS-free `wrangler.toml` deploy path; then the Linux installer (PyInstaller
+ AppImage/`.deb`) and first-run wizard. See the packaging research notes in
the parent workspace for the full plan.
