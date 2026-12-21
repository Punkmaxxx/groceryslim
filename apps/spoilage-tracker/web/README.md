# Groceryslim cloud app — Cloudflare Worker + D1 + PWA

Optional web edition of **Groceryslim**, the POS-free inventory + spoilage kit.
One Cloudflare Worker and one D1 database serve two apps under a shared login
session and the shared inventory catalog:

- `/` — Groceryslim landing page (two app cards: Spoilage Tracker, Barcode Inventory)
- `/spoilage/` — Spoilage Tracker web UI (scan, expiry popup, status table, report, export)
- `/inventory/` — Barcode Inventory web UI (labeled databases, lookup queue, audit, sync, data quality, workflow, price batches, category changes)

**No point-of-sale integration:** the upstream CoPOS web area (`/co-pos/`
pages, `/api/copos/*` routes, `copos_*` modules, the separate CoPOS database
and migrations `0010`/`0012`) is removed from this snapshot.

> This is the clean slim README for the monorepo. The upstream repo keeps a
> long deployment diary that is intentionally not copied here.

## Slim-specific webpages and overrides

`scripts/sync_from_upstream.py` generates the web bundle from the upstream
`spoilage-tracker/web/` snapshot, then applies Groceryslim-specific overrides
from `slim-web/` (mappings live in `scripts/sync_rules.json`):

| Output file | Slim change |
|---|---|
| `public/index.html` | New **Groceryslim** landing page — two app cards, POS-free copy, AGPL footer (no CoPOS card, no `/co-pos/` link) |
| `public/landing.css` | Slim landing styles (pill badge, two-card grid, footer) |
| `public/sw.js` | Slim service-worker shell `groceryslim-shell-v1`; pre-caches only the slim pages/assets (no `/co-pos/`) |
| `public/spoilage/index.html`, `public/inventory/index.html` | Titles and nav rebranded to **Groceryslim** (`Spoilage Tracker — Groceryslim`, `Barcode Inventory — Groceryslim`); CoPOS nav links removed |
| `src/index.js` | CoPOS imports and the `/api/copos/*` route block removed |
| `src/access_log.js` | CoPOS page labels removed |
| `tests/access-log.test.mjs` | CoPOS page-label assertion removed |

Excluded from the slim web bundle entirely: `public/co-pos/**`,
`src/copos_*.js`, `tests/copos*.test.mjs`, `tests/fixtures/copos-itemdb.xlsx`,
`migrations/0010_copos.sql`, `migrations/0012_drop_copos_from_main.sql`.
The “Populate from CoPOS…” feature commit is also stripped (`strip_changes` in
`sync_rules.json`).

## Contents

| Path | Purpose |
|---|---|
| `src/` | Worker API (ES modules: `index.js` router, `users.js` auth, `spoilage.js`, `inventory*.js`, `sync.js`, `workflow.js`, `price_batches.js`, `category_changes.js`, `daily_email.js`, …) |
| `public/` | Static PWA front-ends (slim landing page, `/spoilage/`, `/inventory/`), service worker `sw.js`, vendored barcode scanner libs |
| `migrations/0001…0016_*.sql` | D1 schema, applied in order (skip `0010`/`0012`, not shipped here) |
| `tests/` | Node test suite (`node --test tests/*.test.mjs`) |
| `package.json` / `package-lock.json` | Pins the `wrangler` CLI; no bundler or runtime deps |
| `wrangler.toml` | Generated from `templates/wrangler.toml`: one D1 binding `DB`, `workers_dev = true`, placeholder database id |

## Deploying your own copy

1. Install Node 20+ and run `npm ci` here.
2. `npx wrangler login` (or set `CLOUDFLARE_API_TOKEN`).
3. Create one database and paste its id into `wrangler.toml`:
   `npx wrangler d1 create groceryslim-db` → replace
   `REPLACE_WITH_MAIN_D1_DATABASE_ID` (binding `DB`, `database_name = "groceryslim-db"`).
4. Apply the migrations that ship here in order, e.g.
   `npx wrangler d1 execute groceryslim-db --remote --file migrations/0001_init.sql`
   for `0001`–`0009`, `0011`, `0013`–`0016` (`0010` and `0012` were CoPOS-only
   and are not included).
5. Create the first admin account (see `src/users.js` for the password hash
   format) or set the legacy `APP_PASSWORD` secret, and install the Worker
   secrets: `APP_PASSWORD`, `SESSION_SECRET`, `SYNC_TOKEN`, `CRON_SECRET`,
   `DAILY_EMAIL_TO` (plus `BREVO_API_KEY` for the daily email sender).
6. Import/seed your store's database, then `npm run deploy`.
7. Optional custom domain: set `workers_dev = false`, uncomment the route in
   `wrangler.toml` with your own host, redeploy.

## Tests

```bash
node --test tests/*.test.mjs
```
