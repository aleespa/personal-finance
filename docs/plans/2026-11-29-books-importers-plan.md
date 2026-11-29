# Books importers: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let a Book hold named Python importer scripts that turn bank and broker files into
rows in the strict layouts. An import replaces a declared date range of entries and covers
it, with a preview first and undo afterwards.

**Architecture:**
- **Importers** are versioned rows in a new `importers` table, edited through the same
  `Change` / `_save` machinery as accounts.
- **Scripts** run in a child Python process (`personal_finance/imports/runner.py`) with a
  30-second limit, and return a DataFrame as JSON.
- **The output** is checked and split per account (`books/import_rows.py`).
- **A pure planner** (`books/imports.py`) turns the split rows into preview facts and a
  `Change`: close the entries in the range, add the new ones, place a coverage block, add
  tickers.
- **The API** exposes importer CRUD, try, preview and confirm.
- **The Angular app** gets an Importers page and an Import page under Manage.

**Tech Stack:** Python 3.13, pandas, Pandera, FastAPI (multipart via python-multipart,
already used), SQLAlchemy Core + Alembic, Postgres 17, Angular 22 + Material 3, Vitest.
No new dependencies.

**Spec:** `docs/specs/2026-11-29-books-importers-design.md`. Also read
`docs/specs/2026-11-29-books-strict-layout-design.md` (the layouts the output follows) and
`docs/specs/2026-11-28-books-coverage-design.md`.

## Global Constraints

- **No new dependencies, Python or npm.** HTML is parsed with `html.parser`, and the source
  editor is a plain `<textarea>`.
- **Scripts may import only** the standard library (`sys.stdlib_module_names`), `pandas` and
  `pf_import`.
- **Import rejection message (exact):** `Line N: 'module' can't be imported; importers can use
  the standard library, pandas and pf_import.`
- **Runner limit:** `TIMEOUT_SECONDS = 30`.
  - Timeout message (exact): `The importer took longer than 30 seconds.`
  - Wrong-result message (exact): `parse must return a pandas DataFrame (got <type name>).`
- **Balance chain tolerance:** `0.005`.
- **"Try with a file"** shows at most 50 rows. Counts are always complete.
- **New update kinds:** `importer change` and `import`.
- **Output-row messages** count rows of the script's output from 1 and say `row(s) N`, not
  `Excel row(s)`.
- **The repo is generic:**
  - fictional banks, accounts, ISINs and tickers only;
  - test fixtures are generated in code;
  - nothing from the user's real files.
- **Tests:**
  - `uv run python -m unittest discover tests`, from the repo root, with Docker Postgres up;
    `personal_finance_test` only;
  - web: `cd web && fnm exec --using=24 -- npx.cmd ng test --watch=false`, and the build
    with `fnm exec --using=24 -- npm.cmd run build`.
- **Commits:**
  - on branch `importers`; never push, never rewrite history;
  - every message ends with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` and
    `Claude-Session: https://claude.ai/code/session_01WsobNAEqVStoBB4EPZ7ek7`.

## Review Focus

These are the inputs most likely to cause trouble in real use, and the test that covers each:

1. **Blank or unparseable `Date`** in the output: an error naming the output rows, never a
   crash. Test: `test_blank_date_rejected` (Task 4).
2. **Dates with a time zone** (a script that forgets `tz_localize(None)`): rejected with
   `'Date' has a time zone`. Test: `test_time_zone_rejected` (Task 4).
3. **Routing values that are numbers or padded** (`" 12-34-56 1234 "`, or `1234` read as an
   int): compared as stripped strings. Test: `test_routing_values_compared_as_text` (Task 4).
4. **Importing into a closed account,** or rows after its closed date: refused with the
   account's name. Test: `test_rows_after_closed_date_rejected` (Task 5).
5. **An amount-only account whose day before `start` is covered but has no earlier entry:**
   opening balance 0. If that day is not covered, the preview asks for the balance. Tests:
   `test_opening_balance_zero_when_covered_without_entries` and
   `test_opening_balance_asked_when_uncovered` (Task 5).

---

### Task 1: Helper module and script runner

**Files:**
- Create: `personal_finance/imports/__init__.py`, `personal_finance/imports/pf_import.py`,
  `personal_finance/imports/runner.py`, `personal_finance/imports/run.py`
- Create tests: `tests/import_fixtures.py`, `tests/test_import_runner.py`

**Interfaces:**
- **Produces:**
  - `pf_import.ImportFile(name: str, data: bytes)` with:
    - `.text(encoding="utf-8-sig") -> str`
    - `.csv(encoding="utf-8-sig", **options) -> pd.DataFrame`
    - `.excel(sheet=0, header: str | None = None) -> pd.DataFrame`
    - `.html_table(header: str, encoding="utf-8") -> pd.DataFrame`
  - `pf_import.money(series) -> pd.Series`, `pf_import.dates(series, fmt: str) -> pd.Series`,
    `pf_import.clean(series) -> pd.Series`.
  - `run.run_script(source: str, file_name: str, data: bytes, timeout: float = TIMEOUT_SECONDS)
    -> pd.DataFrame`, which raises `run.ScriptFailed(message: str, line: int | None)`.
  - `run.TIMEOUT_SECONDS = 30`.
  - Fixture builders in `tests/import_fixtures.py`. Each returns `(file_name, bytes)` and the
    matching importer source as a string:
    - `html_statement()`: an HTML `.xls` in latin-1, with title rows, `Date | Description |
      Money in | Money Out | Balance`, `£1,234.56` amounts, newest first;
    - `card_xlsx()`: title rows, a header on row 7, positive charges, `Reference`, and a second
      summary sheet;
    - `multi_account_csv()`: an `Account` column with two fictional accounts, tab-padded
      `Memo`, no balance;
    - `products_csv()`: `Product` / `State` / `Fee` / `Balance`;
    - `broker_csv()`: actions, UTC times, `ID`, `Total`.

- [ ] **Step 1: Write the tests in `tests/test_import_runner.py`.**
  - **Helper tests:**
    - `test_money_parses_symbols_and_commas`: `["£1,234.56", "-12.30", ""]` gives
      `[1234.56, -12.3, 0.0]`.
    - `test_dates_need_a_format`: calling `dates(s)` without `fmt` raises `TypeError`, and
      `dates(["2026-08-16 11:09:08"], "ISO8601")` gives 16 Aug.
    - `test_clean_collapses_tabs`.
    - `test_excel_header_row_skips_title_rows` and `test_html_table_from_header_row`, both using
      the fixtures.
  - **Runner tests:**
    - `test_run_returns_dataframe`: each of the five fixture importers returns a DataFrame,
      oldest first, with the expected columns.
    - `test_run_reports_exception_with_line`: a `raise ValueError("boom")` on line 4 gives
      `ScriptFailed` with `line == 4`, and the message contains `ValueError: boom`.
    - `test_run_times_out`: `while True: pass` with `timeout=2` raises `ScriptFailed` whose
      message is the timeout text with `2` in place of `30`. (Format the message from the
      timeout argument.)
    - `test_run_rejects_non_dataframe`: `return 1` gives `parse must return a pandas DataFrame
      (got int).`
    - `test_run_survives_sys_exit`: `sys.exit(3)` gives `ScriptFailed`, not a crash.
    - `test_temporary_folder_removed`.

- [ ] **Step 2: Run** `uv run python -m unittest tests.test_import_runner -v`. Expected: FAIL
  (import errors).

- [ ] **Step 3: Implement the helpers and the runner.**
  - **`pf_import.py`** is the scratchpad prototype's module, made a part of the package. The
    controller provides its source in the dispatch.
  - **`runner.py`** (the child process), `python -I -m personal_finance.imports.runner
    <folder>`:
    1. Read `<folder>/importer.py` and `<folder>/input` with its name from
       `<folder>/name.txt`.
    2. Put `personal_finance/imports` on `sys.path`, so `import pf_import` works.
    3. Compile the source with the file name `importer` and call `parse`.
    4. Write `result.json` (`to_json(orient="split", date_format="iso", date_unit="us")`) or
       `error.json` (`{message, line}`, with `line` taken from the last traceback frame whose
       file name is `importer`).
    5. Exit with code 0 in both cases.
  - **`run.py`** (the server side): write the files into a `tempfile.TemporaryDirectory`, run
    `subprocess.run([sys.executable, "-I", "-m", "personal_finance.imports.runner", folder],
    timeout=..., capture_output=True)`, and read the result back with
    `pd.read_json(orient="split")`. Convert `Date` back to datetimes. Any other failure
    (non-zero exit, no output file) is `ScriptFailed` with stderr's last line.

- [ ] **Step 4: Run** `uv run python -m unittest tests.test_import_runner -v`. Expected: PASS.

- [ ] **Step 5: Commit** with the message `Run importer scripts in a separate process`.

---

### Task 2: Importer storage

**Files:**
- Modify: `personal_finance/books/content.py`, `personal_finance/db/tables.py`,
  `personal_finance/books/repository.py`
- Create: `personal_finance/db/migrations/versions/0003_importers.py`
- Test: `tests/test_repository.py`

**Interfaces:**
- **Produces:**
  - `content.ImporterRecord(importer_uid: UUID, name: str, source: str,
    account_uid: UUID | None, routes: dict[str, UUID] | None)`. Exactly one of `account_uid`
    and `routes` is set.
  - `BookContent.importers: list[ImporterRecord]` (default empty).
  - `BookRows.importers: list[tuple[int, ImporterRecord]]` (default empty).
  - `Closures.importers: list[int]` (default empty).
  - Table `importers`, with columns:
    - `id`, `book_id` (FK cascade), `importer_uid`, `name`, `source` (Text);
    - `account_uid` (nullable), `routes` (JSONB, nullable, values as UUID strings);
    - `valid_from`, `valid_to`.
  - Column `updates.importer_row` (Integer, nullable): the `importers.id` an import used.
  - `BookRepository.apply_update(..., importer_row: int | None = None)`.

- [ ] **Step 1: Write the tests in `tests/test_repository.py`.**
  - `test_importer_round_trip`: one with `account_uid` and one with `routes`; `load_rows` and
    `load_content` return them equal.
  - `test_importer_versioned_and_undone`: save, then close and re-add with new source in
    update 2, then undo 2. The old source is open again.
  - `test_import_update_records_importer_row`.
  - `test_delete_book_removes_importers`.

- [ ] **Step 2: Run** `uv run python -m unittest tests.test_repository -v`. Expected: the new
  tests FAIL.

- [ ] **Step 3: Implement the storage.**
  - Add the record, table and migration, created like `0002_blocks.py`.
  - Extend `_read_rows`, `_insert_content`, `apply_update`'s closure loop and `undo`'s table
    tuple with `importers`.
  - `editing.preview` carries `importers`, with closed ones removed and added ones appended.

- [ ] **Step 4: Run** `uv run python -m unittest discover tests`. Expected: all tests pass.

- [ ] **Step 5: Commit** with the message `Store importers as versioned Book rows`.

---

### Task 3: Saving and deleting importers

**Files:**
- Create: `personal_finance/books/edit_importers.py`
- Modify: `personal_finance/books/edit_accounts.py` (`delete_account`)
- Test: `tests/test_edit_importers.py`, `tests/test_edit_accounts.py`

**Interfaces:**
- **Consumes:** `ImporterRecord`, `BookRows.importers`, `Closures.importers` (Task 2).
- **Produces:**
  - `check_source(source: str) -> list[tuple[tuple, str]]`, with problems under
    `("body", "source")`.
  - `ImporterInput(name: str, source: str, account_uid: UUID | None,
    routes: dict[str, UUID] | None)`.
  - `add_importer(rows, data: ImporterInput) -> Change`.
  - `edit_importer(rows, importer_uid: UUID, data: ImporterInput) -> Change`.
  - `delete_importer(rows, importer_uid: UUID) -> Change`.
  - `KIND = "importer change"`.
  - Summaries: `Added importer <name>`, `Saved importer <name>`, `Deleted importer <name>`.

- [ ] **Step 1: Write the tests.**
  - **`check_source`:**
    - `test_syntax_error_reported_with_line`: a message starting `Line 3:`.
    - `test_parse_function_required`: no `parse`, or `parse(a, b)`, gives
      `The importer must define parse(file).`
    - `test_disallowed_import`: `import requests` on line 2 gives exactly
      `Line 2: 'requests' can't be imported; importers can use the standard library, pandas and pf_import.`
      Also check `from numpy import x` and `import pandas.io` (allowed, since the top-level
      module is pandas).
    - `test_allowed_imports`: `import re, datetime`, `import pandas as pd` and
      `from pf_import import money` pass.
  - **Target and name:**
    - `test_target_exactly_one`;
    - `test_route_values_not_blank`;
    - `test_target_account_must_exist`;
    - `test_name_required_and_unique`.
  - **Changes:**
    - `test_edit_closes_and_readds`: same uid; unchanged input gives `Nothing to save.`
    - `test_delete_importer`.
  - **In `test_edit_accounts.py`:** `test_delete_account_used_by_importer_refused` raises
    `NeedsConfirmation` with `Account <id> is used by importer <name>. Delete the importer
    first.` This is always refused, even with `with_entries`.

- [ ] **Step 2: Run** `uv run python -m unittest tests.test_edit_importers tests.test_edit_accounts -v`.
  Expected: the new tests FAIL.

- [ ] **Step 3: Implement it.** Use `ast`. The allowed top-level modules are
  `sys.stdlib_module_names | {"pandas", "pf_import"}`. Relative imports are rejected with the
  same message.

- [ ] **Step 4: Run** the same command. Expected: PASS.

- [ ] **Step 5: Commit** with the message `Save and delete importers with source checks`.

---

### Task 4: Checking and splitting script output

**Files:**
- Create: `personal_finance/books/import_rows.py`
- Modify:
  - `personal_finance/schemas.py`: `excel_rows(index, offset=2)`, and `validate_sheet` /
    `format_failures` gain `where: str = "Excel row(s)"` and `offset: int = 2`;
  - `personal_finance/data.py`: `_check_trades(rows, label, where="Excel row(s)", offset=2)`;
  - `personal_finance/books/seed.py`: make `_entries` public as
    `entries_from_rows(account_uid, rows, investment) -> list[EntryRecord]`, used by both the
    seed and imports.
- Test: `tests/test_import_rows.py`

**Interfaces:**
- **Consumes:** `ImporterRecord` (Task 2); the fixtures and `run_script` (Task 1) for
  realistic frames.
- **Produces:**
  - `split_output(frame: pd.DataFrame, importer: ImporterRecord,
    accounts: dict[UUID, AccountRecord]) -> dict[UUID, list[EntryRecord]]`. Entries carry
    `balance = nan` when the output has no `Balance`, `amount` signed, the trade on Buy/Sell,
    `raw` extras, `description` and `external_id` (`reference`). Transaction numbers are
    1..n per date in output order.
  - It raises `ImportProblems(lines: list[str])`, a `ValueError`.

- [ ] **Step 1: Write the tests in `tests/test_import_rows.py`.**
  - **Splitting:**
    - `test_single_account_cash_rows`: the HTML fixture gives 1 account, with amounts and
      balances taken from the output.
    - `test_routed_rows`: the multi-account fixture with routes to two accounts gives 2
      lists.
  - **Rejections:**
    - `test_unmapped_account_values`: `Account value(s) '…' are not in the importer's routing
      table.`
    - `test_routing_values_compared_as_text`: `" 1234 "` and the int `1234` both match route
      `"1234"`.
    - `test_account_column_without_routes`: `The output has an 'Account' column, but the
      importer sends rows to one account.`
    - `test_missing_date_column`; `test_blank_date_rejected`: `'Date' is blank or not a date
      in row(s) 3`.
    - `test_time_zone_rejected`: `'Date' has a time zone; use .dt.tz_localize(None).`
    - `test_needs_amount_or_balance`: `The output needs an 'Amount' or a 'Balance' column.`
    - `test_not_oldest_first`: `Rows must be oldest first; row 5 is earlier than row 4.`
  - **Investment accounts:**
    - `test_investment_rows_follow_layout`: the broker fixture routed to an Investment account
      gives trades with Sell shares negative and signed amounts. An unknown `Type` is reported
      with `row(s) N`.
    - `test_numbering_per_date`.
    - `test_extra_columns_kept_in_raw`.
  - **Workbook messages unchanged:** the existing `tests.test_validation` and
    `tests.test_seed` still pass.

- [ ] **Step 2: Run** `uv run python -m unittest tests.test_import_rows -v`. Expected: FAIL.

- [ ] **Step 3: Implement it.**
  - Normalise the headers with `normalize_column_names`.
  - Validate each account's frame against `INVESTMENT_SCHEMA`, or a new `IMPORT_CASH_SCHEMA`
    (`date` DateTime, `amount`/`balance` float nullable, `strict=False`), with
    `where="row(s)"`, `offset=1` and sheet label `Output for '<account id>'`. Trade checks go
    through `_check_trades` the same way.
  - Build entries with `entries_from_rows`. Collect every problem before raising.

- [ ] **Step 4: Run** `uv run python -m unittest tests.test_import_rows tests.test_validation tests.test_seed -v`.
  Expected: PASS.

- [ ] **Step 5: Commit** with the message `Check importer output and split it per account`.

---

### Task 5: Import planner

**Files:**
- Create: `personal_finance/books/imports.py`
- Test: `tests/test_imports.py`

**Interfaces:**
- **Consumes:**
  - `split_output` (Task 4);
  - `coverage.place_block`, `coverage.covered` or an equivalent day-in-blocks check, and
    `edit_coverage._confirmation` for the overlap wording (make it public as
    `overlap_message`).
- **Produces:**
  - `plan_import(rows: BookRows, importer: ImporterRecord, parsed: dict[UUID, list[EntryRecord]],
    file_name: str, start: date | None, end: date | None, opening_balances: dict[UUID, float],
    tickers: dict[str, str]) -> ImportPlan`.
  - `ImportPlan`:
    - `start: date`, `end: date`;
    - `accounts: list[AccountPlan]`;
    - `missing_tickers: list[str]`;
    - `errors: list[str]`;
    - `overlaps: bool`;
    - `change: Change | None` (None when there are errors).
  - `AccountPlan`:
    - `account_uid`, `account_id`;
    - `entries: list[EntryRecord]` (balances filled);
    - `replaced: int`;
    - `overlap_message: str | None`;
    - `opening_balance: float | None`, `needs_opening_balance: bool`;
    - `closing_balance: float`;
    - `next_entry_balance: float | None`.
  - `change.kind == "import"`. The summary is `Import <importer name>: <account> <n> entries
    (<k> replaced)[, <account> ...], <start %d %b>–<end %d %b %Y>`. Leave out ` (0 replaced)`.

- [ ] **Step 1: Write the tests in `tests/test_imports.py`.** Use `BookRows` built in code,
  with `book_fixtures` helpers where they fit.
  - **Range and replace:**
    - `test_default_range_is_first_to_last_date`.
    - `test_given_range_must_contain_rows`: rows outside give `<account>: row(s) N are outside
      01/08/2026–28/11/2026.`
    - `test_replaces_entries_in_range`: 3 existing entries in the range are closed, the new
      ones are added, `replaced == 3`, and entries outside the range are untouched.
    - `test_coverage_block_placed`: an overlapping block is trimmed, `overlaps` is True, and
      `overlap_message` names the dates.
  - **Balances:**
    - `test_balance_column_used_and_chain_checked`: a break gives `<account>: the balance in
      row(s) 4 doesn't follow from the previous balance and the amount.` The tolerance is
      0.005.
    - `test_computed_balance_from_opening`: the covered day before `start` has an entry with
      balance 100, so the balances are 100 + the running sum.
    - `test_opening_balance_zero_when_covered_without_entries`.
    - `test_opening_balance_asked_when_uncovered`: `needs_opening_balance`, and an error
      `<account>: enter the balance at the end of <dd/mm/yyyy>.` A given `opening_balances`
      value removes the error and wins over a computed one.
    - `test_next_entry_balance_reported`.
  - **Closed accounts and tickers:**
    - `test_rows_after_closed_date_rejected`.
    - `test_missing_tickers_listed`: traded ISINs not in the Book are listed. A given
      `tickers` value is added to the change; a blank one is not stored.
  - **Summary:** `test_summary_text`.

- [ ] **Step 2: Run** `uv run python -m unittest tests.test_imports -v`. Expected: FAIL.

- [ ] **Step 3: Implement `plan_import`.** Ranges and dates are whole days.

- [ ] **Step 4: Run** `uv run python -m unittest tests.test_imports -v`. Expected: PASS.

- [ ] **Step 5: Commit** with the message `Plan imports: replace a range, balances, coverage`.

---

### Task 6: API

**Files:**
- Create: `personal_finance/api/import_routes.py`
- Modify: `personal_finance/api/edit_models.py` (or a new `import_models.py`),
  `personal_finance/api/main.py` (router), `personal_finance/api/edit_routes.py`
  (`_save` gains `file` and `importer_row`, passed to `apply_update`)
- Test: `tests/test_import_api.py`

**Interfaces:**
- **Consumes:** Tasks 1 to 5.
- **Produces:** the endpoints below, all under `/api/books/{book}`.
  - **`GET importers`** → `{base_update, importers: [{importer_uid, name, source,
    account_uid, routes}]}`.
  - **`POST importers`** and **`PATCH importers/{uid}`** (`{base_update, name, source,
    account_uid, routes}`), and **`DELETE importers/{uid}?base_update=`** → 201 `UpdateInfo`.
    422 problems are under `body.*`.
  - **`POST importers/try`** (multipart: `source`, `file`) → `{columns: [str], rows:
    [first 50 as JSON-safe dicts], row_count: int, error: {message, line} | null,
    unmapped_values: [str]}`. `unmapped_values` needs the optional form field `routes`, a
    JSON string.
  - **`POST imports/preview`** (multipart):
    - fields: `file`, `importer_uid`, `base_update`, and optionally `start`, `end`,
      `opening_balances` (JSON string `{uid: number}`) and `tickers` (JSON string
      `{isin: yf}`);
    - returns `{start, end, accounts: [{account_uid, account_id, rows: [first 200], row_count,
      replaced, overlap_message, opening_balance, needs_opening_balance, closing_balance,
      next_entry_balance}], missing_tickers, errors: [str], overlaps}`;
    - script failures go in `errors` as `Line N: <message>`.
  - **`POST imports`**: the same multipart plus `confirm` (bool).
    - 422 `{detail: [{loc: ["body"], msg}]}` for each error.
    - 409 `NeedsConfirmation` when `overlaps` and not `confirm`.
    - 409 `StaleUpdate`.
    - Otherwise it goes through `_save` (so the version is built and coverage checked) with
      `file=(file_name, bytes)` and `importer_row=<row id>`, and returns 201 `UpdateInfo`.

- [ ] **Step 1: Write the tests in `tests/test_import_api.py`.** Use the TestClient with the
  test DB, as `tests/test_books_api.py` does.
  - **Importers:**
    - `test_importer_crud_and_history`.
    - `test_importer_save_rejects_bad_import` (422 with the exact message).
  - **Try:**
    - `test_try_returns_rows_and_error`: a working source gives columns and rows; a raising
      source gives `error.line`.
  - **Preview and confirm:**
    - `test_preview_then_confirm_card`:
      - an empty Credit Card account plus the card fixture;
      - the preview needs the opening balance, because the day before isn't covered;
      - confirming with `opening_balances` gives 201;
      - the account's entries and coverage match;
      - the update has the file.
    - `test_confirm_with_errors_is_422`.
    - `test_overlap_needs_confirm` (409, then 201 with `confirm`).
    - `test_confirm_stale_is_409`.
    - `test_undo_import_restores_entries`.
    - `test_broker_import_adds_trades_and_tickers`.

- [ ] **Step 2: Run** `uv run python -m unittest tests.test_import_api -v`. Expected: FAIL.

- [ ] **Step 3: Implement the routes.**
  - Script runs happen in the sync route functions (the thread pool), as the dashboard
    endpoints do.
  - `importer_row` is the open row id of the importer, read from `BookRows.importers`.

- [ ] **Step 4: Run** `uv run python -m unittest discover tests`. Expected: all tests pass.

- [ ] **Step 5: Commit** with the message `Importer and import endpoints`.

---

### Task 7: Importers page (web)

**Files:**
- Create: `web/src/app/pages/importers/importers.page.{ts,html,scss,spec.ts}`
- Modify: `web/src/app/core/models.ts`, `web/src/app/core/api.service.ts` (+ spec),
  `web/src/app/app.routes.ts` (`manage/importers`, using the `manage` route base and the
  unsaved-changes guard), `web/src/app/app.html` (Manage → Importers)

**Interfaces:**
- **Consumes:** the Task 6 endpoints.
- **Produces:**
  - `ApiService` methods:
    - `importers(bookId)`
    - `addImporter(bookId, body)`, `saveImporter(bookId, uid, body)`,
      `deleteImporter(bookId, uid, baseUpdate)`
    - `tryImporter(bookId, source, file, routes?)`
    - `previewImport(bookId, form)`, `confirmImport(bookId, form)`
  - `Importer`, `ImportPreview` and `TryResult` types in `models.ts`.

- [ ] **Step 1: Write the specs.**
  - `api.service.spec.ts`: each method hits the right URL and method, and multipart bodies are
    `FormData`.
  - `importers.page.spec.ts`:
    - the list renders;
    - New fills the template, which contains `def parse(file):` and
      `from pf_import import`;
    - "Try with a file" shows the column list, a table of rows, and an error with its line
      number;
    - `unmapped_values` are offered as new rows of the routing table;
    - Save sends `base_update` and calls `BookService.afterSave`;
    - a 422 shows the messages next to the source;
    - leaving with unsaved changes is guarded.

- [ ] **Step 2: Run** `cd web && fnm exec --using=24 -- npx.cmd ng test --watch=false`.
  Expected: the new specs FAIL.

- [ ] **Step 3: Implement the page.**
  - Material form fields for the name.
  - Target: a toggle between one account (a select) and a routing table (value → account
    select).
  - The source in a `<textarea class="source" spellcheck="false">` in a monospace font.
  - "Try with a file" uses a file input.

- [ ] **Step 4: Run** the web tests and the build. Expected: both pass.

- [ ] **Step 5: Commit** with the message `Importers page`.

---

### Task 8: Import page (web)

**Files:**
- Create: `web/src/app/pages/import/import.page.{ts,html,scss,spec.ts}`
- Modify: `web/src/app/app.routes.ts` (`manage/import`), `web/src/app/app.html`
  (Manage → Import)

**Interfaces:**
- **Consumes:** the `ApiService` methods and types from Task 7.

- [ ] **Step 1: Write the specs.**
  - Choosing an importer and a file calls `previewImport`.
  - The range fields are filled from the preview, and changing them previews again.
  - Each account section shows `row_count`, `replaced`, the overlap message, opening/closing
    balances and the next entry's balance.
  - `needs_opening_balance` shows a number field; entering it previews again with
    `opening_balances`.
  - `missing_tickers` show fields.
  - `errors` are listed and Confirm is disabled.
  - Confirm with `overlaps` asks for confirmation and sends `confirm=true`.
  - After a 201: `afterSave`, a snackbar with the summary, and navigation to History.

- [ ] **Step 2: Run** the web tests. Expected: FAIL.

- [ ] **Step 3: Implement the page.** The rows table shows the first 200 rows, with "Showing
  200 of N" when there are more.

- [ ] **Step 4: Run** the web tests and the build. Expected: both pass.

- [ ] **Step 5: Commit** with the message `Import page`.

---

### Task 9: Docs and end-to-end check

**Files:**
- Modify: `CLAUDE.md` (Architecture: importers, runner, import flow, endpoints, update kinds;
  Frontend pages), `docs/specs/2026-11-28-books-design.md` (Recipe section, "Import a bank
  file", API and phases point to the importers design; Phase 5 merged into Phase 4),
  `docs/specs/2026-11-28-books-coverage-design.md` ("Effect on Phase 4" points to the importers
  design)

- [ ] **Step 1: Update the docs** to match the code as built.

- [ ] **Step 2: Run** the full Python suite, the web tests and the build. Expected: all pass.

- [ ] **Step 3: End-to-end check (controller only).**
  - Start the app on a scratch Book in `personal_finance_test`, or in the user's DB only with
    the user's say-so.
  - Paste the five scratchpad example importers and preview each of the user's five example
    files.
  - Report only counts: rows, accounts, replaced, errors.

- [ ] **Step 4: Commit** with the message `Document importers`.
