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
- The Book is **updated** by importing raw bank exports through **recipes**. A recipe
  is a saved, editable mapping from one bank's export layout to the Book's format.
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
   through recipes, with a preview and conflict resolution before anything is saved.
4. Create and edit recipes in the UI, with a live preview against a sample file.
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
- Generating or running Python code for recipes.
- Designing every conflict rule up front. The conflict kinds below are the starting
  set; more will be named as real files turn them up.

## Anti-goals (would make it a failure even if it works)

- An import that changes the Book without the user having seen the preview.
- A row matched to an existing entry, or skipped, on a guess the user was not shown.
- Undo or delete losing data the user didn't ask to lose.
- Recipes that execute code from an upload or from the database.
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
  in user data (recipes), never in code.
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
| Recipes | Declarative JSON documents stored in the database, validated by a Pydantic model, executed by a fixed set of built-in steps. Never code. A new kind of bank quirk becomes a new built-in option. |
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
  original raw row (kept so later recipes and conflict screens can show it).
- **Trade details** on an entry, optional: ISIN, full name, buy/sell, shares (negative
  for sells), price (GBP), amount (GBP). An entry with trade details is a trade; it
  still has a balance, which is the account's *cash* balance after the trade (for a
  broker's cash account, a buy takes cash out). Dividends, deposits and withdrawals are
  plain entries. The Investments tab and the synthetic `Holdings` account are built
  from all trade entries in the Book, exactly as today's pipeline builds them from the
  `Holdings` sheet, so cost basis and valuation are not double counted with cash.
- **Ticker list**: ISIN → Yahoo Finance ticker (today's `YF name`). The holdings price
  lookup uses this list.
- **Recipes**, and which recipe each account (or file source) uses by default.

`transaction_number` is assigned by the app: within an account, entries are ordered by
date, then by the order the recipe establishes for same-day rows. Seeding keeps the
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
`manual edit`, `account change`, `recipe change`, `ticker change`), a short
human summary ("Import Current account: 47 new entries, 312 matched"), and for imports the
uploaded file (stored as bytes with its name) and the recipe version used.

Any view of the Book is "as of" an update. The default is the latest. The dashboard has
a version picker listing updates (date + summary); picking one re-renders every tab
from that version.

How versioning is stored is left to the builder. A suggested approach: versioned tables
carry `valid_from_update` / `valid_to_update`, a change closes the old row and opens a
new one, and "as of N" selects rows valid at N. Undo of the latest update U then deletes
rows opened by U and reopens rows closed by U, and marks U undone. Whatever the
mechanism, undo must leave the Book exactly as it was right after the previous
non-undone update.

### Recipe

A named, versioned JSON document. It describes:

- **File**: format (`csv` with encoding and delimiter; `xlsx` with sheet name; `html`
  table), title rows to skip / header row, column renames, whitespace trimming.
- **Row filters**: keep rows where a column equals / is one of given values (e.g.
  `State = COMPLETED`).
- **Parsing**: date column and format (or timestamp), number cleaning (currency symbols
  such as `£`, thousands separators), sign convention (a card export where charges are positive and
  reduce the balance).
- **Destinations**: one or more. Each says which rows it takes (all rows, or by a
  column's value: `Account = <sort code> <account number>`, `Product = Savings`,
  a broker's `Action`) and what it produces:
  - **Balance destination** → balance entries for one Book account. Balance comes from
    a balance column, or is computed from an amount column, or money-in/money-out
    columns, optionally minus a fee column.
    A destination can also mark some rows as trades (a broker's `Market buy` /
    `Market sell`) and map their trade details: buy/sell from the action, shares,
    ISIN, name, total in GBP. Price in GBP = total ÷ shares (how the existing Holdings
    rows were made, including FX conversion and fees in the total).
- **Order**: file is newest-first or oldest-first; tie-break column for same-day rows
  (timestamp, or file order).
- **Matching**: how an incoming row is recognised as already in the Book — an external
  id column (a card export's `Reference`, a broker's `ID`), or a set of fields (date + amount +
  description, optionally balance). Fields are compared by column name *after* the
  recipe's renames, against the same-named columns in existing entries' raw rows. That
  is why a recipe's renames should reproduce the names used in the workbook (`Memo` →
  `Description`). Existing entries that lack a matching field (e.g. demo-style rows with
  only date and balance) fall back to matching on date + balance. Anything that still
  doesn't match cleanly goes to the conflict screen; nothing is matched silently on a
  weaker rule than the recipe states without the preview saying so. *(Claude's call.)*
- **Checks**: balance chain (each row's balance = previous balance ± amount − fee;
  bank exports that carry a balance). Optionally a totals check against a summary sheet
  (e.g. a card export's `Transaction Summary`) — nice to have.

Each account remembers its default recipe. Editing a recipe creates a new recipe
version (and a `recipe change` update); every import records which version it used.

## Flows

### Create a Book

- **Empty**: name it; then add accounts in the UI.
- **From workbook**: upload an `.xlsx` in today's format. It is validated with the
  existing `read_workbook` + Pandera schemas (same 422 messages, same upload-page
  error list). Accounts, entries and the ticker list (from `YF name`) become update #1
  (`seed`). No recipes are created. If one ISIN has different `YF name` values across
  rows, the first one is kept (what the price lookup does today). Undoing the seed
  leaves an empty Book. *(Claude's calls.)*

  The `Holdings` sheet is folded into accounts:
  - A Holdings row that matches a trade row already in an account sheet (a broker
    export pasted into a cash account: same date, ISIN and shares as a
    `Market buy` / `Market sell` row) adds its trade details to that entry. Nothing is duplicated.
  - Every other Holdings row (kept by hand, for a provider without an export) becomes a trade entry in an
    investment account named `<Account> - Stocks` from the row's `Account` column
    (e.g. `Broker B - Stocks`), or `Investments` when the column is absent (demo workbook).
    The seed creates these accounts (type `Investment`, GBP) with a cash balance of 0
    on every entry, so totals don't change. *(Claude's call.)*
  - The seed's summary lists how many Holdings rows went each way.

### Import a bank file

1. In a Book, choose **Import**, pick the file and the recipe (preselected when the
   account or file name maps to one; the user can always change it).
2. The server parses the file with the recipe and returns a **preview**, per
   destination: new rows, rows matched to existing entries, check results, and
   conflicts. Nothing is saved.
3. For destinations whose balance is computed from amounts, the starting balance is the
   Book's balance at the last matched entry. If the file doesn't overlap the Book at
   all, the preview asks the user for the opening or closing balance. It never assumes 0.
4. The user resolves every conflict, then confirms. The import is saved as one update.
   Confirming with unresolved conflicts or failed checks is not possible (the user can
   resolve a failed check only by skipping rows or fixing the recipe).

Starting conflict kinds:

- **Possible duplicate**: fields match an existing entry but not exactly (e.g. same
  date and amount, different description), or several identical rows (two £9.00 on the
  same day) where counts don't line up. Choices: same as existing / add as
  new.
- **Inside existing history**: a new, unmatched row dated before the account's latest
  entry. Choices: skip / add. Adding to an account with computed balances recomputes
  that account's later balances, and the preview shows the effect.
- **Balance mismatch** (destinations with a balance column): a matched row's balance
  in the file disagrees with the Book's. Choices: keep the Book's value, or accept the
  file's value. Accepting replaces only those matched entries, nothing else in the
  account. Computed-balance destinations are always anchored on the Book's balance at
  the last matched entry, so they never shift existing entries. *(Claude's call.)*
- **Check failure**: the balance chain breaks inside the file (missing or reordered
  rows). Blocks the import until resolved.
- **Unknown ISIN** (trades): no ticker in the list. The user enters the Yahoo ticker in
  the preview; it is saved with the import.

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

## Export kinds the recipes must cover

These were checked against real exports and must be expressible as recipes (they make
good acceptance tests, with anonymised fixtures):

| Export kind | Layout | Balance | Matching |
|---|---|---|---|
| Card export (`.xlsx`) | sheet with 6 title rows, header on row 7, newest first | computed from `Amount` (charges positive → balance goes more negative) | unique `Reference` column |
| Bank export saved as `.xls` that is really an HTML table | latin-1, header on row 4, newest first, amounts like `£2,542.09` | `Balance` column; chain check with `Money in` / `Money Out` | date + description + amounts + balance |
| Bank CSV covering several accounts | newest first, `Memo` with tabs/padding, `Number` mostly 0, rows routed by an `Account` column (sort code + number) | computed from signed `Amount` | date + amount + memo, by count |
| Bank CSV with products | oldest first, timestamps, rows routed by `Product` (`Current` / `Savings`), filtered `State = COMPLETED` | `Balance` column; chain = amount − `Fee` | completed time + amount + description + balance |
| Broker CSV, one row per action | all rows into the broker's cash account; `Market buy` / `Market sell` rows carry trade details | computed: deposits, dividends and sells (+), buys and withdrawals (−) | `ID`; dividends (no ID) by time + ISIN + total |
| Broker cash-account export | separate export with `Id` | computed from `Amount` | `Id` |

## API (shape)

All under `/api`. Book-scoped reads take an optional `?update=N` (default latest).

- `GET/POST /books`, `GET/PATCH/DELETE /books/{book}`
- `POST /books/from-workbook` (multipart) → new Book; 422 with today's validation
  messages.
- `GET /books/{book}/updates`, `POST /books/{book}/updates/{n}/undo`,
  `GET /books/{book}/updates/{n}/file`
- Accounts, entries, tickers: CRUD under `/books/{book}/...`; every write returns the
  new update.
- Recipes: CRUD under `/books/{book}/recipes`, plus `POST .../recipes/preview`
  (recipe JSON + sample file → parsed rows, for the editor).
- Imports: `POST /books/{book}/imports/preview` (file + recipe) → preview with an id;
  `POST /books/{book}/imports/{preview}/confirm` (with conflict decisions) → update.
  A preview is invalid once any other update is made to the Book (409).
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
  Transactions), plus **Import**, **History**, **Manage** (accounts, entries, tickers,
  recipes). A version picker in the toolbar; when not on the latest update, a visible
  banner says which version is shown and that it is read-only.
- **Import**: file + recipe → preview tables per destination (new / matched / conflicts,
  each conflict with its choices) → confirm.
- **Recipe editor**: a form for the options above, a sample-file picker, and a live
  parsed-rows preview so the user sees the effect of each setting.

Visual design follows the existing Material 3 app, light and dark.

## Suggested phases

Each phase ends working and usable:

1. Postgres + Books + seed from workbook (including folding Holdings into accounts) +
   dashboard served from a Book version with the version end date + History, undo,
   delete.
2. Manual editing: accounts, entries (including trades), tickers.
3. Coverage blocks: per-account coverage periods, gaps and vintage, shown on the
   dashboard (`docs/specs/2026-11-28-books-coverage-design.md`).
4. Balance recipes + recipe editor + import of a declared date range, replacing the
   data already covered in that range after a warning (the bank and card export kinds
   listed above). Supersedes the row-matching conflict flow in "Import a bank file";
   see the coverage design's "Effect on Phase 4".
5. Trade rows in recipes (broker exports).

## Left to the builder

- Table design and the versioning mechanism (subject to the undo guarantee above).
- Exact recipe JSON schema and option names.
- How tests get a Postgres (e.g. a separate test database in the same container,
  created per run), as long as the documented test command still works with Docker
  running.
- Whether to add "export this version as a workbook" (useful for checking that seed →
  export round-trips).
- Updating `README.md` and `CLAUDE.md` for the new setup.
