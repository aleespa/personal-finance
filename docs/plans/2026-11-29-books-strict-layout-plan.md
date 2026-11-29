# Books strict layout: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Books are created from a strict workbook: bank sheets as today, investment sheets with
trade columns, a `Tickers` sheet, and no `Holdings` sheet. Nothing is inferred, and the seed is
simpler.

**Architecture:** The workbook format has exactly one reader, `books/seed.content_from_workbook`.
The dashboard pipeline (`data.create_accounts` / `create_holdings`) only reads the internal sheets
that `books/sheets.content_to_sheets` builds from Book content. Its internal `Holdings` frame stays
as it is. A new `books/sheets.workbook_to_sheets(source)` (seed, then `content_to_sheets`) is what
scripts and tests use to put a workbook through the pipeline.

**Tech Stack:** Python 3.13, pandas, Pandera, FastAPI, unittest, Postgres (test DB only), Angular
(one template line).

**Spec:** `docs/specs/2026-11-29-books-strict-layout-design.md`

## Global Constraints

- The repo is generic: fictional banks, accounts, ISINs and tickers only, in code, tests, demo
  data and docs.
- Tests use only `personal_finance_test`, run from the repo root:
  `uv run python -m unittest discover tests`.
- Web tests: `cd web && fnm exec --using=24 -- npx.cmd ng test --watch=false`.
- Investment `Type` values, exactly: `Buy`, `Sell`, `Deposit`, `Withdrawal`, `Dividend`,
  `Interest`, `Fee`.
- Signed amount: + for `Deposit`, `Sell`, `Dividend`, `Interest`; − for `Withdrawal`, `Buy`,
  `Fee`.
- `TradeDetails.shares` is negative for `Sell`. `TradeDetails.amount` is the sheet's (positive)
  `Amount`.
- Holdings rejection message (exact): `The 'Holdings' sheet is no longer read. Put each trade in
  its investment account's sheet (Type Buy or Sell) and list its ISIN in a 'Tickers' sheet.`
- Type-change rejection message (exact, on `("body", "type")`): `This account has trades; it must
  stay an Investment account.`
- Error messages use the human header and the one-based Excel row (`excel_rows`), like the
  existing ones.
- Commits:
  - on branch `strict-layout`;
  - never push, never rewrite history;
  - end every message with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` and
    `Claude-Session: https://claude.ai/code/session_01WsobNAEqVStoBB4EPZ7ek7`.

## Review Focus

These are the inputs and failure modes most likely to cause trouble, and the test that covers
each:

1. **Blank ISIN read as the text `"nan"`.** A Buy row with a blank ISIN has to be rejected, not
   accepted as ISIN `"NAN"` (Pandera's `str` coercion). Test:
   `test_buy_with_blank_isin_rejected` (Task 1).
2. **Lower-case or padded ISINs in Tickers versus the sheet.** `" xs0000000002"` in a sheet and
   `XS0000000002` in Tickers are the same ticker. Test: `test_isins_are_normalised` (Task 2).
3. **A sheet that is still a raw broker export,** with `Action` and `Total` columns but no `Type`:
   it should give a missing-columns message naming the sheet, not a crash. Test:
   `test_broker_export_sheet_rejected` (Task 1).
4. **The demo Book built through the API.** It must have an investments tab with holdings, so
   `/summary` reports `has_holdings` true. Test: the existing API test for the demo, updated in
   Task 3.
5. **Ticker sheet duplicates and blanks.** A duplicated ISIN is rejected as not unique; a blank
   `YF name` is accepted and stored as no ticker. Test: `test_tickers_sheet_rules` (Task 1).

---

### Task 1: Investment sheet and Tickers readers

**Files:**
- Modify: `personal_finance/schemas.py`
- Modify: `personal_finance/data.py`
- Test: `tests/test_validation.py` (new class `TestInvestmentSheets`)

**Interfaces:**
- **Produces:**
  - `schemas.INVESTMENT_TYPES: list[str]` (the seven values above, in that order);
  - `schemas.INVESTMENT_SCHEMA`;
  - `schemas.TICKERS_SCHEMA`;
  - `data.read_investment_data(data: dict[str, pd.DataFrame], account_id: str) -> pd.DataFrame`:
    normalised, dates parsed, validated; ISIN trimmed and upper-cased, blank ISIN/Name as NaN
    (never `"nan"`); original index kept;
  - `data.read_tickers(data: dict[str, pd.DataFrame]) -> dict[str, str | None] | None`: ISIN →
    YF name, or None when there is no `Tickers` sheet.

- [ ] **Step 1: Write the failing tests.** Build the sheets with in-memory dicts, as
  `book_fixtures` does. The tests:
  - `test_reads_investment_sheet`: a sheet with all nine columns and one row of each type is
    returned with 7 rows. `Type` is unchanged; the Buy row's `isin` is `"XS0000000002"` given
    `" xs0000000002 "`.
  - `test_missing_investment_columns`: drop `Shares` and `Price`. The error contains
    `Sheet 'Broker'` and `missing required column(s) 'Shares', 'Price'`.
  - `test_broker_export_sheet_rejected`: columns `Action, Time, ISIN, Ticker, Name, No. of shares,
    Total, Balance, Date, Transaction number`. The error contains `Sheet 'Broker'` and `'Type'`.
  - `test_unknown_type_rejected`: Type `Market buy` gives an error containing `'Type' must be one
    of Buy, Sell, Deposit, Withdrawal, Dividend, Interest, Fee` and `Excel row(s) 2`.
  - `test_negative_amount_rejected`: an error containing `'Amount' must not be negative`.
  - `test_buy_with_blank_isin_rejected`: an error containing `'ISIN' is blank on Buy/Sell rows in
    Excel row(s) 3`.
  - `test_trade_needs_name_shares_price`: on Sell rows, a blank Name gives `'Name' is blank on
    Buy/Sell rows`; Shares 0 gives `'Shares' must be more than 0 on Buy/Sell rows`; Price blank
    gives `'Price' must be 0 or more on Buy/Sell rows`. All three are reported in one error.
  - `test_non_trade_rows_may_leave_trade_columns_blank`: Deposit/Dividend rows with blank
    ISIN/Name/Shares/Price pass.
  - `test_tickers_sheet_rules`:
    - `read_tickers` with ISINs `["XS0000000001", "xs0000000002 "]` and YF names
      `["DEMO1.L", NaN]` returns `{"XS0000000001": "DEMO1.L", "XS0000000002": None}`;
    - a duplicated ISIN raises with `'ISIN' must be unique`;
    - no sheet returns None.
  - `test_account_type_message_still_lists_account_types`: an Accounts Type `Brokerage` still
    reports `must be one of Current, Savings, Credit Card, Loan, Investment`.

- [ ] **Step 2: Run** `uv run python -m unittest tests.test_validation -v`. Expected: the new
  tests FAIL (ImportError or missing attribute), and the existing tests pass.

- [ ] **Step 3: Implement the schemas and readers.**
  - **`INVESTMENT_SCHEMA`:**
    - `date` DateTime;
    - `transaction_number` float coerce nullable;
    - `type` str with `isin(INVESTMENT_TYPES)`;
    - `isin` and `name` nullable (no `str` coercion, so blanks stay NaN);
    - `shares` and `price` float coerce nullable;
    - `amount` float coerce `ge(0)`;
    - `balance` float coerce;
    - `strict=False`.
  - **`TICKERS_SCHEMA`:** `isin` str unique; `yf_name` nullable.
  - **`_allowed(column)`:** replace the hard-coded `options` dict in `format_failures` with the
    allowed values of the failing schema's `isin` check (pass the schema from `validate_sheet`;
    read `check.statistics["allowed_values"]`), so `type` lists the right values per sheet.
  - **`_header`:** stays as it is (`name` → `Name`).
  - **The Buy/Sell row checks:** a function in `data.py`. Use pandas masks on
    `type.isin(["Buy", "Sell"])` and raise one `WorkbookValidationError` listing every problem in
    the format `Sheet '<id>' has problems:\n- ...`.
  - **`read_tickers`:** trims and upper-cases ISINs before the uniqueness check, and turns blank
    `YF name` cells into None.

- [ ] **Step 4: Run** `uv run python -m unittest tests.test_validation -v`. Expected: all tests
  pass.

- [ ] **Step 5: Commit** with the message `Read investment account sheets and the Tickers sheet`.

---

### Task 2: Strict seed

**Files:**
- Modify: `personal_finance/books/seed.py`
- Modify: `tests/book_fixtures.py`
- Modify: `tests/test_seed.py`

**Interfaces:**
- **Consumes:** `read_investment_data`, `read_tickers` and `INVESTMENT_TYPES` from Task 1.
- **Produces:**
  - `content_from_workbook(sheets) -> SeedResult` keeps its signature.
  - The summary is `Created from {n} accounts and {m} entries`, plus `, {k} trades` when k > 0.
  - Fixture builders `book_fixtures.investment_sheets() -> dict[str, pd.DataFrame]`. Contents:
    - a `Broker` Investment account, covered 01/01/2025–31/03/2025;
    - rows Deposit 1000, Buy 4 × 100 of `XS0000000002` (Amount 400), Dividend 5, Sell 1 × 110
      (Amount 110), Interest 1, Fee 2, Withdrawal 50, with consistent Balances;
    - a `Tickers` sheet with `XS0000000002` → `DEMO2.L`.

  These fixtures replace `_holdings` and the Holdings-based builders, which are deleted.

- [ ] **Step 1: Rewrite the Holdings tests in `tests/test_seed.py`.**
  - **Delete:** `test_seed_created_stock_accounts_get_trade_span_block`,
    `test_broker_holdings_attach_to_existing_entries`, `test_quantity_column_is_matched`,
    `test_hand_kept_holdings_move_to_new_account`,
    `test_holdings_without_account_column_go_to_investments`,
    `test_new_account_name_collision`, `test_first_yf_name_per_isin_wins`.
  - **Add:**
    - `test_investment_entries`, using `investment_sheets()`:
      - 7 entries in date order;
      - amounts `[1000, -400, 5, 110, 1, -2, -50]`;
      - descriptions are the Name on Buy/Sell, otherwise the Type;
      - `raw["type"]` is the sheet Type.
    - `test_trades_only_on_buy_sell`:
      - exactly 2 entries have `trade`;
      - the Buy has `TradeDetails("XS0000000002", <name>, "Buy", 4.0, 100.0, 400.0)`;
      - the Sell has shares `-1.0`, amount `110.0`.
    - `test_dividend_isin_kept_as_extra_data`: a Dividend row with an ISIN has `trade is None` and
      `raw["isin"]` set.
    - `test_tickers_from_sheet`: `content.tickers == {"XS0000000002": "DEMO2.L"}`. A ticker with a
      blank YF name is not stored. (`BookContent.tickers` is `dict[str, str]`; drop None values.)
    - `test_traded_isin_missing_from_tickers`: an error contains `Sheet 'Broker'`,
      `XS0000000002` and `'Tickers'`.
    - `test_trades_without_tickers_sheet`: the same message.
    - `test_isins_are_normalised`: an ISIN of `" xs0000000002"` in the sheet matches Tickers
      `XS0000000002`.
    - `test_holdings_sheet_rejected`: the exact Holdings message from Global Constraints.
    - `test_no_accounts_sheet`: `{"Tickers": ...}` alone raises
      `The workbook has no 'Accounts' sheet.`.
    - `test_investment_block_from_coverage_columns`: the Broker block is 01/01/2025–31/03/2025.
    - `test_summary`: `"Created from 1 accounts and 7 entries, 2 trades"` for `investment_sheets()`;
      `simple_sheets()` gives `"Created from 1 accounts and 3 entries"`.
  - Update `test_no_accounts_or_holdings` to the new message, and keep the other existing tests.

- [ ] **Step 2: Run** `uv run python -m unittest tests.test_seed -v`. Expected: the new tests FAIL.

- [ ] **Step 3: Rewrite `content_from_workbook`.**
  - **Order:**
    1. Reject `Holdings`.
    2. Require `Accounts`.
    3. For each row, read the sheet with `read_investment_data` when `type == "Investment"`, else
       `read_historical_data`.
    4. Build entries.
    5. Check traded ISINs against `read_tickers`.
  - **Entries:** build investment entries with the same raw building as `_entries` (everything
    except date, balance and transaction number). Then set `amount` by the sign rule,
    `description`, and `trade` on Buy/Sell rows.
  - **Delete:**
    - `_fold_holdings`
    - `_find_entry`
    - `_trade`
    - `_trade_blocks`
    - `_tickers`
    - `_SHARE_COLUMNS`
    - `_SHARES_TOLERANCE`
    - the `read_holdings` import

- [ ] **Step 4: Run** `uv run python -m unittest tests.test_seed tests.test_books_api -v`. Expected:
  test_seed passes. test_books_api failures that use the demo workbook are expected until Task 3;
  list them.

- [ ] **Step 5: Commit** with the message `Seed Books from strict bank and investment layouts`.

---

### Task 3: One workbook reader, demo workbook and scripts

**Files:**
- Modify:
  - `personal_finance/books/sheets.py`
  - `personal_finance/data.py`
  - `data/demo_data.xlsx`
  - `debug.py`
  - `main.py`
  - every test that reads `data/demo_data.xlsx` or builds a `Holdings` sheet: `test_account_detail`,
    `test_account_stats`, `test_api`, `test_bank_colors`, `test_basic`, `test_book_sheets`,
    `test_books_api`, `test_summary`, `test_validation`
- Remove from `schemas.py`: `HOLDINGS_SCHEMA`

**Interfaces:**
- **Consumes:** `content_from_workbook` (Task 2).
- **Produces:**
  - `books.sheets.workbook_to_sheets(source) -> dict[str, pd.DataFrame]`, which is
    `content_to_sheets(content_from_workbook(read_workbook(source)).content)`. `source` is a path,
    a file-like object, or an already parsed sheets dict.
  - `data.create_accounts(sheets: dict, end_date=None)` and `data.create_holdings(sheets: dict)`
    take only pipeline sheets: delete `_sheets`'s path branch, and delete `read_holdings`.
  - `create_holdings` normalises the internal `Holdings` frame (with `normalize_column_names`)
    without Pandera, since `content_to_sheets` built it.

- [ ] **Step 1: Rebuild `data/demo_data.xlsx` with a short scratchpad script** (openpyxl). Don't
  commit the script.
  - **Delete** `Holdings`.
  - **Add `Demo Investments`:** an Investment account, bank `Demo Broker`, GBP, Active, covered
    19/09/2025–19/09/2025. Its sheet has one Buy row with the existing demo trade: 19/09/2025,
    number 1, `XS0000000001`, `Demo World Fund`, 981.107368 shares, price 3.9751, Amount 3900,
    Balance 0.
  - **Add `Example Broker ISA`:** an Investment account, bank `Example Broker`, GBP, Active, covered
    01/10/2025–31/12/2025. Its rows are those of `investment_sheets()` shifted to Oct–Dec 2025, with
    ISIN `XS0000000002` and name `Demo Bond Fund`.
  - **Add a `Tickers` sheet:** `XS0000000001` → `DEMO1.L`, `XS0000000002` → `DEMO2.L`.

  Demo account order: the existing six, then `Demo Investments`, then `Example Broker ISA`.

- [ ] **Step 2: Add `test_workbook_to_sheets` in `tests/test_book_sheets.py`.**
  - The demo gives an `Accounts` frame with 8 ids.
  - The `Holdings` frame has 3 trade rows, with `YF name` `DEMO1.L`/`DEMO2.L`.
  - Run it. Expected: FAIL (no function).

- [ ] **Step 3: Implement `workbook_to_sheets`, and trim `data.py`** as described in Interfaces.

- [ ] **Step 4: Move the tests and scripts onto the new reader.**
  - Replace every `create_accounts(<path>)`, `create_holdings(<path>)` and
    `create_*(read_workbook(<demo>))` with `create_*(workbook_to_sheets(DEMO))`.
  - Tests that built a `Holdings` sheet by hand: build investment sheets instead
    (`investment_sheets()`), or, for pure pipeline tests, a pipeline `Holdings` frame directly.
  - Delete the Holdings-sheet validation test in `test_validation.py`; Task 1 covers it.
  - Where an expected number changes because the demo gained `Example Broker ISA`:
    - update it;
    - state in the commit body which expectations changed and why (new cash account, new
      trades);
    - don't change expectations for any other reason.
  - `debug.py` and `main.py` use `workbook_to_sheets`.

- [ ] **Step 5: Run** `uv run python -m unittest discover tests` and
  `uv run python debug.py --workbook data/demo_data.xlsx`. Expected: all tests pass, and debug
  prints both investment accounts and a `Holdings` account.

- [ ] **Step 6: Commit** with the message
  `Read workbooks only through the seed; demo workbook in the strict layout`.

---

### Task 4: Trades belong to Investment accounts

**Files:**
- Modify: `personal_finance/books/edit_entries.py`, `personal_finance/books/edit_accounts.py`
- Test: `tests/test_edit_entries.py`, `tests/test_edit_accounts.py`

**Interfaces:**
- **Consumes:** `BookRows` as today.
- **Produces:** no new names.

- [ ] **Step 1: Change the tests.**
  - Delete `test_unchanged_trade_on_a_non_investment_account_is_accepted`.
  - Rename `test_changed_trade_on_a_non_investment_account_is_invalid` to
    `test_trade_on_a_non_investment_account_is_invalid`. It asserts that a resent, unchanged trade
    on a Current account is also invalid, with
    `Trades are only allowed on Investment accounts.`
  - Add `test_type_change_of_account_with_trades_rejected` in `test_edit_accounts.py`: Investment →
    Savings on an account with a trade gives `EditInvalid` with
    `(("body", "type"), "This account has trades; it must stay an Investment account.")`.
  - Add `test_type_change_without_trades_allowed`.

- [ ] **Step 2: Run** `uv run python -m unittest tests.test_edit_entries tests.test_edit_accounts -v`.
  Expected: the new and renamed tests FAIL.

- [ ] **Step 3: Implement the two rules.**
  - In `_problems`: check `_trade_problems` whenever `item.trade is not None` and the account
    isn't Investment, even if the entry is unchanged. Field checks still apply only to changed
    trades, and the comment about seeding goes.
  - In `edit_account`: reject a type change away from `Investment` when any open entry of the
    account has a trade.

- [ ] **Step 4: Run** `uv run python -m unittest discover tests`. Expected: all tests pass.

- [ ] **Step 5: Commit** with the message `Keep trades on Investment accounts only`.

---

### Task 5: Docs, help text, end-to-end check

**Files:**
- Modify:
  - `CLAUDE.md` (Workbook format; Data flow item 1; Editing)
  - `docs/specs/2026-11-28-books-design.md` (decision 7, "Create a Book", Phase 5 broker recipe
    row)
  - `web/src/app/pages/new-book/new-book.page.html` (lines 4–5)

- [ ] **Step 1: Update the docs and help text.**
  - **CLAUDE.md**, following the spec:
    - the two layouts, `Tickers`, the Holdings rejection;
    - "Seeding folds the Holdings sheet" is replaced by the strict rules;
    - `workbook_to_sheets` is the way scripts and tests put a workbook through the pipeline;
    - the internal `Holdings` frame of `content_to_sheets`.
  - **Books design:** the fold paragraph is replaced by a pointer to
    `2026-11-29-books-strict-layout-design.md`.
  - **New-book help text:**
    > An Excel workbook with an `Accounts` sheet, one sheet per account (investment accounts
    > list their trades) and, if there are trades, a `Tickers` sheet. Everything stays on this
    > machine.

- [ ] **Step 2: Run the web tests and the build.** Run
  `cd web && fnm exec --using=24 -- npx.cmd ng test --watch=false` and
  `fnm exec --using=24 -- npm.cmd run build`. Expected: all tests pass and the build succeeds.

- [ ] **Step 3: End-to-end check (controller only, on the user's machine).**
  - Run the scratchpad `check_workbook.py` against
    `C:\Users\Alejandro\Desktop\Balances 2026.10.09 (new layout).xlsx`.
  - Expected: it creates content with no errors and the version builds.
  - Print only counts: accounts, entries, trades, tickers.

- [ ] **Step 4: Commit** with the message `Document the strict workbook layout`.
