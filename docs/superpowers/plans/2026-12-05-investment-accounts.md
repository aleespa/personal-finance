# Investment Accounts Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Value each Investment account's own trades into its balance and remove the Holdings pseudo-account and its bank row.

**Architecture:** The pipeline values each Investment account's trades with `get_historical_holdings` and stores the frame on its `Account`; `calculate_balance` adds the invested cost basis to the cash. A combined frame (per-account frames summed) feeds the Investments page and unrealized gains. The Holdings bank row, column and special cases go, with migration `0002` and a backup upgrade step.

**Tech Stack:** Python 3.13, pandas, FastAPI, SQLAlchemy Core + Alembic, Postgres; Angular 22 + Vitest.

**Spec:** `docs/superpowers/specs/2026-12-05-investment-accounts-design.md`

## Global Constraints

- Balances use cost basis (average cost, `balance` = invested), never market value.
- Totals must not change: the sum over accounts equals the old sum including Holdings.
- Generic repo: fictional names only in code, tests, docs.
- Python tests: `uv run python -m unittest discover tests` from the repo root (Postgres up, `_test` DB).
- Web tests: `cd web && fnm exec --using=24 -- npx.cmd ng test --watch=false`; build: `fnm exec --using=24 -- npm.cmd run build`.
- Commit trailer:
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` and
  `Claude-Session: https://claude.ai/code/session_01WsobN88TCspYDJon2pRZhC`.

## Review Focus

- An Investment account closed with a `closed_date`: its whole balance (cash and invested) is 0 after that date.
- The same ISIN bought in two accounts: each account's balance counts only its own shares; the combined frame sums them under one asset name.
- An Investment account whose first trade comes after its first cash entry: no invested amount before the trade, no NaN in `merged_balances`.
- A version cut before any trade (`as_of` earlier than the first trade): no investment frames, `has_holdings` false, holdings charts 409.
- A restored backup made at revision `0001` with a Holdings bank row: restores with the row dropped and no `holdings` field.

---

### Task 1: Per-account valuation in the pipeline

**Files:**
- Modify: `personal_finance/account.py`, `personal_finance/data.py`, `personal_finance/books/sheets.py`, `personal_finance/holdings.py`, `personal_finance/books/version.py`
- Test: `tests/test_book_sheets.py`, `tests/test_basic.py`

**Interfaces:**
- Produces: `Account.investments: Optional[pd.DataFrame] = None` (the `get_historical_holdings` output for that account's trades; `date` column plus `balance`, `valuation`, per-asset `<name>`, `<name>_valuation`, `<name>_invested`).
- Produces: `combine_investments(frames: list[pd.DataFrame]) -> Optional[pd.DataFrame]` in `holdings.py`: frames reindexed to the union of their dates (missing values 0), summed column by column (`transaction_number` dropped), `date` as a column, sorted by date; None for an empty list.
- Produces: `LoadedVersion.investments: Optional[pd.DataFrame]` (the combined frame); `LoadedVersion.holdings` stays the all-trades frame, now with an `account` column.
- Produces: `create_accounts` no longer adds a "Holdings" account.

- [ ] **Step 1: Write the failing tests**

In `tests/test_book_sheets.py`, `test_version_matches_the_raw_workbook`:
replace `ids + ["Holdings"]` with `ids`, and replace the Holdings assertion with per-account checks:

```python
        for name in ("Demo Investments", "Example Broker ISA"):
            account_cost = ...  # the same average-cost loop, run on workbook[name] only
            cash = workbook[name].sort_values(["date", "transaction_number"]).iloc[-1]["balance"]
            self.assertAlmostEqual(merged[name].iloc[-1], cash + account_cost, places=6)
        self.assertNotIn("Holdings", merged.columns)
```

Add `test_combined_investments_sum_the_accounts`: build the DEMO version; assert
`version.investments["balance"].iloc[-1]` equals the sum of both accounts'
`investments["balance"].iloc[-1]`, and that `version.holdings["account"]` holds both
account ids.

In `tests/test_basic.py`, replace the Holdings assertions (lines ~34–63) with: no "Holdings"
id; each Investment account's `investments` is a DataFrame with a `valuation` column.

- [ ] **Step 2: Run them to verify they fail**

Run: `uv run python -m unittest tests.test_book_sheets tests.test_basic`
Expected: FAIL ("Holdings" still present / `investments` missing).

- [ ] **Step 3: Implement**

- `books/sheets.content_to_sheets`: add an `Account` column (the account's `account_id`) to the internal Holdings frame.
- `data.create_accounts`: for each Investment account with trades in that frame, set `investments=get_historical_holdings(its rows, end_date)`; drop the "Holdings" account.
- `Account.calculate_balance`: after forward-filling cash, add `investments` `balance` reindexed to the full dates (forward-filled, then 0), before the `closed_date` zeroing.
- `holdings.combine_investments` as in Interfaces; `build_version` sets `investments=combine_investments([a.investments for a in accounts.values() if a.investments is not None])`.

- [ ] **Step 4: Run the tests to verify they pass**

Run: `uv run python -m unittest tests.test_book_sheets tests.test_basic`
Expected: PASS (other suites fail until Task 2; that is expected).

- [ ] **Step 5: Commit** — `git commit -m "Value investments per Investment account"`

### Task 2: Dashboard reads the accounts, not Holdings

**Files:**
- Modify: `personal_finance/summary.py`, `figures/holdings_pnl.py`, `api/routes.py`, `account_stats.py`, `figures/account_detail.py`, `bank_stats.py`, `figures/balance_pie_chart.py`, `figures/bank_colors.py`
- Test: `tests/test_summary.py`, `test_holdings_pnl.py`, `test_account_stats.py`, `test_account_detail.py`, `test_bank_stats.py`, `test_bank_colors.py`, `test_api.py`, `test_books_api.py`

**Interfaces:**
- Consumes: `Account.investments`, `LoadedVersion.investments` (Task 1).
- Produces: `plot_holdings_pnl(investments: Optional[pd.DataFrame], start_date, end_date)`; `account_stats(accounts, coverage=None, end_date=None)`; `account_entries(accounts, account_id)`; `plot_account_activity(accounts, account_id)`; `has_holdings = version.investments is not None`.

- [ ] **Step 1: Write the failing tests**

- `test_account_stats`: `test_investment_buy_is_not_a_fall` — for the DEMO "Demo Investments" account, the row's `largest_decrease` is not on a Buy date and `balance` equals `merged_balances` last value; remove the Holdings row test.
- `test_summary`: `unrealized_gains` equals the sum over Investment accounts of `valuation - balance` at the last row.
- `test_holdings_pnl`: build the input frame directly (no AccountList) and call `plot_holdings_pnl(frame, None, None)`; `None` input returns None.
- `test_balance_pie` (in `test_bank_colors.py`): an Investment account tile has children `<account>_<asset>` per held asset plus `<account>_Cash` when cash > 0; the account tile's value equals its children's sum; no "Holdings" tile.
- `test_bank_stats`: no "Holdings" row; the Demo Broker row's balance includes its account's invested amount.
- `test_api` / `test_books_api`: the accounts list has no "Holdings"; every account has a uid; `meta.has_holdings` is true for DEMO.

- [ ] **Step 2: Run them to verify they fail**

Run: `uv run python -m unittest tests.test_account_stats tests.test_summary tests.test_holdings_pnl tests.test_bank_colors tests.test_bank_stats tests.test_api tests.test_books_api`
Expected: FAIL.

- [ ] **Step 3: Implement**

- `summary._unrealized_gains`: sum over accounts with `investments` of last row `valuation - balance`; None when none.
- `holdings_pnl`: read the given frame instead of `accounts["Holdings"]`.
- `routes`: pass `workbook.investments` to the P&L chart; `has_holdings=workbook.investments is not None`; drop the `holdings` arguments to stats/entries/activity.
- `account_stats`: remove `HOLDINGS`, `_holdings_entries`, the `is_holdings` branches and `_HOLDINGS_COLUMNS`; for an account with `investments`, add its `balance` on each entry's date (normalized, forward-filled) to the recorded entries' `balance` and recompute `change`.
- `account_detail.plot_account_activity`: drop the Holdings branch and parameter.
- `bank_stats`: drop the Holdings branches and the `not b.holdings` filter.
- `bank_colors`: drop `HOLDINGS`, `HOLDINGS_BRAND` and the Holdings group.
- `balance_pie_chart`: drop the Holdings section; for an account with `investments`, add per-asset tiles (latest row on or before the month-end, `<asset>_invested` > 0, coloured `POSITIVE`/`NEGATIVE` by that asset's P&L) and a "Cash" tile (account balance minus invested, when > 0) as its children, and set the account tile's value to their sum.

- [ ] **Step 4: Run the full Python suite**

Run: `uv run python -m unittest discover tests`
Expected: only the bank-storage tests of Task 3 may still fail.

- [ ] **Step 5: Commit** — `git commit -m "Dashboard: investments in their accounts, no Holdings account"`

### Task 3: Remove the Holdings bank row

**Files:**
- Create: `personal_finance/db/migrations/versions/0002_no_holdings_bank.py`
- Modify: `db/tables.py`, `books/content.py`, `books/banks.py`, `books/seed.py`, `books/edit_banks.py`, `books/edit_accounts.py`, `books/repository.py`, `books/backup.py`, `api/edit_models.py`, `api/edit_routes.py`, `books/version.py` (comment)
- Test: `tests/test_db.py`, `test_backup.py`, `test_banks.py`, `test_banks_storage.py`, `test_edit_banks.py`, `test_edit_accounts.py`, `test_seed.py`

**Interfaces:**
- Produces: `BankRecord(bank_uid, name, color)` (no `holdings`); `BankOut` without `holdings`; `UPGRADES["0001"]`; head revision `"0002"`.

- [ ] **Step 1: Write the failing tests**

- `test_db`: head is `"0002"`; schema matches `tables.py`.
- `test_backup`: pin test expects `revision_history() == ["0001", "0002"]` and banks columns without `holdings`; new `test_restores_0001_backup_without_holdings_bank`: a backup whose manifest says `0001` with a banks row `holdings: true` and one `holdings: false` reads back with only the second, and no `holdings` key.
- `test_banks_storage`: `finalize_banks` adds no row for a Book without banks; seeding stores only the workbook's banks.
- `test_edit_accounts`: "Holdings" is accepted as an account id (`RESERVED_IDS` = `{"total", "Accounts"}`); "Holdings" is accepted as a bank name.
- Remove the Holdings-bank tests in `test_edit_banks` and `test_banks`.

- [ ] **Step 2: Run them to verify they fail**

Run: `uv run python -m unittest tests.test_db tests.test_backup tests.test_banks tests.test_banks_storage tests.test_edit_banks tests.test_edit_accounts tests.test_seed`
Expected: FAIL.

- [ ] **Step 3: Implement**

- Migration `0002` (down_revision `0001`): `DELETE FROM banks WHERE holdings`, then drop column `banks.holdings`; downgrade re-adds the column (`server_default false`) without rows.
- `UPGRADES["0001"]`: drop banks rows with `holdings` true, then delete the `holdings` key from the rest.
- Remove `holdings` from `tables.banks`, `BankRecord`, repository read/insert, `BankOut`/`edit_routes`; remove `HOLDINGS_NAME`, `HOLDINGS_COLOR`, the Holdings row in `finalize_banks` and `seed`, the Holdings rule in `edit_banks`, the `bank.holdings` checks in `banks.py` and `edit_accounts.py`; `_RESERVED` = `{NO_BANK.casefold()}`.

- [ ] **Step 4: Run the full Python suite**

Run: `uv run python -m unittest discover tests`
Expected: OK.

- [ ] **Step 5: Commit** — `git commit -m "Drop the Holdings bank row (migration 0002)"`

### Task 4: Frontend without Holdings

**Files:**
- Modify: `web/src/app/core/models.ts`, `pages/accounts/accounts.page.ts`, `pages/accounts/accounts.page.html`, `pages/overview/banks-card.component.ts`, `pages/manage-accounts/account-form.dialog.ts`, and the specs that mention Holdings.

**Interfaces:**
- Consumes: `BankOut` without `holdings`; `AccountInfo.uid: string`.

- [ ] **Step 1: Write the failing tests**

- `accounts.page.spec`: an Investment account shows the coverage timeline and an "Edit entries" link; the entries heading is "Entries".
- `banks-card.component.spec`: every bank row (except "No bank") can be renamed.

- [ ] **Step 2: Run them to verify they fail**

Run: `cd web && fnm exec --using=24 -- npx.cmd ng test --watch=false`
Expected: FAIL.

- [ ] **Step 3: Implement**

Remove `BankOut.holdings`, the `!b.holdings` filters, `HOLDINGS` in the banks card, the `'Holdings'` checks in the Accounts page; `AccountInfo.uid: string`; update comments; drop Holdings fixtures from specs.

- [ ] **Step 4: Run web tests and build**

Run the web tests, then `fnm exec --using=24 -- npm.cmd run build`.
Expected: all pass; build completes.

- [ ] **Step 5: Commit** — `git commit -m "UI: no Holdings account or bank"`

### Task 5: Docs

**Files:** `CLAUDE.md`, `README.md`

- [ ] **Step 1:** Update CLAUDE.md: data flow (per-account `investments`, combined frame, no Holdings account), Styling (no Holdings group/brand), Banks (no Holdings row), backups (`UPGRADES["0001"]`, head `0002`), schema note (two revisions). README: investments belong to their accounts.
- [ ] **Step 2:** Run `grep -n "Holdings" CLAUDE.md README.md` and check every remaining mention is the internal trades frame or the rejected workbook sheet.
- [ ] **Step 3: Commit** — `git commit -m "Docs: investments belong to their accounts"`
