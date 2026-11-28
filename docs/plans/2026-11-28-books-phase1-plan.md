# Books Phase 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Store Books in Postgres, create a Book from today's workbook (folding Holdings into accounts), serve the existing dashboard from any version of a Book, ending on that version's date, and add History with undo and Book delete.

**Architecture:** A Book's content (accounts, entries with optional trade details, ticker list) lives in versioned Postgres tables. Every row records the update that opened it and the one that closed it. Loading "as of update N" returns a plain `BookContent`. That is turned back into the workbook-shaped sheets dict the existing pipeline already understands (`create_accounts`, `create_holdings`), so all calculation and chart code is reused. The only change to it is an explicit end date instead of "now". The Angular app keeps its pages. A `BookService` replaces `WorkbookService` and builds URLs under `/api/books/{book}/versions/{n}/`.

**Tech Stack:** Python 3.13, FastAPI, SQLAlchemy 2 (Core), psycopg 3, Alembic, Postgres 17 (Docker Compose), pandas; Angular 22 + Material 3, Vitest.

**Spec:** `docs/specs/2026-11-28-books-design.md` (Phase 1 of "Suggested phases"). Phases 2–4 get their own plans.

## Global Constraints

- Local, single user, no auth, binds to `127.0.0.1`.
- Postgres via `docker compose up -d`; data in a named volume; connection string in `.env` as `DATABASE_URL`.
- SQLAlchemy 2 with psycopg 3; schema managed by Alembic; migrations applied automatically when `uv run personal-finance` starts.
- A version ends on its update's date: balances forward-filled only up to that date, prices only up to that date, "stale" measured from that date. This applies to the latest version too.
- No separate Holdings table: a trade is an entry with trade details; Holdings stays one synthetic account built from all trade entries.
- Only the latest non-undone update can be undone. The undone update stays in history, marked undone, with its file.
- 404 = unknown Book (UI returns to the Books list); 409 = not applicable here (undone/missing version, undo of a non-latest update, holdings charts without holdings); 422 = bad input / invalid workbook (today's messages); 503 = prices unavailable.
- Dashboard numbers for a Book seeded from a workbook equal today's app for the same workbook on the same day, except the investment accounts the seed creates.
- The existing calculation/chart code and Angular dashboard tabs are reused, not rewritten.
- Tests run with `uv run python -m unittest discover tests` (Postgres running) and `cd web && npx ng test --watch=false`.
- The app is generic. No code, test, fixture, demo data, doc or config may reference a real bank, account id or number, holding (ISIN, ticker or fund) or personal file path; use fictional names (`Northbank`, `Broker A`, `Demo World Fund`, `XS0000000001`). Bank-specific behaviour belongs in user data, never in code.
- On this machine run npm/ng as `fnm exec --using=24 -- npm.cmd ...` / `npx.cmd ng ...`.

**Deliberate deviation from the spec's API shape:** the version goes in the path (`/books/{book}/versions/{n}/...`) instead of `?update=N`, so the frontend's URL builder stays a single prefix. The spec calls its API a "shape", so this is allowed.

## Review Focus

1. **Entries dated after the update date** (a scheduled payment typed in ahead of time). The version must end at the later of the update date and the last entry date. Truncating would drop data. Test in Task 3.
2. **Workbook cells that aren't JSON-safe** (a `Time` column read as `datetime.time`, `NaN`, Timestamps, numpy ints) in the raw row. They must be stored without crashing and read back as strings, numbers or nulls. Test in Task 2.
3. **Several identical same-day buys** (real workbooks have two identical buys of one fund on the same day). Each Holdings row must attach to a different entry, never two to one. Test in Task 2.
4. **Viewing a version that was just undone** (another tab, or a cached result). The API must answer 409, not stale data. Test in Task 5.
5. **A Book deleted while it's open.** Its URLs return 404 and the UI goes back to the Books list with a message. Tests in Tasks 5 and 6.

---

## File Structure

```
docker-compose.yml                    Postgres 17 service, named volume, 127.0.0.1:5432
.env.example                          DATABASE_URL template
alembic.ini                           for `uv run alembic revision` (dev only)
personal_finance/db/
  __init__.py
  tables.py                           SQLAlchemy Core Table definitions (metadata)
  session.py                          database_url(), make_engine()
  migrate.py                          upgrade(url) — alembic upgrade head, programmatic
  migrations/env.py, script.py.mako
  migrations/versions/0001_books.py
personal_finance/books/
  __init__.py
  content.py                          AccountRecord, TradeDetails, EntryRecord, BookContent
  seed.py                             content_from_workbook(sheets) -> SeedResult  (pure)
  sheets.py                           content_to_sheets(content) -> dict[str, DataFrame] (pure)
  version.py                          LoadedVersion, build_version(...)  (pure)
  repository.py                       BookRepository (all SQL lives here)
personal_finance/api/
  versions.py                         VersionCache (replaces store.py)
  books_routes.py                     /books, /updates, undo, file, from-workbook
  routes.py                           dashboard endpoints, now under /books/{id}/versions/{n}
  models.py, main.py                  modified
personal_finance/data.py, holdings.py, figures/holdings_analysis.py   end-date parameters
tests/db_support.py                   test database URL + reset
tests/test_db.py, test_seed.py, test_book_sheets.py, test_repository.py, test_books_api.py
web/src/app/core/book.service.ts, book.resolver.ts, book-gone.interceptor.ts (replace workbook.*)
web/src/app/pages/books/, pages/new-book/ (from pages/upload/), pages/history/
```

---

### Task 1: Postgres, schema and migrations

**Files:**
- Create: `docker-compose.yml`, `.env.example`, `alembic.ini`, `personal_finance/db/{__init__,tables,session,migrate}.py`, `personal_finance/db/migrations/{env.py,script.py.mako}`, `personal_finance/db/migrations/versions/0001_books.py`, `tests/db_support.py`, `tests/test_db.py`
- Modify: `pyproject.toml` (deps), `.gitignore` (add `.env`)

**Interfaces:**
- Produces: `personal_finance.db.tables.metadata` and tables `books`, `updates`, `accounts`, `entries`, `tickers`; `session.database_url() -> str`; `session.make_engine(url: str) -> Engine`; `migrate.upgrade(url: str) -> None`; `tests.db_support.test_database_url() -> str`, `tests.db_support.reset_database() -> Engine`.

Tables (all money/shares as `Double`, to keep exact parity with pandas floats):

| table | columns |
|---|---|
| `books` | `id uuid pk`, `name text not null`, `created_at timestamptz not null` |
| `updates` | `id serial pk`, `book_id uuid fk→books on delete cascade`, `seq int`, `kind text`, `summary text`, `created_at timestamptz`, `as_of date not null`, `undone_at timestamptz null`, `file_name text null`, `file_bytes bytea null`; unique `(book_id, seq)` |
| `accounts` | `id serial pk`, `book_id fk cascade`, `account_uid uuid` (stable across versions), `account_id text`, `bank text null`, `account_number text null`, `type text`, `currency text`, `status text null`, `closed_date date null`, `position int`, `valid_from int`, `valid_to int null` |
| `entries` | `id serial pk`, `book_id fk cascade`, `account_uid uuid`, `date timestamp` (keeps time when the workbook has it), `balance double`, `transaction_number double null`, `description text null`, `amount double null`, `external_id text null`, `raw jsonb not null default '{}'`, `trade_isin text null`, `trade_name text null`, `trade_type text null`, `trade_shares double null`, `trade_price double null`, `trade_amount double null`, `valid_from int`, `valid_to int null`; index `(book_id, valid_from)`, `(book_id, valid_to)` |
| `tickers` | `id serial pk`, `book_id fk cascade`, `isin text`, `yf_name text`, `valid_from int`, `valid_to int null` |

`valid_from` / `valid_to` hold update `seq` numbers of the same Book.

- [ ] **Step 1: Add the Postgres service and settings**

  - `docker-compose.yml`: service `db`, image `postgres:17`, `POSTGRES_USER=pf`, `POSTGRES_PASSWORD=pf`, `POSTGRES_DB=personal_finance`, ports `127.0.0.1:5432:5432`, volume `pf_data:/var/lib/postgresql/data`.
  - `.env.example`: `DATABASE_URL=postgresql+psycopg://pf:pf@127.0.0.1:5432/personal_finance`.
  - Add `.env` to `.gitignore`.
  - Add dependencies `sqlalchemy>=2.0.36`, `psycopg[binary]>=3.2`, `alembic>=1.14`, then run `uv sync`.
  - Run `docker compose up -d`. Expected: `docker compose ps` shows `db` running.

- [ ] **Step 2: Write the failing test** in `tests/test_db.py`

```python
class MigrationTests(unittest.TestCase):
    def test_upgrade_creates_tables(self):
        engine = reset_database()
        names = set(sa.inspect(engine).get_table_names())
        self.assertLessEqual({"books", "updates", "accounts", "entries", "tickers"}, names)

    def test_upgrade_is_idempotent(self):
        reset_database()
        upgrade(test_database_url())  # second run must not fail
```

`tests/db_support.py`:
- `test_database_url()` returns `TEST_DATABASE_URL`, or by default `postgresql+psycopg://pf:pf@127.0.0.1:5432/personal_finance_test`.
- `reset_database()`:
  - Connects to the server's `postgres` database with AUTOCOMMIT and creates `personal_finance_test` if missing.
  - Runs `DROP SCHEMA public CASCADE; CREATE SCHEMA public` on the test database, then `upgrade(url)`, and returns an engine.
  - If the connection fails, raises `RuntimeError("Postgres is not reachable at <url>. Start it with: docker compose up -d")`. Never skip.

- [ ] **Step 3: Run it to verify it fails**

Run: `uv run python -m unittest tests.test_db -v`
Expected: FAIL / ImportError (`personal_finance.db` missing).

- [ ] **Step 4: Implement**

  - `tables.py` with the tables above.
  - `0001_books.py` creating them. Write it by hand to match `tables.py`, or autogenerate it and review.
  - `migrations/env.py`: reads the URL from `config.attributes["url"]`, falling back to `session.database_url()`, and uses `tables.metadata` as `target_metadata`.
  - `migrate.upgrade(url)`: builds an `alembic.config.Config()` in code with `script_location` set to the `migrations` folder (via `Path(__file__).parent`), sets `attributes["url"]`, then calls `command.upgrade(cfg, "head")`.
  - `session.database_url()`: loads `.env` from `PROJECT_ROOT` with python-dotenv and returns `DATABASE_URL`. If it's unset, it raises `RuntimeError("Set DATABASE_URL in .env (see .env.example)")`.
  - `alembic.ini`: points at the same folder for the dev CLI.

- [ ] **Step 5: Run the tests to verify they pass**

Run: `uv run python -m unittest tests.test_db -v` → PASS. Then `uv run python -m unittest discover tests` → all PASS.

- [ ] **Step 6: Commit** — `git add docker-compose.yml .env.example .gitignore alembic.ini pyproject.toml uv.lock personal_finance/db tests/db_support.py tests/test_db.py && git commit -m "Add Postgres schema for Books with Alembic migrations"`

---

### Task 2: Seed a Book's content from a workbook (pure)

**Files:**
- Create: `personal_finance/books/__init__.py`, `personal_finance/books/content.py`, `personal_finance/books/seed.py`, `tests/test_seed.py`
- Modify: `personal_finance/data.py` (extract `read_accounts_table`)

**Interfaces:**
- Produces (`content.py`, frozen dataclasses):
  - `AccountRecord(account_uid: UUID, account_id: str, bank: str | None, account_number: str | None, type: str, currency: str, status: str | None, closed_date: date | None, position: int)`
  - `TradeDetails(isin: str, name: str, type: str, shares: float, price: float, amount: float)`, with `type` as in the workbook (`"Buy"` / `"Sell"`) and `shares` negative for sells.
  - `EntryRecord(account_uid: UUID, date: datetime, balance: float, transaction_number: float | None, description: str | None, amount: float | None, external_id: str | None, raw: dict[str, str | float | int | bool | None], trade: TradeDetails | None)`
  - `BookContent(accounts: list[AccountRecord], entries: list[EntryRecord], tickers: dict[str, str])`, with `tickers` mapping ISIN to YF name.
- Produces: `seed.content_from_workbook(sheets: dict[str, pd.DataFrame]) -> SeedResult`, where `SeedResult(content: BookContent, summary: str)`. It raises `WorkbookValidationError` with today's messages.
- Produces: `data.read_accounts_table(data: dict[str, DataFrame]) -> DataFrame | None`. This is the validated Accounts table (or `None` without an `Accounts` sheet), and it runs the `_check_status_matches_closed_date` check. `create_accounts` uses it.

Rules (from the spec):
- **Accounts:** in sheet order, `position` 0..n-1. `account_number` is stored as text, and an integral float becomes an int string (`12345678.0` → `"12345678"`). `status` and `closed_date` are stored as written.
- **Entries:** from `read_historical_data` (validated, snake_case).
  - `raw` holds every column except `date`, `balance` and `transaction_number`, JSON-safe: Timestamp → ISO string, `datetime.time` → `"HH:MM:SS"`, NaN/NaT → `None`, numpy scalars → Python.
  - `description` is `raw["description"]`, or else `raw["transaction_description"]`.
  - `external_id` is `raw["reference"]`, or else `raw["id"]`, as `str`.
  - `amount`: `raw["amount"]` if it's a number; else `money_in` − `money_out` (blanks count as 0) when either is present; else the difference from the previous entry's balance, ordered by `(date, transaction_number)`. The first entry gets its own balance.
- **Holdings folding:** Holdings rows come from `read_holdings`.
  - Each row first looks for a not-yet-used entry, in any account, whose `raw` has `isin` equal to the row's ISIN, whose date (day) equals the row's, and whose `abs(raw["no_of_shares"])` is within `1e-6` of `abs(shares)`. If found, the row's details become that entry's `trade`.
  - Otherwise the row becomes a trade entry in the account `f"{row.account} - Stocks"`, or `"Investments"` when there's no `account` column or it's blank. That account is created once: type `Investment`, currency `GBP`, `bank` = the row's account label (or `None`), status `None`, appended after the sheet accounts.
  - Each such entry has `balance=0.0`, `transaction_number` 1..n by date, `raw` = the Holdings row (JSON-safe), and `amount=None`.
  - If that account name already exists in the Accounts sheet, raise `WorkbookValidationError("Sheet 'Holdings' would create account '<name>', but an account with that id already exists. Rename it in the Accounts sheet.")`.
- **Tickers:** the first non-blank `yf_name` per ISIN, in Holdings row order.
- **Summary**, exact format: `f"Created from {n_accounts} accounts and {n_entries} entries; {attached} Holdings rows attached to existing entries, {moved} moved to new investment accounts"`. Counts include the created accounts. Omit the Holdings clause when there is no Holdings sheet.
- A workbook with neither an `Accounts` nor a `Holdings` sheet raises `WorkbookValidationError("The workbook has no 'Accounts' or 'Holdings' sheet.")`.
- **No price fetching.** This function must not call `get_historical_holdings`.

- [ ] **Step 1: Write the failing tests** in `tests/test_seed.py` (build sheets with pandas as `tests/test_api.py::simple_sheets` does)

```python
def test_accounts_and_entries(self):
    result = content_from_workbook(simple_sheets())   # 1 account, 3 entries
    self.assertEqual([a.account_id for a in result.content.accounts], ["Bank A"])
    self.assertEqual([e.balance for e in result.content.entries], [100.0, 150.0, 120.0])
    self.assertEqual([e.amount for e in result.content.entries], [100.0, 50.0, -30.0])

def test_raw_row_is_json_safe(self):
    # account sheet with extra columns: Time (datetime.time), Notes (NaN), Reference
    entry = content_from_workbook(sheets_with_extras()).content.entries[0]
    json.dumps(entry.raw)                       # must not raise
    self.assertEqual(entry.raw["time"], "09:30:00")
    self.assertIsNone(entry.raw["notes"])
    self.assertEqual(entry.external_id, "AT123")

def test_money_in_out_amount(self):   # money in / money out columns, blanks = 0
    ...assertEqual([e.amount for e in entries], [924.0, -8.5])

def test_broker_holdings_attach_to_existing_entries(self):
    # 'Broker A cash' sheet with two identical 'Market buy' rows (same day, ISIN, shares)
    # plus Holdings with the two matching rows (Account = Broker A)
    content = content_from_workbook(broker_sheets()).content
    trades = [e for e in content.entries if e.trade]
    self.assertEqual(len(trades), 2)
    self.assertEqual(len({id(e) for e in trades}), 2)         # distinct entries
    self.assertNotIn("Broker A - Stocks", [a.account_id for a in content.accounts])

def test_hand_kept_holdings_move_to_new_account(self):
    content = content_from_workbook(hand_kept_sheets()).content   # Account = Broker B, one Sell
    acc = next(a for a in content.accounts if a.account_id == "Broker B - Stocks")
    self.assertEqual((acc.type, acc.currency, acc.bank), ("Investment", "GBP", "Broker B"))
    entries = [e for e in content.entries if e.account_uid == acc.account_uid]
    self.assertTrue(all(e.balance == 0.0 and e.trade for e in entries))
    self.assertLess(entries[-1].trade.shares, 0)

def test_holdings_without_account_column_go_to_investments(self):
    content = content_from_workbook(read_workbook(DEMO)).content
    self.assertIn("Investments", [a.account_id for a in content.accounts])

def test_new_account_name_collision(self):   # Accounts already lists "Broker B - Stocks"
    with self.assertRaisesRegex(WorkbookValidationError, "would create account 'Broker B - Stocks'"): ...

def test_first_yf_name_per_isin_wins(self):
    self.assertEqual(content.tickers["XS0000000001"], "FUNDA.L")   # second row says "FUNDA"

def test_validation_messages_unchanged(self):
    sheets = simple_sheets(); del sheets["Bank A"]
    with self.assertRaisesRegex(WorkbookValidationError, "has no sheet named 'Bank A'"): ...

def test_does_not_fetch_prices(self):
    with mock.patch("personal_finance.holdings.get_historical_holdings") as fetch, \
         mock.patch("personal_finance.data.get_historical_holdings") as fetch2:
        content_from_workbook(read_workbook(DEMO))
    fetch.assert_not_called(); fetch2.assert_not_called()

def test_summary(self):
    self.assertRegex(content_from_workbook(read_workbook(DEMO)).summary,
                     r"^Created from \d+ accounts and \d+ entries; 0 Holdings rows attached")
```

- [ ] **Step 2: Run them to verify they fail.** Run `uv run python -m unittest tests.test_seed -v`. Expected: ImportError.
- [ ] **Step 3: Implement** `read_accounts_table` (refactor `create_accounts` to use it, with no behaviour change), `content.py` and `seed.py` following the rules above.
- [ ] **Step 4: Run** `uv run python -m unittest tests.test_seed tests.test_validation tests.test_basic -v`. Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "Build a Book's content from a workbook, folding Holdings into accounts"`

---

### Task 2b: Make the repository generic (no real banks, accounts or holdings)

Added mid-execution at the user's request: *"In the code I don't want any kind of reference to my accounts... This application HAS to be generic."* Nothing tracked in the repo may name a real bank, a real account id or number, or a real holding (ISIN, ticker or fund name). Use fictional names throughout: banks `Northbank`, `Westgate Bank`, `Pocket`, `Harbor`, `Cardco`; broker `Broker A`; fund `Demo World Fund`, with ISIN `XS0000000001` and YF name `DEMO1.L`.

**Files:**
- Modify:
  - `data/demo_data.xlsx`
  - `README.md` (workbook-format examples)
  - `docs/improvements.md`
  - `personal_finance/figures/bank_colors.py` (docstring, loading)
  - tests: `tests/test_bank_colors.py`, `tests/test_account_detail.py`, `tests/test_account_stats.py`, `tests/test_validation.py`, `tests/test_api.py`
  - `web/src/app/shared/chart-theme.spec.ts`
  - `.gitignore`
- Create: `bank_colors.example.json`
- Untrack (keep the local file): `bank_colors.json`

**Interfaces:**
- Produces: `bank_colors.HOLDINGS_BRAND = "#b8860b"`, the Holdings brand colour as a code constant.
  - `bank_colors.json` becomes optional, local and git-ignored. If it's missing, every bank uses its palette colour and Holdings uses `HOLDINGS_BRAND`.
  - An entry for `Holdings` in the file still overrides the constant.
- Produces: demo workbook accounts renamed as follows:

| Account id | Bank |
|---|---|
| `Northbank Current` | `Northbank` |
| `Westgate Current` | `Westgate Bank` |
| `Pocket Current` | `Pocket` |
| `Pocket Savings` | `Pocket` |
| `Harbor Saver` | `Harbor` |
| `Card` | `Cardco` |

  - Each account's sheet is renamed to match its id. Numbers, dates and every other value stay unchanged.
  - The single Holdings row becomes `Demo World Fund` / `XS0000000001` / `DEMO1.L`, with the same date, shares, price and amount.
  - Tests that named the old demo bank use `Northbank Current`. The `account_number` `"5678"` assertion stays.

- [ ] **Step 1: Rewrite the demo workbook** with a throwaway script in the scratchpad (not committed). It reads `data/demo_data.xlsx` with calamine, renames accounts, sheets and the Holdings row as above, and writes the file back with openpyxl. Then confirm `uv run python -I -c "import pandas as pd; print(list(pd.read_excel('data/demo_data.xlsx', sheet_name=None, engine='calamine')))"` lists only the new sheet names.
- [ ] **Step 2: Write the failing test** `test_brand_colours_file_is_optional` in `tests/test_bank_colors.py`.
  - Patch the JSON path to a missing file.
  - Assert that `bank_groups(...)` gives Holdings `HOLDINGS_BRAND` and other banks their palette colour.
  - Rename every real bank in that file to the fictional ones, and use fictional brand hex values.
- [ ] **Step 3: Run it to verify it fails.** Run `uv run python -m unittest tests.test_bank_colors -v`. Expected: FAIL.
- [ ] **Step 4: Implement the optional brand file.**
  - Move `bank_colors.json` to local only: `git rm --cached bank_colors.json` and add it to `.gitignore`.
  - Create `bank_colors.example.json` with `Holdings` and two fictional banks.
  - Update the `bank_colors.py` docstring with the example "(e.g. two banks of the same group)".
- [ ] **Step 5: Rename the remaining references** in the test files, `chart-theme.spec.ts`, `README.md` and `docs/improvements.md`.
  - `docs/improvements.md` should describe the colour problems generically, e.g. "a black brand made three accounts the same grey".
  - The README explains that brand colours are optional, in a local `bank_colors.json` (copy `bank_colors.example.json`).
- [ ] **Step 6: Verify nothing personal is left.** Run `git grep -n -i -F -f .personal-terms -- . ':!uv.lock' ':!web/package-lock.json'`. `.personal-terms` is a local, git-ignored list of the user's real bank, account and holding names, one per line; it already exists in the controller's checkout. Never copy its contents into the repo or a report. Expected: no output.
- [ ] **Step 7: Run** `uv run python -m unittest discover tests` and `cd web && npx.cmd ng test --watch=false`. Expected: all PASS.
- [ ] **Step 8: Commit** — `git commit -m "Make the repository generic: fictional demo data and optional local bank colours"`

---

### Task 3: Rebuild sheets and build a version ending on its date (pure)

**Files:**
- Create: `personal_finance/books/sheets.py`, `personal_finance/books/version.py`, `tests/test_book_sheets.py`
- Modify:
  - `personal_finance/data.py`: `create_accounts(source, end_date: date | None = None)` passes `end_date` to `get_historical_holdings`.
  - `personal_finance/figures/holdings_analysis.py`: `_last_year_prices(tickers, end: date)`, `get_last_year_returns(tickers, end: date | None = None)`, `plot_covariance_heatmap(tickers, end: date | None = None)`, `plot_tickers_evolution(tickers, names_dict, end: date | None = None)`. `None` means today. The cache key is `(tuple(sorted(tickers)), end)`. Download with `start=end - 365 days` and `end=end + 1 day` (yfinance's `end` is exclusive).
- Test: `tests/test_book_sheets.py`, `tests/test_holdings_analysis.py` (add one test)

**Interfaces:**
- Consumes: `BookContent` (Task 2), `create_accounts`, `create_holdings`, `prepare_monthly_diff`.
- Produces:
  - `sheets.content_to_sheets(content: BookContent) -> dict[str, pd.DataFrame]` in workbook form:
    - `Accounts`: `Account id, Bank, Account number, Type, Currency, Status, Closed date`, ordered by `position`.
    - One sheet per account: `Date, Balance, Transaction number`.
    - `Holdings`, only when there are trade entries: `Date, Full name, ISIN, YF name, Transaction type, Shares, Price, Amount`, one row per trade entry, ordered by date then by account `position` then `transaction_number`. `YF name` comes from `content.tickers` (blank if missing).
  - `version.LoadedVersion(book_id: UUID, seq: int, end_date: date, accounts: AccountList, holdings: pd.DataFrame | None, year_data: dict)`
  - `version.build_version(content: BookContent, as_of: date, book_id: UUID, seq: int) -> LoadedVersion`:
    - `end_date = max(as_of, latest entry date)`.
    - Calls `create_accounts(sheets, end_date=end_date)` and `create_holdings(sheets)`.
    - Calls `accounts.calculate_balances(end_date=end_date.isoformat())`.
    - Sets `year_data = prepare_monthly_diff(...)`.
    - An empty content (no accounts) raises `ValueError("This version has no accounts.")`.

- [ ] **Step 1: Write the failing tests**

```python
def test_parity_with_workbook_pipeline(self):
    sheets = read_workbook(DEMO)
    old = create_accounts(sheets); old.calculate_balances()
    version = build_version(content_from_workbook(sheets).content, date.today(), uuid4(), 1)
    old_summary, new_summary = compute_summary(old), compute_summary(version.accounts)
    for key in ["total_balance", "delta_1y", "total_credit", "unrealized_gains", "debit_accounts", "credit_accounts"]:
        self.assertAlmostEqual(old_summary[key], new_summary[key], places=6, msg=key)
    self.assertEqual(new_summary["active_accounts"], old_summary["active_accounts"] + 1)  # "Investments"

def test_holdings_frame_round_trips(self):
    sheets = read_workbook(DEMO)
    rebuilt = create_holdings(content_to_sheets(content_from_workbook(sheets).content))
    original = create_holdings(sheets)
    cols = ["date", "full_name", "isin", "yf_name", "shares", "price"]
    assert_frame_equal(sort(original[cols]), sort(rebuilt[cols]), check_dtype=False)

def test_version_ends_on_as_of(self):
    content = content_from_workbook(simple_sheets()).content      # last entry 2025-03-01
    v = build_version(content, date(2025, 6, 30), uuid4(), 1)
    self.assertEqual(v.accounts.merged_balances.index.max().date(), date(2025, 6, 30))

def test_entries_after_as_of_are_kept(self):                       # Review Focus 1
    v = build_version(content, date(2025, 2, 1), uuid4(), 1)
    self.assertEqual(v.accounts.merged_balances.index.max().date(), date(2025, 3, 1))

def test_holdings_priced_up_to_as_of(self):
    with mock.patch("personal_finance.data.get_historical_holdings", wraps=...) as fetch:
        build_version(demo_content, date(2025, 6, 30), uuid4(), 1)
    self.assertEqual(pd.Timestamp(fetch.call_args.kwargs["end_date"]).date(), date(2025, 6, 30))
```

In `test_holdings_analysis.py`, add `test_last_year_window_ends_on_end_date`. Patch `yf.download`, call `plot_covariance_heatmap(["A", "B"], end=date(2025, 6, 30))`, then assert that the `start` and `end` kwargs equal `date(2024, 6, 30)` and `date(2025, 7, 1)` (compare as dates).

- [ ] **Step 2: Run them to verify they fail.** Run `uv run python -m unittest tests.test_book_sheets tests.test_holdings_analysis -v`. Expected: ImportError / FAIL.
- [ ] **Step 3: Implement** `content_to_sheets`, `build_version` and the `end_date` / `end` parameters.
- [ ] **Step 4: Run** `uv run python -m unittest discover tests`. Expected: all PASS.
- [ ] **Step 5: Commit** — `git commit -m "Build a dashboard version from Book content, ending on its date"`

---

### Task 4: Book repository (versioned storage, undo, delete)

**Files:**
- Create: `personal_finance/books/repository.py`, `tests/test_repository.py`

**Interfaces:**
- Consumes: `tables` (Task 1), `BookContent` (Task 2).
- Produces:
  - Dataclasses:
    - `BookRow(id: UUID, name: str, created_at: datetime, latest_update: int | None, updates: int)`. `latest_update` is the highest non-undone seq; `updates` counts non-undone updates.
    - `UpdateRow(seq: int, kind: str, summary: str, created_at: datetime, as_of: date, undone: bool, file_name: str | None)`
    - `Closures(accounts: list[int] = [], entries: list[int] = [], tickers: list[int] = [])`, holding row ids to close.
  - Exceptions: `BookNotFound`, `VersionNotFound`, `NotLatestUpdate`.
  - `class BookRepository(engine: Engine)`:
    - `create_book(name: str) -> BookRow`
    - `list_books() -> list[BookRow]`, newest first.
    - `get_book(book_id: UUID) -> BookRow`
    - `rename_book(book_id, name) -> BookRow`
    - `delete_book(book_id) -> None`
    - `apply_update(book_id, kind: str, summary: str, add: BookContent, close: Closures = Closures(), as_of: date | None = None, file: tuple[str, bytes] | None = None) -> UpdateRow`. It runs in one transaction. `seq` = max existing seq (undone ones included) + 1. Added rows get `valid_from=seq`; closed rows get `valid_to=seq`. `as_of` defaults to `date.today()`.
    - `load_content(book_id, seq: int) -> BookContent`: the rows where `valid_from <= seq` and (`valid_to` is null or `valid_to > seq`). It raises `VersionNotFound` if `seq` doesn't exist or is undone.
    - `get_update(book_id, seq) -> UpdateRow`
    - `list_updates(book_id) -> list[UpdateRow]`, newest first, undone included.
    - `undo(book_id, seq) -> UpdateRow`: raises `NotLatestUpdate` unless `seq` is the latest non-undone update. It deletes rows with `valid_from = seq`, sets `valid_to = NULL` where `valid_to = seq`, and sets `undone_at`. It keeps `file_bytes`.
    - `update_file(book_id, seq) -> tuple[str, bytes]`: raises `VersionNotFound` if there's no file.
  - All methods except `create_book` and `list_books` raise `BookNotFound` for an unknown Book.

- [ ] **Step 1: Write the failing tests** (`setUpClass`: `engine = reset_database()`; each test creates its own Book)

```python
def test_seed_round_trip(self):
    content = content_from_workbook(broker_sheets()).content
    book = repo.create_book("Test")
    update = repo.apply_update(book.id, "seed", "s", content, as_of=date(2026, 10, 9), file=("b.xlsx", b"xx"))
    self.assertEqual(update.seq, 1)
    loaded = repo.load_content(book.id, 1)
    self.assertEqual(sorted_entries(loaded), sorted_entries(content))   # incl. raw, trade, tickers
    self.assertEqual(repo.update_file(book.id, 1), ("b.xlsx", b"xx"))

def test_versions_are_isolated_and_undo_restores(self):
    # update 1 = seed; update 2 closes one entry (by row id read via tables) and adds one
    ...
    self.assertEqual(len(repo.load_content(book.id, 1).entries), 3)
    self.assertEqual(len(repo.load_content(book.id, 2).entries), 3)    # 3 - 1 + 1
    repo.undo(book.id, 2)
    self.assertEqual(entries(repo.load_content(book.id, 1)), original_entries)
    with self.assertRaises(VersionNotFound): repo.load_content(book.id, 2)
    self.assertEqual(repo.apply_update(book.id, "seed", "again", empty).seq, 3)  # seq never reused

def test_only_latest_can_be_undone(self):
    with self.assertRaises(NotLatestUpdate): repo.undo(book.id, 1)       # 2 exists

def test_undo_seed_leaves_empty_book(self):
    repo.undo(book.id, 1)
    self.assertIsNone(repo.get_book(book.id).latest_update)
    self.assertTrue(repo.list_updates(book.id)[0].undone)

def test_delete_book_cascades(self):
    repo.delete_book(book.id)
    with self.assertRaises(BookNotFound): repo.get_book(book.id)
    # entries/updates rows for that book_id are gone (count via tables)
```

- [ ] **Step 2: Run them to verify they fail.** Run `uv run python -m unittest tests.test_repository -v`. Expected: ImportError.
- [ ] **Step 3: Implement** `BookRepository` with SQLAlchemy Core, using bulk inserts for entries (the real workbook has about 6,000).
- [ ] **Step 4: Run** `uv run python -m unittest tests.test_repository -v`. Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "Store Books with versioned rows, undo and delete"`

---

### Task 5: API for Books, history and versioned dashboard

**Files:**
- Create: `personal_finance/api/versions.py`, `personal_finance/api/books_routes.py`, `tests/test_books_api.py`
- Modify:
  - `personal_finance/api/routes.py`: same endpoints, with prefix `/books/{book_id}/versions/{seq}`.
  - `personal_finance/api/models.py`: replace `WorkbookMeta`.
  - `personal_finance/api/main.py`
  - `tests/test_api.py`: port it.
  - `tests/test_frontend_serving.py`: pass a dummy URL.
- Delete: `personal_finance/api/store.py`

**Interfaces:**
- Consumes: `BookRepository` (Task 4), `content_from_workbook` (Task 2), `build_version` / `LoadedVersion` (Task 3).
- Produces:
  - `create_app(frontend_dir: Path | None = FRONTEND_DIR, database_url: str | None = None) -> FastAPI`. It uses `database_url or session.database_url()`, sets `app.state.books = BookRepository(make_engine(url))` and `app.state.versions = VersionCache(app.state.books)`, and doesn't connect at creation time.
  - `main()` calls `migrate.upgrade(database_url())` before `uvicorn.run`.
  - `VersionCache(repo, size: int = 8)`:
    - `get(book_id, seq) -> LoadedVersion` is an LRU over `build_version(repo.load_content(...), update.as_of, ...)`.
    - `forget(book_id)` drops every entry for that Book.
    - It must call `repo.get_update` on every `get`, even on a cache hit, so an undone version is never served (Review Focus 4).
  - Models:
    - `BookInfo{id: UUID, name, created_at, latest_update: int | None, updates: int}`
    - `UpdateInfo{seq, kind, summary, created_at, as_of: date, undone: bool, has_file: bool, can_undo: bool}`
    - `VersionMeta{book_id, update: int, as_of: date, accounts, date_min, date_max, years, months, has_holdings}`, which keeps `WorkbookMeta`'s fields minus `id`.
    - `BookCreate{name: str}` with `min_length=1` after strip.
  - Endpoints (under `/api`):

| Method & path | Result |
|---|---|
| `GET /books` | `list[BookInfo]` |
| `POST /books` (`BookCreate`) | 201 `BookInfo` (empty Book; the UI for it comes in Phase 2) |
| `POST /books/from-workbook` (multipart `file`, optional form `name`, default = file stem) | 201 `BookInfo`. 422 `"Could not read the file as an Excel workbook."` or the validation message. On failure no Book is left behind. The seed update stores the uploaded file and the seed summary. |
| `GET /books/{id}` / `PATCH /books/{id}` (`BookCreate`) / `DELETE /books/{id}` | `BookInfo` / `BookInfo` / 204 (also `versions.forget`) |
| `GET /books/{id}/updates` | `list[UpdateInfo]`, newest first |
| `POST /books/{id}/updates/{seq}/undo` | `UpdateInfo`; 409 `"Only the latest update can be undone."`; also `versions.forget` |
| `GET /books/{id}/updates/{seq}/file` | bytes, with `Content-Disposition: attachment; filename="<file_name>"`; 404 if there's no file |
| `GET /books/{id}/versions/{seq}/meta` | `VersionMeta` |
| `GET /books/{id}/versions/{seq}/{summary,accounts,entries,balances,charts/*}` | today's responses |

  - Unknown Book → 404 `"Book not found."`. Unknown or undone version → 409 `"This version doesn't exist or was undone."`.
  - `accounts` passes `today=version.end_date` to `account_stats`. The holdings correlation and evolution charts pass `end=version.end_date`.

- [ ] **Step 1: Port `tests/test_api.py`.**
  - `DemoWorkbookTests.setUpClass`:
    - calls `reset_database()`;
    - creates `TestClient(create_app(frontend_dir=None, database_url=test_database_url()))`;
    - posts the demo file to `/api/books/from-workbook`;
    - sets `base = f"/api/books/{id}/versions/1"` and `meta = GET {base}/meta`.
  - Every existing assertion stays, except `test_summary`, whose account count is `len(meta["accounts"])` (that already includes "Investments").
  - In `UploadTests`, replace `test_new_upload_replaces_old` with `test_each_workbook_makes_its_own_book`: two uploads give two Books, and both summaries return 200.
  - `test_unknown_workbook` becomes `test_unknown_book_is_404`.
  - In `test_frontend_serving.py`, pass `database_url="postgresql+psycopg://x:x@127.0.0.1:1/x"`.

- [ ] **Step 2: Write `tests/test_books_api.py`**

```python
def test_create_list_rename_delete(self):
    book = post_workbook(simple_sheets(), name="My book").json()
    self.assertEqual((book["name"], book["latest_update"], book["updates"]), ("My book", 1, 1))
    self.assertIn(book["id"], [b["id"] for b in client.get("/api/books").json()])
    self.assertEqual(client.patch(f"/api/books/{book['id']}", json={"name": "Renamed"}).json()["name"], "Renamed")
    self.assertEqual(client.delete(f"/api/books/{book['id']}").status_code, 204)
    self.assertEqual(client.get(f"/api/books/{book['id']}/versions/1/summary").status_code, 404)  # Review Focus 5

def test_default_name_is_file_stem(self): ...  # "Finance 2026.10.09.xlsx" -> "Finance 2026.10.09"

def test_invalid_workbook_leaves_no_book(self):
    before = len(client.get("/api/books").json())
    sheets = simple_sheets(); del sheets["Bank A"]
    self.assertEqual(post_workbook(sheets).status_code, 422)
    self.assertEqual(len(client.get("/api/books").json()), before)

def test_updates_and_file(self):
    updates = client.get(f"/api/books/{id}/updates").json()
    self.assertEqual([(u["seq"], u["kind"], u["can_undo"], u["has_file"]) for u in updates], [(1, "seed", True, True)])
    self.assertEqual(client.get(f"/api/books/{id}/updates/1/file").content, uploaded_bytes)

def test_undo_then_version_is_409(self):                       # Review Focus 4
    client.get(f"/api/books/{id}/versions/1/summary")           # warm the cache
    self.assertTrue(client.post(f"/api/books/{id}/updates/1/undo").json()["undone"])
    self.assertEqual(client.get(f"/api/books/{id}/versions/1/summary").status_code, 409)
    self.assertIsNone(client.get(f"/api/books/{id}").json()["latest_update"])

def test_undo_non_latest_is_409(self): ...   # make update 2 via app.state.books.apply_update, undo 1 -> 409

def test_version_meta_has_as_of(self):
    meta = client.get(f"/api/books/{id}/versions/1/meta").json()
    self.assertEqual((meta["update"], meta["as_of"]), (1, date.today().isoformat()))

def test_empty_book_has_no_version(self):
    book = client.post("/api/books", json={"name": "Empty"}).json()
    self.assertIsNone(book["latest_update"])
    self.assertEqual(client.get(f"/api/books/{book['id']}/versions/1/meta").status_code, 409)
```

- [ ] **Step 3: Run them to verify they fail.** Run `uv run python -m unittest tests.test_api tests.test_books_api -v`. Expected: FAIL (404s / ImportError).
- [ ] **Step 4: Implement** `versions.py` and `books_routes.py`; move `routes.py` to the version prefix with a `Version = Annotated[LoadedVersion, Depends(current_version)]` dependency that maps `BookNotFound` → 404 and `VersionNotFound` → 409; update the models and `main.py`; delete `store.py`.
- [ ] **Step 5: Run** `uv run python -m unittest discover tests`. Expected: all PASS.
- [ ] **Step 6: Commit** — `git commit -m "Serve Books, history, undo and the dashboard per version"`

---

### Task 6: Frontend core — BookService, routes, version picker and banner

**Files:**
- Create: `web/src/app/core/book.service.ts`, `book.resolver.ts`, `book.guard.ts`, `book-gone.interceptor.ts`, with specs `book.resolver.spec.ts`, `book.guard.spec.ts`, `book-gone.interceptor.spec.ts`
- Delete: `web/src/app/core/workbook.service.ts`, `workbook.guard.ts`, `workbook.guard.spec.ts`, `workbook-gone.interceptor.ts`
- Modify:
  - `web/src/app/core/models.ts`: replace `WorkbookMeta` with `BookInfo`, `UpdateInfo` and `VersionMeta`, mirroring Task 5.
  - `web/src/app/core/api.service.ts`
  - `web/src/app/app.routes.ts`, `app.config.ts`, `app.ts`, `app.html`, `app.scss`
  - every page that injects `WorkbookService` (overview, accounts, investments, transactions): change the import and the field type only.
  - `web/src/app/pages/upload/*` → move to `web/src/app/pages/new-book/*` (`NewBookPage`, route `/books/new`).

**Interfaces:**
- Consumes: the Task 5 endpoints.
- Produces:
  - `ApiService`:
    - `listBooks(): Observable<BookInfo[]>`
    - `getBook(id): Observable<BookInfo>`
    - `createBookFromWorkbook(file: File, name?: string): Observable<BookInfo>`
    - `renameBook(id, name): Observable<BookInfo>`
    - `deleteBook(id): Observable<void>`
    - `versionMeta(id, seq): Observable<VersionMeta>`
    - `undo(id, seq): Observable<UpdateInfo>`
  - `BookService` (root):
    - `book = signal<BookInfo | null>`, `meta = signal<VersionMeta | null>`
    - `isLatest = computed(() => meta()?.update === book()?.latest_update)`
    - `updates = httpResource<UpdateInfo[]>(() => book() ? `/api/books/${id}/updates` : undefined)`
    - `url(path)` returns `/api/books/${meta.book_id}/versions/${meta.update}/${path}`, or `undefined` when there's no meta.
    - `request(path, params)`: same contract as the old `WorkbookService.request`.
    - `clear()`
  - `bookResolver` on route `books/:bookId`:
    - loads `getBook`, then `versionMeta(id, v ?? latest_update)`, where `v` is the `?v=` query param;
    - sets both signals;
    - with `latest_update === null`, sets `meta(null)`;
    - on 409 for an explicit `v`, redirects to the same path without `v`.
    - Uses `runGuardsAndResolvers: 'paramsOrQueryParamsChange'`.
  - `versionLoadedGuard` (children `overview|accounts|investments|transactions`): redirects to `/books/:bookId/history` when `meta()` is null.
  - `holdingsGuard`: keeps today's behaviour, redirecting to `/books/:bookId/overview`.
  - `bookGoneInterceptor`: on a 404 from a URL starting `/api/books/`, it clears `BookService`, navigates to `/books` and shows the snackbar `That Book no longer exists.`
- Routes:
  - `/books` (Task 7 page) and `/books/new`;
  - `/books/:bookId`, with children `overview`, `accounts`, `investments`, `transactions` and `history` (Task 7 page), and `''` → `overview`;
  - `''` and `**` → `/books`.
- Toolbar (`app.html`):
  - The brand links to `/books`. Tab links are relative to `/books/:bookId` and keep `queryParamsHandling: 'preserve'`, so the chosen version sticks. Add a `History` tab.
  - Replace "Upload new workbook" with a version `mat-select`. It lists the non-undone `updates` as `#seq · as_of · summary`, and choosing one navigates with `?v=seq`, or no `v` for the latest.
  - When `!isLatest()`, show a banner under the toolbar: `Viewing this Book as of {as_of, dd/MM/yyyy} (update #{update}). Read-only.`, with a `Go to latest` button that removes `v`.
- `NewBookPage`: the existing upload UI, plus a `Name` field (default: the chosen file's name without its extension). It calls `createBookFromWorkbook` and then navigates to `/books/{id}/overview`. `toUploadError` is unchanged.

- [ ] **Step 1: Write the failing specs**
  - **`book.resolver.spec.ts`:**
    - loads the latest version when there's no `v`;
    - loads `v=2` when given;
    - redirects without `v` when meta returns 409;
    - sets `meta` to null for a Book with `latest_update: null`.
  - **`book.guard.spec.ts`:** port the three existing guard cases to the new paths.
  - **`book-gone.interceptor.spec.ts`:** a 404 from `/api/books/x/versions/1/summary` navigates to `/books` and clears the service; a 404 from elsewhere does nothing.
  - **Port `upload.page.spec.ts` → `new-book.page.spec.ts`:** it posts `name` and `file`, and navigates to `/books/abc/overview`.
- [ ] **Step 2: Run** `cd web && npx.cmd ng test --watch=false`. Expected: the new specs FAIL.
- [ ] **Step 3: Implement** the services, resolver, guards, interceptor, routes and toolbar; rename `WorkbookService` → `BookService` in the pages.
- [ ] **Step 4: Run** `npx.cmd ng test --watch=false` and `fnm exec --using=24 -- npm.cmd run build`. Expected: all PASS and the build succeeds.
- [ ] **Step 5: Commit** — `git commit -m "Route the UI through Books and versions"`

---

### Task 7: Books list and History pages

**Files:**
- Create: `web/src/app/pages/books/books.page.{ts,html,scss,spec.ts}`, `web/src/app/pages/history/history.page.{ts,html,scss,spec.ts}`, `web/src/app/shared/confirm-dialog.component.ts`

**Interfaces:**
- Consumes: `ApiService`, `BookService` (Task 6).
- Produces:
  - **`BooksPage`** at `/books`:
    - A Material table or list of Books: name, created date, `updates` count. Clicking a row opens `/books/{id}/overview`, or `/history` when `latest_update` is null.
    - A `New Book from workbook` button → `/books/new`.
    - A rename action (inline field or dialog).
    - A delete action: a `ConfirmDialog` whose confirm button stays disabled until the typed text equals the Book's name exactly.
    - With no Books, an empty state with the same `New Book from workbook` button.
  - **`HistoryPage`** at `/books/:bookId/history`:
    - A table of `BookService.updates` with: `#`, date (`created_at`), as of, kind, summary, an `Undone` chip, a `Download file` link (`/api/books/{id}/updates/{seq}/file`) when `has_file`, a `View` link (`?v=seq`) for non-undone rows, and an `Undo` button only where `can_undo`.
    - Undo opens `ConfirmDialog` with the text `Undo update #{seq}? This removes: {summary}`, then calls `api.undo`. Afterwards it reloads `updates` and the Book, then navigates to `/books/{id}/history` without `v`.
    - Empty state: `This Book has no data yet.`
  - **`ConfirmDialog`**: data `{title, message, confirmLabel, requireText?: string}`; returns `true` on confirm.

- [ ] **Step 1: Write the failing specs**
  - **`books.page.spec.ts`:**
    - lists the Books from a mocked `GET /api/books`;
    - delete stays disabled until the exact name is typed, then sends `DELETE` and removes the row.
  - **`history.page.spec.ts`:**
    - `Undo` is rendered only on the `can_undo` row;
    - an undone row has no `View` link;
    - confirming sends `POST .../updates/2/undo` and then re-fetches updates.
- [ ] **Step 2: Run** `npx.cmd ng test --watch=false`. Expected: FAIL.
- [ ] **Step 3: Implement** the pages and the dialog.
- [ ] **Step 4: Run** `npx.cmd ng test --watch=false` and `npm.cmd run build`. Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "Add Books list and History pages with undo and delete"`

---

### Task 8: Docs and end-to-end check with the real workbook

**Files:**
- Modify: `README.md` (installation: Docker, `docker compose up -d`, copy `.env.example` → `.env`; running; development; tests need Postgres), `CLAUDE.md` (commands, the Postgres/Books architecture replacing the "nothing persists" and `WorkbookStore` text, API conventions with the versions prefix and the 404/409 meanings, time horizon, Holdings folding)

- [ ] **Step 1: Update `README.md` and `CLAUDE.md`** to match Tasks 1–7. Remove every mention of `WorkbookStore`, `POST /api/workbooks` and "nothing persists".
- [ ] **Step 2: Full test run.** Run `uv run python -m unittest discover tests` and `cd web && npx.cmd ng test --watch=false`. Expected: all PASS.
- [ ] **Step 3: Manual check.**
  - Run `npm.cmd run build`, then `uv run personal-finance`.
  - Create a Book from the user's latest real workbook (ask the user for its path at run time; never write the path or anything from the file into the repo).
  - Confirm the seed summary reports broker Holdings rows attached to existing entries and hand-kept rows moved to `<Account> - Stocks` accounts.
  - Compare the Overview KPIs with the same workbook in the previous release (`git stash` or a checkout of `main`). The KPIs match, apart from the account counts.
  - Check the version banner (it's absent on latest) and undo of the seed (the Book becomes empty and History shows the undone row).
  - Delete the Book.
  - Check light and dark themes.
- [ ] **Step 4: Commit** — `git commit -m "Document the Postgres-backed Books setup"`
