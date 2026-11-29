# Personal Finance Dashboard

A local web app for visualizing personal finance data. You keep one or more Books: each holds your accounts, their balance history and your investments, and is stored in a local Postgres database. You create a Book from an Excel workbook or start with an empty one, and keep it up to date by hand. Each account records which periods it has complete data for (coverage), so missing stretches are visible rather than silently assumed. Each change is an update and each update is a version, so you can look at the past or undo the latest update. Uploading a newer workbook as an update and bank imports are not available yet. The app builds a daily balance history across all accounts and renders interactive Plotly charts.

It runs on your machine only: a FastAPI server (`personal_finance/api/`) reads and writes Postgres and serves an Angular UI (`web/`).

## Features

* Books stored in Postgres with versioned history: browse past versions (read-only), undo the latest update, rename and delete Books
* Seed a Book from an Excel workbook with accounts, balance histories and investment holdings, or start an empty Book
* Edit a Book by hand: add, edit, close, reorder and delete accounts; add, change and delete balance entries and buy/sell trades; set Yahoo Finance tickers
* Daily balance history per account and in total, forward-filled between entries
* A side menu (a drawer on narrow screens) with Dashboard pages and Manage pages, showing interactive Plotly charts:
  * **Overview:** summary figures (total balance, year-on-year change, unrealized gains, credit), balance by bank for a chosen month, monthly balance change per year, total balance over time, and a line on how many accounts have gaps or are behind
  * **Accounts:** a table of every account (balance, 12-month trend, changes, lowest/highest, first and last entry, covered to, gaps, and a flag for accounts with gaps or behind); click a row (or pick an account) for its details: summary cards, daily or 7-day balance with highs and lows, monthly money in and out with the net, entries per month and the list of entries; month-end balances by bank or by account with a range slider; the detail also shows the account's coverage and shades uncovered periods on its balance line
  * **Coverage:** a timeline per account of its coverage blocks, coloured by vintage (how recently the block was added; the newest is the most prominent, and the oldest stays visible), with gaps and the time an account is behind marked
  * **Investments** (only with a `Holdings` sheet): unrealized gain/loss per holding over time, last-year volatility/correlation heatmap and indexed price evolution
  * **Transactions:** table of daily balances filtered by date range and account
* Light and dark themes (follows your OS, with a toggle)
* Workbook problems listed when you create a Book with the sheet, column and Excel row
* Historical prices for holdings fetched automatically and cached locally
* Bank brand colours (optional: copy `bank_colors.example.json` to a local, git-ignored `bank_colors.json`; without it every bank uses its palette colour); with more than eight banks, the smaller ones are grouped as "Other banks". The balances chart can also be split by account, in colour-blind-safe colours

## Installation

Requires:

* Python 3.13+ and [uv](https://docs.astral.sh/uv/)
* [Docker](https://docs.docker.com/get-docker/) for the local Postgres database
* Node.js 24 (or 22.22+) to build the web UI. `web/.node-version` pins 24 for version managers such as [fnm](https://github.com/Schniz/fnm).

```bash
git clone <repository_url>
cd personal-finance
cp .env.example .env        # DATABASE_URL for the local database
docker compose up -d        # Postgres 17 on 127.0.0.1:5432, data in a named volume
uv sync
cd web
npm ci
npm run build
```

The database schema is migrated automatically each time the app starts.

Rebuild the UI (`npm run build` in `web/`) after pulling frontend changes. The build output in `web/dist/` is not committed.

With fnm on Windows, run the npm commands through the pinned version, e.g. `fnm exec --using=24 -- npm.cmd ci`.

### Optional: EODHD API key

Holding prices are fetched from Yahoo Finance first. For assets Yahoo doesn't cover, the app falls back to [EODHD](https://eodhd.com/) by ISIN. To enable it, add this line to the `.env` file in the project root:

```
EODHD_API_KEY=your_key_here
```

If neither source has a price, the transaction price is used.

## Using the App

* **Books page:** create a Book with `New Book from workbook` or `New empty Book`, then open it. A Book with no entries yet opens on History, with the reason (and an `Add your first account` button for an empty Book); the dashboard appears once an account has its first entry.
* **Side menu:** `Dashboard` pages (Overview, Accounts, Investments, Transactions), `Coverage`, `History`, and a `Manage` group (`Accounts` and `Tickers`, on the latest version only).
* **Manage accounts:** add an account (id, bank, type, currency, optional account number), edit it, close it (set a closed date) or delete it. Deleting an account that has entries asks you to confirm deleting them too. Move accounts up or down to reorder them; the order is used across the dashboard. An account with no entries is kept in the list but doesn't appear in the charts until it has one.
* **Editing entries:** open an account's entries from the Manage accounts page or the Accounts tab (`Edit entries`). Add rows (new dates may fall before existing ones, and other balances are unaffected), edit or delete them, then save. On Investment accounts an entry can be a Buy or Sell trade with its ISIN, name, shares, price and amount; the balance stays yours to enter, with a button to fill it from the amount. Several entries on one day are numbered in the order shown. Entries added after the account's covered-to date extend its coverage (set `Covered to`, and `Covered from` for an account with no coverage yet). Entries must fall inside the coverage. Nothing is saved until you press Save, and leaving with unsaved changes asks first.
* **Coverage:** a block is a period for which an account's data is complete. Periods between blocks are gaps; an active account whose coverage ends before the version's date is behind. Closed accounts are never behind. Each block records when it was added (its vintage); a block that is trimmed or split keeps its vintage. Books created before coverage existed get one assumed block per account, from its first entry to its last entry or closed date (shown hatched); `Confirm coverage` in Manage accounts marks them as confirmed without changing dates or entries. In Manage accounts, `Declare coverage` records a period as covered, for example a quiet period with no entries, which fills a gap. If the period is already covered or holds entries, you are asked to confirm (the message names the dates already covered and the entries affected), and declaring replaces those entries. Uncovered periods are shaded on the balance line and the month-end balances by bank. Shortening or removing coverage, other than by undoing the update that added it, isn't supported yet.
* **Tickers:** map each ISIN to its Yahoo Finance ticker for price fetching. A held ISIN without a ticker is flagged.
* **Undo:** every save is one update. In `History` you can undo the latest update, including an edit. If the Book changed in another tab since you opened a page, saving is refused (reload to see the latest version) rather than overwriting it.
* **Past versions** are read-only: the Manage group and editing are hidden, and a banner offers to go to the latest version.
* A save is rejected, with the problems listed, if the dashboard couldn't be built from the result (for example an entry after an account's closed date).

## Data Format

The dashboard expects an `.xlsx` workbook. Column headers are case- and spacing-insensitive (`Account id` and `account_id` both work). See `data/demo_data.xlsx` for a complete example.

The workbook is checked when you create a Book from it. If a sheet has problems, the dashboard lists all of them at once, with the column, the offending value and the Excel row number. Fully empty rows are ignored.

### 1. `Accounts` sheet

| Account id | Bank     | Account number | Type    | Currency | Covered from | Covered to | Closed date |
| ---------- | -------- | -------------- | ------- | -------- | ------------ | ---------- | ----------- |
| Northbank Current | Northbank | 12345678 | Current | GBP | 01/01/2023 | 31/12/2025 |             |
| Pocket Savings    | Pocket    | 98765432 | Savings | GBP | 01/01/2023 | 31/03/2024 | 31/03/2024  |

* `Type` must be one of: `Current`, `Savings`, `Credit Card`, `Loan`, `Investment`
* `Currency` must be `GBP` or `MXN`
* `Account id` must be unique. `Account number` is optional.
* `Covered from` and `Covered to` are required: the period the account's sheet covers completely. Every balance entry must fall inside it, `Covered from` can't be after `Covered to`, and a `Closed date` can't be after `Covered to`. Accounts that Holdings creates are covered from their first to their last trade.
* `Closed date` is optional. Leave it blank for open accounts. After that date the account's balance counts as zero, and no balance entries may come after it.
* `Status` is optional and can be `Active` or `Closed`. An account is closed when it has a `Closed date`. An account marked `Closed` without a date is treated as closed on the date of its last balance entry. An account marked `Active` can't have a `Closed date`.

### 2. One sheet per account

Each account needs its own sheet, named exactly like its `Account id`.

| Date       | Balance | Transaction number |
| ---------- | ------- | ------------------ |
| 01/01/2025 | 1000    | 1                  |
| 02/01/2025 | 1200    | 2                  |
| 02/01/2025 | 1150    | 3                  |

* `Date` is read day-first (`DD/MM/YYYY`) when it is text. Every row must have a valid date.
* `Balance` is the account balance after that transaction. It must be a number and can't be blank.
* When a day has several rows, the row with the highest `Transaction number` is that day's closing balance.

### 3. `Holdings` sheet (optional)

One row per buy or sell of an investment.

| Date       | Full name            | ISIN         | YF name  | Transaction type | Shares | Price  | Amount |
| ---------- | -------------------- | ------------ | -------- | ---------------- | ------ | ------ | ------ |
| 15/03/2025 | Demo World Fund | XS0000000001 | DEMO1.L  | Buy              | 10     | 110.50 | 1105   |

* `Date`, `Full name`, `ISIN`, `Shares` and `Price` are required. `Price` can't be negative.
* `Shares` is negative for sells.
* `YF name` is the Yahoo Finance ticker. Leave it blank to rely on EODHD.
* Prices are converted to GBP. Invested amount uses the average-cost method.

When a Book is created from a workbook, Holdings rows are folded into accounts: a row matching a trade row in a cash account attaches to that account, and the others go to an `<Account> - Stocks` account (or `Investments`). Seeding reports what it attached and moved.

## Running the App

From the project root:

```bash
uv run personal-finance
```

Make sure Postgres is up (`docker compose up -d`). This starts the server on `http://127.0.0.1:8000` and opens it in your browser. Options: `--port 8080` to use another port, `--no-browser` to skip opening a tab. Stop it with Ctrl+C.

## Development

For hot reload while changing the UI, run the API and the Angular dev server side by side:

```bash
uv run uvicorn personal_finance.api.main:create_app --factory --reload   # API on :8000 (does not migrate)
cd web && npm start                                                       # UI on :4200, proxies /api to :8000
```

The API-only command does not run migrations (only `uv run personal-finance` does). After pulling schema changes, run `uv run personal-finance --no-browser` once or `uv run alembic upgrade head`.

To add a migration, change `personal_finance/db/tables.py` and run `uv run alembic revision --autogenerate -m "message"` (config in `alembic.ini`, scripts in `personal_finance/db/migrations/`).

Tests need Postgres running. They use a separate `personal_finance_test` database (the helpers refuse any database whose name doesn't end in `_test`) and stub price fetching, so they run offline:

```bash
uv run python -m unittest discover tests                 # Python tests (run from the repo root)
cd web && npx ng test --watch=false                       # Angular unit tests
uv run python debug.py --workbook data/demo_data.xlsx    # print each pipeline stage
```

The API's interactive docs are at `http://127.0.0.1:8000/docs` while the server runs.

## Notes

* Fetched prices are cached in `price_cache.csv` in the project root. Delete it, or rows from it, to force a refetch.
* Set the `PF_DEBUG` environment variable to write a debug dump of computed holdings to `holdings.csv` in the project root.
* MXN balances are not converted to GBP. Totals add all accounts as-is.
