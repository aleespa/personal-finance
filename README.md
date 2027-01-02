# Personal Finance Dashboard

A local web app for visualizing personal finance data. You keep one or more Books: each holds your accounts, their balance history and your investments, and is stored in a local Postgres database. You create a Book from an Excel workbook or start with an empty one, and keep it up to date by hand or by importing bank and broker files with small Python scripts (importers) stored in the Book. Each account records which periods it has complete data for (coverage), so missing stretches are visible rather than silently assumed. Each change is an update and each update is a version, so you can look at the past or undo the latest update. Uploading a newer workbook as an update is not available yet. The app builds a daily balance history across all accounts and renders interactive Plotly charts.

It runs on your own computer, or on a private server that only you can reach ([docs/server.md](docs/server.md)): a FastAPI server (`personal_finance/api/`) reads and writes Postgres and serves an Angular UI (`web/`).

## Features

* Sign-in with a username and password; each user sees only their own Books
* Books stored in Postgres with versioned history: browse past versions (read-only), undo the latest update, rename and delete Books
* Seed a Book from an Excel workbook with accounts, balance histories and investment accounts, or start an empty Book
* Edit a Book by hand: add, edit, close, reorder and delete accounts; add, change and delete balance entries and buy/sell trades; set Yahoo Finance tickers
* Import bank and broker files with importers: short Python scripts kept in the Book, tried on a file before saving, with a prompt to have an AI assistant write one and a preview of every account's new entries before anything is saved
* Daily balance history per account and in total, forward-filled between entries
* Accounts in pounds, US dollars, euros or Mexican pesos, with totals converted to pounds at each day's rate
* Download a Book as a backup file and restore it as a new Book
* A side menu (a drawer on narrow screens) with Dashboard pages and Manage pages, showing interactive Plotly charts:
  * **Overview:** summary figures (total balance, year-on-year change, unrealized gains, credit), balance by bank on a chosen day, monthly balance change per year (or, with **Cumulative** ticked, each year's running total from January as one line per year), a balances chart (the total, daily or averaged over 7, 30 or 90 days, or month-end balances by bank or by account with a range slider), and a line on how many accounts have gaps or are behind
  * **Banks:** a card per bank with its balance, change over a year, share of your total and its accounts with their balances; banks whose accounts are all closed are listed under Old banks at the bottom; change a bank's colour or name from its card (latest version)
  * **Accounts:** a table of every account (balance, 12-month trend, changes, lowest/highest, first and last entry, covered to, gaps, and a flag for accounts with gaps or behind); click a row (or pick an account) for its details: summary cards, daily or 7-day balance with highs and lows, monthly money in and out with the net, the entries (with description, amount, reference and trade details where the account has them) above its charts; the detail also shows the account's coverage and shades uncovered periods on its balance line; at the bottom, a table of daily balances (with a Total column) filtered by date range and account
  * **Coverage:** a timeline per account of its coverage blocks, in the account's chart colour, with gaps and the time an account is behind marked. It shows up to five years at once; scroll left for earlier ones. On the latest version, click a block (or Tab to it and press Enter) to select it: it and the account's later blocks are highlighted, and **Remove** deletes them with their entries. **Declare coverage** records a period as covered
  * **Investments** (only for Books with investment holdings): market value, cost, unrealized gain/loss, profit from sales and dividends; a table of current and closed holdings with their returns and weight, which can be exported as CSV; details of one holding with its trades and its price against what you paid; performance compared between holdings, or with a benchmark; portfolio value against cost; and how the holdings move together
* Light and dark themes (follows your OS, with a toggle)
* Workbook problems listed when you create a Book with the sheet, column and Excel row
* Historical prices for holdings fetched automatically and cached locally
* Bank colours: each Book stores its banks with a colour you choose on the Banks page (or when an account adds a new bank); charts colour banks with it and individual accounts with shades of it. The balances chart can also be split by account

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
cd ..
uv run personal-finance users add <name>   # your account; asks for a password
```

The first account you add takes over any Books already in the database.

The database schema is migrated automatically each time the app starts.

Rebuild the UI (`npm run build` in `web/`) after pulling frontend changes. The build output in `web/dist/` is not committed.

With fnm on Windows, run the npm commands through the pinned version, e.g. `fnm exec --using=24 -- npm.cmd ci`.

To install it on a server instead, with everything in Docker and nightly database dumps, see [docs/server.md](docs/server.md).

### Optional: EODHD API key

Holding prices are fetched from Yahoo Finance first. For assets Yahoo doesn't cover, the app falls back to [EODHD](https://eodhd.com/) by ISIN. To enable it, add this line to the `.env` file in the project root:

```
EODHD_API_KEY=your_key_here
```

If neither source has a price, the transaction price is used.

## Using the App

* **Signing in:** the app always asks you to sign in, and keeps you signed in until you've been away for 30 days. The account menu in the toolbar changes your password and signs you out, here or everywhere. Each Book belongs to the user who created it, and nobody else can open it.
* **Accounts:** managed from the command line with `uv run personal-finance users`: `add <name>`, `set-password <name>` (also for a forgotten password; it ends that user's sessions), `disable <name>`, `enable <name>`, `list` and `importers <name> on|off`. Importer scripts run with the server's own access, so only allow people you trust with everyone's data; the first user is allowed, others aren't until you say so.
* **Books page:** create a Book with `New Book from workbook` or `New empty Book`, then open it. A Book with no entries yet opens on History, with the reason (and an `Add your first account` button for an empty Book); the dashboard appears once an account has its first entry.
* **Backups:** on the Books page, `Download backup` saves a Book with its whole history as a `.pfbook.zip` file, and `Restore from backup` makes a new Book from one.
* **Side menu:** `Dashboard` pages (Overview, Banks, Accounts, Investments) and a `Manage` group (`Accounts`, `Tickers`, `Importers` and `Import`, on the latest version only). `Coverage` and `History` are in the toolbar at the top.
* **Manage accounts:** add an account (id, bank, type, currency, optional account number), edit it, close it (set a closed date) or delete it. Deleting an account that has entries asks you to confirm deleting them too. Drag accounts, or move them up or down from their menu, to reorder them; the order is used across the dashboard. An account with no entries is kept in the list but doesn't appear in the charts until it has one.
* **Editing entries:** open an account's entries from the Manage accounts page or the Accounts tab (`Edit entries`). Add rows (new dates may fall before existing ones, and other balances are unaffected), edit or delete them, then save. On Investment accounts an entry can be a Buy or Sell trade with its ISIN, name, shares, price and amount; the balance stays yours to enter, with a button to fill it from the amount. Several entries on one day are numbered in the order shown. Entries added after the account's covered-to date extend its coverage (set `Covered to`, and `Covered from` for an account with no coverage yet). Entries must fall inside the coverage. Nothing is saved until you press Save, and leaving with unsaved changes asks first.
* **Coverage:** a block is a period for which an account's data is complete. Periods between blocks are gaps; an active account whose coverage ends before the version's date is behind. Closed accounts are never behind. Each block records when it was added (its vintage); a block that is trimmed or split keeps its vintage. `Declare coverage`, on the Coverage page or in Manage accounts, records a period as covered, for example a quiet period with no entries, which fills a gap. If the period is already covered or holds entries, you are asked to confirm (the message names the dates already covered and the entries affected), and declaring replaces those entries. Uncovered periods are shaded on the balance line and the month-end balances by bank. To remove coverage, select a block on the Coverage page and press `Remove`: that block, every later block of the account and the entries in them go, so coverage ends earlier and no gap is left. You are asked to confirm, with the number of blocks and entries; removing all of an account's coverage takes it off the dashboard (it stays in Manage accounts), and a closed account whose closed date is no longer covered is reopened. Removal is by whole blocks; shortening a block partway isn't supported.
* **Tickers:** map each ISIN to its Yahoo Finance ticker for price fetching. A held ISIN without a ticker is flagged.
* **Importers:** an importer is a short Python script that reads one bank or broker file format. Create one in `Importers` (`New importer`): give it a name, a target (one account, or a routing map from the file's `Account` column to accounts) and a script with a top-level `def parse(file)` that returns a pandas DataFrame, oldest row first, in the cash layout (`Date`, `Amount` and/or `Balance`, optional `Description` and `Reference`) or the investment layout. Scripts may import only the standard library, `pandas` and the helper `pf_import` (`ImportFile` with `text`, `csv`, `excel` and `html_table`; `money`, `dates` with an explicit format, and `clean`). `Try with a file` runs the script on a file and shows the first rows, with anything an import would refuse about them, or the error with its line, without saving. `Get a prompt for an AI assistant` gives you a prompt to send to an assistant together with your bank file, so that it writes the script; the app itself sends nothing. The file holds your transactions, so only share it with an assistant you trust, and read the script before you run it. Scripts run in a separate process with a 30-second limit.
* **Import:** pick an importer and a file, optionally a date range, then `Preview` the entries per account. The range (by default the file's first to last date) becomes covered: entries already in it are replaced, and overlapping existing coverage asks you to confirm. Without a `Balance` column the app needs an opening balance, which it takes from the day before the range when that day is covered, else asks for it. Traded ISINs without a ticker can be entered in the preview. Confirm saves one update, which stores the uploaded file (downloadable from History) and can be undone.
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
* `Currency` must be `GBP`, `MXN`, `USD` or `EUR`. Enter the account's balances in that currency; totals are converted to pounds with Yahoo Finance's rate for each day. An Investment account with trades is always counted in pounds, so use `GBP` for it.
* `Account id` must be unique. `Account number` is optional.
* `Covered from` and `Covered to` are required: the period the account's sheet covers completely. Every balance entry must fall inside it, `Covered from` can't be after `Covered to`, and a `Closed date` can't be after `Covered to`.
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

### 3. Investment account sheets

An account whose `Type` is `Investment` uses a wider sheet, still named after its `Account id`:

| Date       | Transaction number | Type    | ISIN         | Name            | Shares | Price  | Amount | Balance |
| ---------- | ------------------ | ------- | ------------ | --------------- | ------ | ------ | ------ | ------- |
| 01/03/2025 | 1                  | Deposit |              |                 |        |        | 2000   | 2000    |
| 15/03/2025 | 2                  | Buy     | XS0000000001 | Demo World Fund | 10     | 110.50 | 1105   | 895     |

* `Type` is one of `Buy`, `Sell`, `Deposit`, `Withdrawal`, `Dividend`, `Interest`, `Fee`. `Buy` and `Sell` rows are trades; the others are plain cash movements.
* `Amount` is unsigned. `Balance` is the account's cash balance after the row (0 for an account that only holds trades).
* `Shares` and `Price` must be numbers or blank on every row. Holdings are valued with the average-cost method and prices are converted to GBP.
* Investments belong to the account that bought them: an Investment account's balance is its cash plus the cost of the shares it holds, so you can see which account holds what. A Book can have several Investment accounts.

### 4. `Tickers` sheet (needed when there are trades)

| ISIN         | YF name |
| ------------ | ------- |
| XS0000000001 | DEMO1.L |

* Every ISIN traded in an investment sheet must be listed, or creating the Book fails with the sheet and the missing ISINs.
* `YF name` is the Yahoo Finance ticker. Leave it blank to rely on EODHD.

A `Holdings` sheet (the old trade list) is rejected with a message pointing to the investment layout.

## Running the App

From the project root:

```bash
uv run personal-finance
```

Make sure Postgres is up (`docker compose up -d`). This starts the server on `http://127.0.0.1:8000` and opens it in your browser. Options: `--port 8080` to use another port, `--no-browser` to skip opening a tab. Stop it with Ctrl+C.

## Versions

What changed in each version is in the [changelog](CHANGELOG.md).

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

* Fetched prices are cached in `price_cache.csv` in the project root. Delete it, or rows from it, to force a refetch. Set `PF_DATA_DIR` to keep it in another folder.
* Exchange rates are cached in `fx_rates.csv` in the same folder. An account whose currency has no rate yet is left out of the totals, with a warning, until one can be downloaded.
* Set the `PF_DEBUG` environment variable to write a debug dump of computed holdings to `holdings.csv` in the project root.
