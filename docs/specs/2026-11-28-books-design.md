# Books, history and bank imports — design

Date: 2026-11-28
Status: draft, for review

## Intent

Today the app is a viewer: you upload a hand-maintained Excel workbook, the server
keeps it in memory, and it is gone when the server stops. Keeping that workbook up to
date is manual work. For every bank you download an export, reshape it by hand
(rename columns, add a `Transaction number`, compute a running `Balance` when the bank
gives none), paste it into the account's sheet, and save a new dated copy of the
workbook (e.g. `Finance 2026.10.09.xlsx`).

This change turns the app into the place where the data lives:

- A **Book** is stored in Postgres and holds the accounts, their balance entries
  (some of which are investment trades) and the rules for importing bank files.
- The Book is **updated** by importing raw bank exports through **importers** (Python scripts, see `2026-11-29-books-importers-design.md`). An importer
  is a saved, editable script that turns one bank's export layout into the Book's format.
  Entries can also be typed in by hand.
- Every change is an **update** kept in the Book's **history**. You can view the whole
  dashboard as the Book was after any past update, and **undo** the latest update.

The point is to remove the manual reshaping, make every import **unambiguous** (you see
exactly what will change before it changes, and nothing is guessed silently), and keep
the "as I knew it on that date" view that the dated workbook copies give today.

## Goals

1. Create a Book from scratch (empty, accounts added in the UI) or from an existing
   workbook in today's format (the latest `Balances` workbook).
2. Store Books in Postgres. Several Books can exist. A Book can be deleted.
3. Import raw bank exports (CSV, Excel, and HTML tables saved as `.xls`) into a Book
   through importers, with a preview and conflict resolution before anything is saved.
4. Create and edit importers in the UI, with a try against a sample file.
5. Add, edit and delete individual balance entries by hand (for accounts like
   a manually tracked foreign-currency account that has no export).
6. Keep every update in a history. View the dashboard (all existing tabs) as of any
   past update. Undo the latest update, repeatedly.
7. Investment trades are entries of investment accounts: imported (a broker export) or typed
   in (a provider without one). The Investments tab is built from them, with a per-Book ticker list
   mapping ISIN to the Yahoo Finance ticker. There is no separate Holdings table.

## Non-goals

- Users, logins, sharing, or running anywhere but the user's own machine.
- Importing the older dated workbooks as back history. Only the latest workbook is
  used, as the Book's first update.
- Comparing two versions side by side. Viewing a past version is enough.
- Undoing an update that is not the latest one; redo.
- Automatic bank connections (open banking, scraping). Files are always downloaded by
  the user and uploaded.
- FX conversion (MXN stays as-is, as today).
- Generating or running Python code for importers.
- Designing every conflict rule up front. The conflict kinds below are the starting
  set; more will be named as real files turn them up.

## Anti-goals (would make it a failure even if it works)

- An import that changes the Book without the user having seen the preview.
- A row matched to an existing entry, or skipped, on a guess the user was not shown.
- Undo or delete losing data the user didn't ask to lose.
- Importers that execute code from an upload or from the database.
- The dashboard numbers for a Book seeded from the workbook differing from what the
  current app shows for the same workbook on the same day. (Expected differences: the
  new investment accounts the seed creates, see "Create a Book".)
- A past version showing anything that wasn't known at its update date: balances
  carried forward past that date, or prices fetched for later days.

## Constraints

- Local, single user, no auth, binds to `127.0.0.1` (as today).
- Windows machine. Docker Desktop is installed, Postgres is not. Python 3.13 + `uv`,
  Node 24 via fnm.
- All monetary values treated as GBP (as today).
- The app is generic: nothing in the repo (code, tests, demo data, docs, config) refers
  to a real bank, account, account number or holding. Bank-specific layouts live only
  in user data (importers), never in code.
- The existing calculation and chart code (`personal_finance/`, `figures/`) and the
  Angular dashboard tabs are kept and reused, not rewritten.
- Tests keep running with `uv run python -m unittest discover tests`.

## Decisions

| Topic | Decision |
|---|---|
| API | FastAPI, as today. |
| UI | The existing Angular 22 app (`web/`), extended. Not replaced. *(Claude's call: it already is a modern framework and has all the dashboard pages.)* |
| Database | Postgres, run with Docker Compose (`docker compose up -d`), data in a named volume. Connection string in `.env` as `DATABASE_URL`. *(Claude's call.)* |
| Data access | SQLAlchemy 2 with psycopg 3; schema managed by Alembic migrations, applied automatically when `uv run personal-finance` starts. *(Claude's call.)* |
| Importers | Python scripts stored in the database, run in a separate time-limited process (`2026-11-29-books-importers-design.md`). They replaced the earlier declarative recipes. |
| History | Every change is an update. Viewing "as of update N" shows the Book's content right after N. |
| Time horizon | A version ends on its update's date. Daily balances are forward-filled only up to that date, never to today; prices are used only up to that date; "stale" (60 days without an entry) is measured from that date. This applies to the latest version too. |
| Holdings | No separate table. A trade is an entry with investment details (ISIN, name, shares, buy/sell, price, amount). Holdings is still one synthetic account, built from every trade entry in the Book. |
| Undo | Only the latest not-yet-undone update can be undone; then the one before it, and so on. The undone update stays visible in the history, marked undone, with its uploaded file. |
| Conflicts | Shown in the import preview; the user picks what happens to each. |
| Seed | Only from a workbook the current app accepts (current validation in `schemas.py`). |
| Multiple Books | Supported. *(Claude's call: costs little once Books are stored.)* |
| Old upload flow | Replaced. The in-memory `WorkbookStore` and `POST /api/workbooks` go away; uploading a workbook becomes "create a Book from a workbook". |

## Concepts

### Book

Has a name. Contains, all versioned by update:

- **Accounts**: today's `Accounts` sheet fields (`account_id`, bank, type, currency,
  account number, status/closed date).
- **Balance entries** per account: date, balance, order within the account (today's
  `transaction_number`), plus optional description, amount, external id and the
  original raw row (kept so later imports can show it).
- **Trade details** on an entry, optional: ISIN, full name, buy/sell, shares (negative
  for sells), price (GBP), amount (GBP). An entry with trade details is a trade; it
  still has a balance, which is the account's *cash* balance after the trade (for a
  broker's cash account, a buy takes cash out). Dividends, deposits and withdrawals are
  plain entries. The Investments tab and the synthetic `Holdings` account are built
  from all trade entries in the Book, from the internal Holdings frame built from trade
  entries, so cost basis and valuation are not double counted with cash.
- **Ticker list**: ISIN → Yahoo Finance ticker (today's `YF name`). The holdings price
  lookup uses this list.
- **Importers** (Python scripts) with their target account(s); see `2026-11-29-books-importers-design.md`.

`transaction_number` is assigned by the app: within an account, entries are ordered by
date, then by the order the importer establishes for same-day rows. Seeding keeps the
workbook's numbers.

**Stored truth.** An entry's balance is the source of truth for the dashboard. Its amount
is stored when known (from a file's amount column, or derived at seed time from the
difference with the previous balance) so computed-balance imports can recompute later
balances. *(Claude's call.)*

**Seeded rows keep their bank columns.** In the real workbook, account sheets are the
pasted bank exports plus `Balance` and `Transaction number`, with some columns renamed
by hand (e.g. `Memo` → `Description`, `Completed Date` → `Date`). Card sheets keep
a `Reference` column; broker sheets keep `ID` / `Id`. Seeding stores every
column of every row in the entry's raw row (normalised to snake_case), so later imports
can match against them. The demo workbook has only `Date, Balance, Transaction number`;
that is the fallback case below.

### Update

One row in the Book's history: sequence number, timestamp, kind (`seed`, `import`,
`manual edit`, `account change`, `importer change`, `ticker change`), a short
human summary ("Import Current account: 47 new entries, 312 matched"), and for imports the
uploaded file (stored as bytes with its name) and the importer row used.

Any view of the Book is "as of" an update. The default is the latest. The dashboard has
a version picker listing updates (date + summary); picking one re-renders every tab
from that version.

How versioning is stored is left to the builder. A suggested approach: versioned tables
carry `valid_from_update` / `valid_to_update`, a change closes the old row and opens a
new one, and "as of N" selects rows valid at N. Undo of the latest update U then deletes
rows opened by U and reopens rows closed by U, and marks U undone. Whatever the
mechanism, undo must leave the Book exactly as it was right after the previous
non-undone update.

### Importer

Replaces the earlier recipe concept (declarative JSON). An importer is a named, versioned Python script with a target account or routing map; its `parse(file)` returns rows in the strict layouts. Defined in `2026-11-29-books-importers-design.md`, with its checks, the runner and the output contract.

## Flows

### Create a Book

- **Empty**: name it; then add accounts in the UI.
- **From workbook**: upload an `.xlsx` in the strict layout
  (`docs/specs/2026-11-29-books-strict-layout-design.md`). It is validated with the
  `read_workbook` + Pandera schemas (422 with the upload-page error list). Accounts,
  entries and the ticker list (from the `Tickers` sheet, one row per ISIN) become update #1
  (`seed`). No importers are created. Undoing the seed
  leaves an empty Book. *(Claude's calls.)*

  Workbook layout, `Tickers` and the rejection of a `Holdings` sheet are in
  `2026-11-29-books-strict-layout-design.md` (supersedes the earlier folding of Holdings rows).

### Import a bank file

Pick a file and an importer and declare a date range; the preview shows rows, replaced entries, coverage overlap, balance checks and missing tickers, and confirming saves one `import` update that replaces the range and extends coverage. Full flow in `2026-11-29-books-importers-design.md` (it supersedes the recipe, row-matching and conflict flow that used to be here).

### Edit by hand

- Accounts: add, edit, close, delete (delete only when it has no entries, or with an
  explicit "delete with its entries").
- Entries: add, edit, delete one entry for any account. The form can add trade details
  (for a hand-kept investment account). For a trade it suggests the cash balance as the previous
  balance minus a buy's amount (plus a sell's); the user can change it. An unknown
  ISIN asks for its Yahoo ticker.
- Ticker list: edit.
- Each save is one update.

### History and undo

- History page lists updates newest first: number, date, kind, summary, undone flag,
  downloadable original file for imports.
- "View this version" opens the dashboard at that update.
- "Undo" is offered only on the latest non-undone update, with a confirmation that
  names what will be removed.

### Delete a Book

Permanent, after a confirmation that requires typing the Book's name.

## Export kinds

The export kinds importers must cover are listed in `2026-11-29-books-importers-design.md` ("Why").

## API (shape)

All under `/api`. Book-scoped reads take an optional `?update=N` (default latest).

- `GET/POST /books`, `GET/PATCH/DELETE /books/{book}`
- `POST /books/from-workbook` (multipart) → new Book; 422 with today's validation
  messages.
- `GET /books/{book}/updates`, `POST /books/{book}/updates/{n}/undo`,
  `GET /books/{book}/updates/{n}/file`
- Accounts, entries, tickers: CRUD under `/books/{book}/...`; every write returns the
  new update.
- Importers and imports: `GET/POST importers`, `PATCH/DELETE importers/{uid}`, `POST importers/try`, `POST imports/preview`, `POST imports` (see the importers design).
- Dashboard: today's endpoints (`summary`, `accounts`, `entries`, `balances`,
  `charts/*`) move under `/books/{book}/...` and accept `?update=`.

Status conventions stay: 404 unknown Book (UI returns to the Books list), 409 for
"not applicable here" (holdings charts without holdings, stale preview, undo of a
non-latest update), 422 bad input, 503 prices unavailable.

## Calculation reuse

Building a version means loading the Book as of N into the same pandas structures the
workbook produces today (sheets dict, with a `Holdings` frame assembled from trade
entries and the ticker list → `create_accounts` / holdings pipeline), so
`account_stats`, `summary` and every figure builder work unchanged apart from the time
horizon. The places that use "now" today (`calculate_balance` forward-filling to today,
`get_historical_holdings` pricing up to `datetime.now()`, staleness against
`date.today()`, the last-year holdings analysis) take the version's end date instead.
Because a version's end date is fixed, results can be cached in memory per
(Book, update). `price_cache.csv` stays as it is.

## UI (shape)

- **Books** (start page): list, create empty, create from workbook (today's upload page
  becomes this), delete.
- **Book** shell: the existing toolbar and tabs (Overview, Accounts, Investments,
  Transactions), plus **History** and **Manage** (accounts, entries, tickers, importers,
  import). A version picker in the toolbar; when not on the latest update, a visible
  banner says which version is shown and that it is read-only.
- **Importers** and **Import** pages: see the importers design.

Visual design follows the existing Material 3 app, light and dark.

## Suggested phases

Each phase ends working and usable:

1. Postgres + Books + seed from workbook (strict layout, see the strict-layout design) +
   dashboard served from a Book version with the version end date + History, undo,
   delete.
2. Manual editing: accounts, entries (including trades), tickers.
3. Coverage blocks: per-account coverage periods, gaps and vintage, shown on the
   dashboard (`docs/specs/2026-11-28-books-coverage-design.md`).
4. Importers: Python scripts, preview and import of a declared date range (`docs/specs/2026-11-29-books-importers-design.md`). Phase 5 (broker trade rows) is merged into this phase.

## Left to the builder

- Table design and the versioning mechanism (subject to the undo guarantee above).
- How tests get a Postgres (e.g. a separate test database in the same container,
  created per run), as long as the documented test command still works with Docker
  running.
- Whether to add "export this version as a workbook" (useful for checking that seed →
  export round-trips).
  (Backup and restore of a whole Book is done: `docs/superpowers/specs/2026-12-05-book-backup-design.md`.
  A workbook export of a version is still open.)
- Updating `README.md` and `CLAUDE.md` for the new setup.
