# Dashboard Pages Reshuffle Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reorganise the dashboard pages: a Balances chart with View/Window on the Overview, a treemap for any day, a Banks page, a richer Entries table and a Balances grid on Accounts (Transactions page removed), and a full-width Manage accounts table.

**Architecture:** Three small backend changes (a `window` on `charts/account-line`, a daily `charts/balance-treemap`, more columns in `GET entries`), then frontend moves. The Overview switches between the two existing chart endpoints; the Transactions page becomes a component on Accounts.

**Tech Stack:** FastAPI, pandas, Plotly (Python); Angular 22 + Material, AG Grid, Vitest.

**Spec:** `docs/superpowers/specs/2026-12-06-dashboard-pages-reshuffle-design.md`

## Global Constraints

- Generic repo: fictional banks/accounts only in code, tests, docs.
- Python tests: `uv run python -m unittest discover tests` (Postgres up). Web tests: `cd web && fnm exec --using=24 -- npx.cmd ng test --watch=false`.
- Every datepicker: `provideDayFirstDateAdapter()`, `pfDateText`, a `mat-error`, `[value]` bound to a computed `Date | null`.
- Buttons use the unified Material API; tables `mat-table` except AG Grid grids; shared layout classes from `styles.scss`.
- Window options exactly: Daily (1), 7-day (7, default), 30-day (30), 90-day (90). View options: None, Bank, Account; Window shown only for None.

## Review Focus

1. Treemap on a day before an account's first entry, or after it closed: that account has no tile (NaN/0 balances are not positive).
2. Treemap date before the version's first date: still a 422 ("No balances on or before ...").
3. Balances Total with an account that has no balance yet on a row (null cell): counts as 0, not NaN.
4. Entries columns: an account whose descriptions are all empty shows no Description column; an Investment account with trades shows Type/ISIN/Name/Shares/Price only on trade rows (others blank).
5. Old `/books/:id/transactions` links redirect to Accounts instead of the Books list.

---

### Task 1: `window` on the account line

**Files:**
- Modify: `personal_finance/figures/account_line.py`, `personal_finance/api/routes.py` (`account_line_chart`)
- Test: `tests/test_account_detail.py`, `tests/test_api.py`

**Interfaces:**
- Produces: `plot_line_chart_account_plotly(accounts, account_id, window: int = 7, uncovered=None)`; `GET .../charts/account-line?account=&window=` (`window: int = Query(7, ge=1)`; 422 below 1). `smooth` is removed.

- [ ] **Step 1: Tests.** In `test_account_detail.py` replace the smooth tests: `test_window_one_is_daily` (`window=1` y equals the account's daily balance), `test_smoothed_by_default` (default != `window=1`), `test_window_30_is_rolling_mean` (y equals `balance.rolling(30, min_periods=1).mean()`). In `test_api.py` change `smooth="false"` to `window=1`, add `window=30` and a 422 for `window=0`.
- [ ] **Step 2: Run, expect FAIL** (unexpected keyword `window`).
- [ ] **Step 3: Implement.** Rolling window `window` with `min_periods=1`; skip rolling when 1. Update the docstring.
- [ ] **Step 4: Run the two test modules, expect PASS.**
- [ ] **Step 5: Commit** `Account line takes a smoothing window`.

### Task 2: Treemap for any day

**Files:**
- Modify: `personal_finance/figures/balance_pie_chart.py`, `personal_finance/api/routes.py` (`balance_treemap_chart`)
- Test: `tests/test_bank_colors.py`, `tests/test_api.py`

**Interfaces:**
- Produces: `plot_account_balance_pie(accounts, selected_date, colors)` uses the daily `merged_balances` row of the last date <= `selected_date` (ValueError "No balances on or before the selected date." when none). `GET .../charts/balance-treemap?date=YYYY-MM-DD` (query name `date`, replaces `month`; default the last date).

- [ ] **Step 1: Tests.** `test_treemap_uses_that_days_balances`: pick a mid-month date in the demo data; the sum of account tile values (children of bank tiles) equals the sum of positive `merged_balances` values on that day (excluding `total`). `test_treemap_before_first_date_raises`. API: `balance-treemap` with `date=<mid-month>` is 200, `date=1900-01-31` is 422.
- [ ] **Step 2: Run, expect FAIL** (month-end values differ; `date` param unknown).
- [ ] **Step 3: Implement.** Drop the `resample("ME")`; `_investment_tiles` gets that day. Route param: `day: Optional[date] = Query(None, alias="date")`.
- [ ] **Step 4: Run, expect PASS.**
- [ ] **Step 5: Commit** `Treemap for any day`.

### Task 3: Entries with descriptions, amounts and trades

**Files:**
- Modify: `personal_finance/books/sheets.py` (`content_to_sheets`), `personal_finance/account_stats.py` (`recorded_entries`, `account_entries`)
- Test: `tests/test_account_detail.py`, `tests/test_books_api.py` (or the existing entries API test)

**Interfaces:**
- Produces: each account sheet from `content_to_sheets` gains `Description`, `Amount`, `Reference` (`external_id`), `Trade type`, `ISIN`, `Name`, `Shares`, `Price` (trade fields from `EntryRecord.trade`, None otherwise; for a trade row `Amount` is the trade amount). `account_entries` columns, in order: `date`/Date/date, `transaction_number`/Transaction/number, `description`/Description/text, `amount`/Amount/signed_money, `balance`/Balance/money, `change`/Change/signed_money, `reference`/Reference/text, `trade_type`/Type/text, `isin`/ISIN/text, `name`/Name/text, `shares`/Shares/number, `price`/Price/money. Columns whose values are all empty for the account are left out; `date`, `balance`, `change` always stay. Frames without these columns (tests building `AccountList` directly) behave as all empty.

- [ ] **Step 1: Tests.** Update `test_bank_account_entries_newest_first` (fixture without the new columns: still the four columns). New `test_entries_show_description_amount_reference` (build content with two entries having description/amount/external_id via the existing content fixtures, run `content_to_sheets` → `create_accounts` → `account_entries`; assert those three columns and values). Change the investment test: the demo broker account lists `trade_type`, `isin`, `name`, `shares`, `price`, and a non-trade row has them None.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.** `recorded_entries` keeps the optional columns that exist (`reindex` with the known list, so missing ones are NaN); `account_entries` drops all-empty optional columns.
- [ ] **Step 4: Run the whole Python suite, expect PASS** (the extra sheet columns must not disturb the pipeline).
- [ ] **Step 5: Commit** `Entries show descriptions, amounts and trades`.

### Task 4: Banks page; Balances grid on Accounts; Transactions removed

**Files:**
- Create: `web/src/app/pages/banks/banks.page.ts`; move `pages/overview/banks-card.*` and `bank-color.dialog.ts` to `pages/banks/` (`git mv`)
- Create: `web/src/app/pages/accounts/balances-grid.component.ts` (+ `.html`, `.scss`, `.spec.ts`) from `pages/transactions/*` (`git mv`), class `BalancesGridComponent`, selector `app-balances-grid`
- Delete: `web/src/app/pages/transactions/`
- Modify: `app.routes.ts`, `app.ts` (nav list and section list at line ~134), `app.routes.spec.ts`, `pages/overview/overview.page.*`, `pages/accounts/accounts.page.*`

**Interfaces:**
- Produces: route `banks` (title "Banks - Personal Finance", same resolvers/guards as `accounts`); `transactions` → `redirectTo: 'accounts'`. Nav order: Overview, Banks, Accounts, Investments.
- Grid: first column Date (pinned), then Total (colId `total`, header "Total", pinned left, value = sum of the row's selected account values with null as 0, money format), then accounts.

- [ ] **Step 1: Tests.** Move the transactions spec to `balances-grid.component.spec.ts` (same cases) and add `adds a Total column summing the selected accounts` (rows with one null cell → total ignores it). `app.routes.spec.ts`: `banks` loads `BanksPage`; `transactions` redirects to `accounts`. Overview spec: no `app-banks-card`. Banks page spec: renders `app-banks-card`.
- [ ] **Step 2: Run web tests, expect FAIL.**
- [ ] **Step 3: Implement.** Accounts page renders `<app-balances-grid />` in a card titled "Balances" at the bottom.
- [ ] **Step 4: Run web tests, expect PASS.**
- [ ] **Step 5: Commit** `Banks page; Balances grid on Accounts replaces Transactions`.

### Task 5: Overview Balances chart and treemap date; Accounts order and window

**Files:**
- Modify: `pages/overview/overview.page.{ts,html,scss,spec.ts}`, `pages/accounts/accounts.page.{ts,html,scss,spec.ts}`, `core` meta model if `months` becomes unused (keep the backend field)

**Interfaces:**
- Consumes: Task 1 `window`, Task 2 `date`, Task 3 columns (rendered by the existing `entryColumn`; `text` uses the default branch).
- Overview: `view = signal<'none'|'bank'|'account'>('none')`, `window = signal(7)`; chart title "Balances" + `(7-day average)` / `(daily)` / `by bank` / `by account`; request `charts/account-line {account:'total', window}` for none, `charts/balances-by-bank {view}` otherwise (`[rangeSlider]` and height 560 for those). Treemap: `day` signal (default `meta.date_max`), datepicker min/max `date_min`/`date_max`, request `{date: <yyyy-mm-dd>}`.
- Accounts: the by-bank chart and its select leave the page; heading "Accounts"; Entries card directly after the KPIs; detail toggle sends `window: 7` / `window: 1`.

- [ ] **Step 1: Tests.** Overview spec: default requests `charts/account-line?account=total&window=7`; choosing View Bank requests `charts/balances-by-bank?view=bank` and hides Window; choosing Window 30 requests `window=30`; a typed date `15/03/2025` requests `charts/balance-treemap?date=2025-03-15`. Accounts spec: no `balances-by-bank` request; heading "Accounts"; the entries card precedes the balance chart; the Daily toggle requests `window=1`.
- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run web tests, expect PASS.**
- [ ] **Step 5: Commit** `Overview Balances chart and treemap by day; Accounts reordered`.

### Task 6: Manage accounts width; docs

**Files:**
- Modify: `web/src/app/pages/manage-accounts/manage-accounts.page.scss` (remove `max-width: 960px` on `.accounts`), `CLAUDE.md`, `docs/specs/2026-10-11-angular-ui-design.md`

- [ ] **Step 1:** Remove the cap; check in the running app (build + `uv run personal-finance --no-browser`, demo Book) that the actions column is visible at 1280px without horizontal scrolling. No unit test (pure CSS).
- [ ] **Step 2:** Update CLAUDE.md (account-line `window`, treemap `date`, entries columns, Banks page, Balances on Accounts, no Transactions page, nav groups) and the UI spec.
- [ ] **Step 3:** Run both suites and `npm run build`, expect PASS.
- [ ] **Step 4: Commit** `Manage accounts full width; docs`.
