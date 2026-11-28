# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

Python dependencies are managed with `uv` (Python >= 3.13, see `.python-version`). The Angular app in `web/` needs Node 24 (`web/.node-version`); on this machine Node 24 comes from fnm, so run npm/ng as `fnm exec --using=24 -- npm.cmd ...` / `npx.cmd ng ...` (fnm on Windows doesn't resolve `.cmd` shims).

Postgres runs in Docker: `cp .env.example .env` (sets `DATABASE_URL`), then `docker compose up -d` (Postgres 17 on 127.0.0.1:5432, named volume). Python tests need it running.

```bash
uv sync                                   # install Python deps into .venv
cd web && npm ci && npm run build         # build the UI into web/dist/web/browser
uv run personal-finance                   # migrate the DB, serve API + built UI on http://127.0.0.1:8000, open the browser (--port, --no-browser)
uv run alembic revision --autogenerate -m "msg"  # new migration (alembic.ini, personal_finance/db/migrations/)
uv run uvicorn personal_finance.api.main:create_app --factory --reload  # API only, with reload; does NOT migrate: after schema changes run `uv run alembic upgrade head` (or `personal-finance` once)
cd web && npm start                       # Angular dev server on :4200, proxies /api to :8000
uv run python -m unittest discover tests  # all Python tests
uv run python -m unittest tests.test_basic.TestPersonalFinanceData.test_create_accounts  # single test
cd web && npx ng test --watch=false       # Angular unit tests (Vitest)
uv run python debug.py --workbook data/demo_data.xlsx  # print each stage of the data pipeline
```

There is no linter or formatter configured for Python (`web/` has Prettier settings). Python tests use `unittest` and must be run from the repo root because they load `data/demo_data.xlsx` via a relative path. Tests are offline (price fetching is stubbed in `tests/offline_prices.py`) but need Postgres: they use a separate `personal_finance_test` database, and `tests/db_support.py` refuses any database whose name doesn't end in `_test`. While the server runs, the OpenAPI docs are at `http://127.0.0.1:8000/docs`.

## Architecture

A local, single-user web app: an Angular UI (`web/`) talks to a FastAPI server (`personal_finance/api/`) that wraps a plain-Python package (`personal_finance/`). Data lives in Postgres as Books with versioned history; the user creates a Book from an Excel workbook. Design and decisions: `docs/specs/2026-10-11-angular-ui-design.md` (UI) and `docs/specs/2026-11-28-books-design.md` (Books).

The repo is generic: never reference real banks, accounts or holdings. Use fictional names only in code, tests, demo data, docs and config.

### Workbook format (actual, as read by the code)

Parsed in `personal_finance/data.py`:

- **`Accounts`** sheet: columns `Account id, Bank, Type, Currency, Covered from, Covered to` (the coverage columns are optional in the shared Pandera schema, but `books/seed.py` requires them, checks `Covered from <= Covered to`, a `Closed date` not after `Covered to`, and every entry inside the period), plus optional `Account number`, `Status` and `Closed date`. `Account.status` is derived, not read: an account is `Closed` iff it resolves a `closed_date` (explicit `Closed date`, or the last balance entry when `Status` is `Closed` without a date). `calculate_balance` sets the balance to 0 after `closed_date`.
- **One sheet per account**, named exactly after its `Account id`, with `Date, Balance, Transaction number`. Dates are parsed `dayfirst=True`; a blank/invalid date raises `ValueError` naming the Excel row.
- Optional **`Holdings`** sheet: `Date, Full name, ISIN, YF name, Transaction type, Shares, Price, Amount` (one row per buy/sell; sells have negative shares).

All column headers are normalized to snake_case via `normalize_column_names` before use. Every sheet is then validated against a Pandera schema in `personal_finance/schemas.py` (`validate_sheet`, lazy mode). Failures raise `WorkbookValidationError`, a `ValueError` subclass that the Book endpoints return as a 422 whose `detail` the new-book page lists line by line. Messages use the human header and the one-based Excel row, which relies on keeping the original `read_excel` index (only fully empty rows are dropped). Add new required columns or allowed values to the schemas there. Excel is read with `engine='calamine'`. `data/demo_data.xlsx` is the reference example.

### Data flow

1. A Book is a row in Postgres (`personal_finance/db/tables.py`; `uv run personal-finance` (`api.main.main`) runs the Alembic migrations in `db/migrate.py` before serving, and exits with a hint if Postgres isn't reachable; `create_app` alone doesn't migrate) with an append-only list of updates; `books/repository.py` reads and writes them. `POST /api/books/from-workbook` (`api/books_routes.py`) parses the workbook (`data.read_workbook`), turns it into Book content (`books/seed.py`) and builds the dashboard version from that content (`books/version.py`, which converts content back to sheets with `books/sheets.py`) before the Book exists, so anything the pipeline rejects is a 422 and leaves no Book; only then is the Book created, seeded, and the built version cached as update 1. Seeding creates one `BlockRecord` per account from `Covered from`/`Covered to` (accounts made from Holdings are covered from first to last trade). Seeding folds the `Holdings` sheet into accounts: rows matching a trade row in a cash account attach to it, the rest go to `<Account> - Stocks` (or `Investments`), and a summary reports both. Hand edits add updates (below); workbook-as-update and bank imports come later (see the Books specs). Undo only removes the latest update, and `seq` is never reused.
2. A version is the Book's content up to update `n` (`books/content.py`, `books/version.py`). `build_version` ends the version on its update's date (`as_of`): balances, prices and coverage all stop there. The version carries each account's blocks (`Version.coverage`, with vintage). It builds the `AccountList` (a `UserDict` of `account_id -> Account`; each `Account` re-validates its `transactions` against `BALANCES_SCHEMA`), and `holdings.get_historical_holdings` adds `valuation` and per-asset `<name>_valuation`, `<name>_invested` and unrealized-P&L columns from the trades (average-cost method; `balance` = invested cost basis).
3. `AccountList.calculate_balances()` computes a daily forward-filled balance per account (last transaction of each day = the one with the highest `transaction_number`) and merges them into `merged_balances`: a daily `DatetimeIndex` frame with one column per account plus `total`.
4. `api/versions.py` (`VersionCache`) caches built versions. Dashboard routes in `api/routes.py` live under `/api/books/{book}/versions/{n}/`. Endpoints are sync `def` so pandas and price fetching run in the thread pool.
5. `GET .../accounts` returns per-account facts from `personal_finance/account_stats.py` (Accounts tab table): changes and averages use the daily `merged_balances`; lowest/highest and largest increase/decrease use the recorded entries (consecutive differences); each account also gets coverage facts (`covered_through`, `gaps`, `gap_days`, `assumed`, `flag`): an active account is flagged `gaps`, `behind` (covered through before the version's `as_of`) or `gaps_behind`; closed accounts are never flagged. `GET .../coverage` returns the blocks per account, `charts/coverage` the timelines and `charts/account-coverage` one account's (`figures/coverage.py`); the summary has `accounts_with_gaps` and `accounts_behind`, and `charts/account-line` shades uncovered periods. The account detail panels use `GET /entries?account=` (`account_entries`), `charts/account-flows` and `charts/account-activity` (`figures/account_detail.py`), and `charts/account-line?smooth=`. These take a real account id; "total" is a 422 except on `account-line`. Heatmaps marked `meta="sequential"` get a one-hue scale per theme from the frontend (`SEQUENTIAL` in `figures/colors.py` must match `chart-theme.ts`).
6. Each chart endpoint calls a Plotly builder in `personal_finance/figures/` and returns `fig.to_json()` with `template="none"`; the frontend owns the theme. Headline KPIs and the list of still-held tickers come from `personal_finance/summary.py`. Gain/loss colours live in `figures/colors.py`. All charts are Plotly; there is no matplotlib code.

### Editing (Phase 2, `docs/specs/2026-11-28-books-phase2-design.md`)

- Edits are pure functions in `books/edit_accounts.py` and `books/edit_entries.py` that take `BookRows` (`repository.load_rows`: the open rows with their ids, plus the latest `seq`) and return a `books/editing.Change` (`kind`, `summary`, rows to `add`, rows to `close`). `editing.preview` applies a Change to the rows without saving. Untouched entries are never rewritten (no close and re-add), entries are numbered per date by `number_entries`, and fields are validated only for new or changed items. They raise `EditInvalid` (a list of `(loc, msg)`) or `NeedsConfirmation` (deleting an account that has entries without `with_entries`).
- `api/edit_routes.py` `_save` loads the rows, compares the request's `base_update` with the latest `seq`, computes the Change, builds the previewed version (`build_version`) so anything the pipeline rejects is a 422 and saves nothing, then `apply_update(..., expected_latest=base_update)` re-checks under the Book lock (`StaleUpdate`). Endpoints (all under `/api/books/{book}`): `GET/POST accounts`, `PUT accounts/order`, `PATCH/DELETE accounts/{uid}`, `GET/PUT accounts/{uid}/entries`, `GET/PUT tickers`. Reads return `base_update`; writes return 201 `UpdateInfo`.
- 409: `StaleUpdate` (the Book changed since `base_update`) or `NeedsConfirmation`, both `{detail: string}`. 422: `{detail: [{loc, msg}]}` from `EditInvalid` (account fields are nested under `account`); entry dates must be naive, so time zones are rejected. Handlers are in `api/main.py`.
- A version leaves out accounts without entries (`version.py`/`sheets.py`); a Book with none at all fails to build with "No account has entries yet.". Accounts are keyed by `account_uid` (`account_uids` in the sheets).

### Coverage (Phase 3, `docs/specs/2026-11-28-books-coverage-design.md`)

- Coverage blocks (`blocks` table, migration `0002_blocks.py`, `BlockRecord`, `BookContent.blocks`) are versioned like other rows. A block is a period with complete data for an account; `assumed` marks the ones the migration made for existing Books (first to last entry). The repository fills each block's `vintage` (the `as_of` of the update that added it) when reading.
- `books/coverage.py` is pure: `place_block` (new block plus trimmed remainders, ids to close), `gaps`, `covered_through`, `uncovered_ranges`, `entries_outside`. `books/edit_coverage.declare_coverage` is the Change behind `POST /accounts/{uid}/coverage`; overlapping coverage or entries needs `confirm` (else `NeedsConfirmation`) and removes the entries in the period. `edit_entries` takes optional `covered_from`/`covered_to` and extends coverage when entries go past `covered_through`. `_save` rejects (422) any write that leaves entries outside coverage. `GET accounts/{uid}/entries` also returns `blocks` and `covered_through`, and the accounts list carries the coverage fields.
- Coverage charts colour blocks by numeric vintage rank on the `SEQUENTIAL` scale (`meta="sequential"`, `marker.color` = rank); gaps use `NEGATIVE`, behind uses `OTHER`.

### API conventions

- Book management is under `/api/books` (list, create, `from-workbook`, rename/delete, `updates` (list only), `updates/{seq}/undo`, `updates/{seq}/file`), and hand edits are in `api/edit_routes.py` (see Editing); the dashboard is under `/api/books/{book}/versions/{n}/`. 404 is reserved for an unknown Book (the UI's `bookGoneInterceptor` then sends the user to the Books list). 409 means an undone or missing version, a version whose content the pipeline can't build, undo of a non-latest update, a missing stored file, declaring coverage that overlaps existing coverage or entries without `confirm`, or holdings charts on a version without current holdings. 422 is bad input or an invalid workbook; 503 means prices couldn't be downloaded.
- `create_app(frontend_dir=...)` serves `web/dist/web/browser` with an `index.html` fallback for deep links; with no build it serves a short "run npm run build" page. Tests pass `frontend_dir=None`.
- The yfinance download for the holdings analysis charts is cached per ticker set and day in `figures/holdings_analysis.py` (`_PRICE_CACHE`); tests clear it and patch `yf.download`.

### Frontend (`web/`)

Angular 22 (standalone components, signals, zoneless) with Angular Material 3. `BookService` holds the current Book and version in signals and builds versioned request URLs (`request(path, params)`); `bookResolver` loads them from the route (a version that can't be loaded, other than a deleted Book, opens History with the reason, except that the Manage pages, which need no version, open anyway); `guardAsResolver` runs guards after it, and `leaveBookGuard` clears the state when leaving a Book. After an undo, History and "Go to latest" load the latest version through `BookService.showLatest`, since the URL often doesn't change. The shell in `app.html` is a `mat-sidenav` with hierarchical groups (Dashboard, History, Manage; a drawer on narrow screens) that replaces the tabs and the Manage dropdown. Pages: books list (with "New empty Book"), new-book, history (updates, undo, empty state), the dashboard pages (Overview, Accounts, Coverage, Investments, Transactions), and the Manage pages (`manage-accounts`, `entries-editor`, `tickers`), reached from the Manage group in `app.html` (latest version only) and the Accounts tab's "Edit entries" link. `core/api.service.ts` wraps the edit endpoints; editors send `base_update`, and `BookService.afterSave` reloads the latest version after a save. `unsaved-changes.guard.ts` guards leaving a dirty editor, `core/route-param.ts` reads route params, and `toNaiveIso` (`shared/dates.ts`) formats dates as naive ISO datetimes as the API requires; a version picker and a read-only banner appear on past versions. Pages fetch with `httpResource`. `<app-plot>` lazy-loads `plotly.js-dist-min` (pinned to 3.3.1, the plotly.js version the Python `plotly` package targets; keep them in step) and merges `themedLayout()` from `shared/chart-theme.ts`, which holds the validated categorical palette and chart chrome per theme. `<app-chart-card>` wraps a chart with loading/error states. The Transactions tab uses AG Grid. Light/dark is `ThemeService` setting `color-scheme` on `<html>`; Material's tokens follow via `light-dark()`.

### Price fetching and side-effect files

`get_historical_holdings` fetches daily close prices per ISIN only for dates where shares are held:
- Primary source is yfinance using the `yf_name` column; prices are converted to GBP (GBp is divided by 100, other currencies use `<CCY>GBP=X` FX rates).
- Fallback is EODHD by ISIN, which needs `EODHD_API_KEY` in a `.env` file.
- Remaining gaps fall back to the transaction price (cost basis).
- Results, including NaN markers for dates that could not be fetched, are cached in `price_cache.csv` in the repo root (`personal_finance.paths.PROJECT_ROOT`; tests stub fetching instead). Delete rows from it to force a refetch. When the `PF_DEBUG` environment variable is set, the function also writes `holdings.csv` to the repo root as a debug dump. Both files are git-ignored.

All monetary values are effectively treated as GBP; there is no FX conversion for MXN accounts.

### Scratch scripts

`main.py` is a scratch script that runs the holdings pipeline and copies the result to the clipboard. `debug.py` prints each pipeline stage for a workbook.

### Styling

Charts coloured by bank use `figures/bank_colors.py`: accounts are grouped by bank (Holdings is its own group), groups are ranked by peak month-end size over the whole history, and beyond eight groups the top seven are kept and the rest fold into a grey "Other banks". Each group has two colours: `brand` (from `bank_colors.json` in the repo root, which is optional, local and git-ignored (copy `bank_colors.example.json`); Holdings defaults to `HOLDINGS_BRAND`, dark yellow `#b8860b`, unless the file overrides it; banks without an entry, and a bank whose brand duplicates a larger bank's, fall back to their palette colour) and `palette` (a slot of the validated categorical palette, `CATEGORICAL` in `figures/colors.py`, in rank order). The treemap and the by-bank view use `brand`; the by-account view (`?view=account`) colours each account with its group's `palette` colour. Never add a ninth palette colour or generated hues. The frontend's `themedData()` (`web/src/app/shared/chart-theme.ts`) also sets `marker.colorscale` on sequential bar traces (the coverage timelines; `coverage-legend.component.ts` explains them) and swaps palette slots (and `INK`, used for total lines) for their dark steps, lifts any other colour (brands) to 3:1 contrast on the surface, and outlines bars/treemap tiles with the surface colour. `tests/test_bank_colors.py` checks the Python and TypeScript palettes match. Follow-up ideas live in `docs/improvements.md`.
