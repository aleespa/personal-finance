# Improvements backlog

Follow-ups after the Angular migration ([spec](specs/2026-10-11-angular-ui-design.md)).
Assess them one at a time: tick the box when done, or strike it through with a note
if it's rejected.

Effort: **S** = under an hour or so, **M** = a few hours, **L** = a day or more.

## Charts and numbers

- [x] **1. Consistent, distinguishable bank colours** (S)
  - *Why:* the treemap and the by-bank chart coloured banks differently, and
    the colours could change between months and server restarts.
  - *First attempt (rejected):* one palette from the brand colours in
    `bank_colors.json`, with dark-mode contrast lifting. With 19 accounts it
    failed: a black brand made three accounts the same grey (also matching
    Holdings and another dark brand), two banks of the same group shared a red,
    and several blues were indistinguishable.
  - *Second attempt (revised):* bank groups coloured with the validated palette
    only. The grouping was right, but you wanted the bank colours back.
  - *Decision / notes:* Done. The by-bank view stacks bank groups (top seven by
    peak month-end size, the rest folded into a grey "Other banks") in their
    **brand colours**; hovering a segment lists its accounts. A **View**
    dropdown switches to **by account**, where each account takes its bank
    group's **palette colour** and the legend is grouped by bank. The treemap
    uses the brand colours, with Holdings in dark yellow (`#b8860b`, set in
    `HOLDINGS_BRAND`; passes 3:1 on both themes, so it isn't adjusted). Brand fallbacks: banks without one use their palette
    colour, and so does a bank whose brand duplicates a larger
    bank's (two banks of the same group). In the browser, brand colours
    below 3:1 contrast are lifted (black and near-black brands in dark mode); palette
    colours are never altered. Positive and negative balances are split per
    account, so a card doesn't cancel out its bank's current account.

- [x] **2. Holdings P&L chart doesn't stack gains with losses** (S)
  - *Why:* gains and losses stacked in one pile make the stacked top meaningless.
  - *Proposal:* one line per holding plus a bold total line, or diverging stacks
    (gains up, losses down) like the balances chart.
  - *Decision / notes:* Superseded: the Investments revamp replaced this chart with
    portfolio value vs cost and a per-holding price chart. Was: done, lines + total. `figures/holdings_pnl.py` (was
    `holdings_stacked.py`) draws one line per holding and a bold total in the
    text colour, with a zero baseline and one hover listing every line per
    date. A line is blank while the holding isn't held. Holdings take palette
    colours by largest absolute gain/loss; beyond eight, the top seven keep
    a colour and the rest sum into a grey "Other holdings".

- [ ] **3. Net worth at market value** (S–M)
  - *Why:* the Holdings account's `balance` is the invested cost basis, so "Total
    balance" and the treemap ignore unrealized gains (£755 in the demo).
  - *Proposal:* value holdings at market in balances and the summary, or add a
    cost/market toggle.
  - *Decision / notes:*

- [x] **4. Convert MXN balances to GBP** (M)
  - *Why:* MXN accounts are summed as pounds. `holdings.py` already fetches
    `<CCY>GBP=X` rates.
  - *Proposal:* convert non-GBP account balances with daily FX rates before
    merging.
  - *Decision / notes:* Done ([design](superpowers/specs/2026-12-27-currencies-design.md)): each day's
    balances are converted at that day's Yahoo rate, and USD and EUR were added. Still open: investment
    accounts in another currency that hold trades.

- [x] **5. Split the volatility/correlation heatmap** (S)
  - *Why:* annualized volatility (diagonal) and correlation (off-diagonal) share
    one colour scale but are different units.
  - *Proposal:* correlation-only heatmap plus a small volatility bar chart.
  - *Decision / notes:* Done with the Investments revamp: the heatmap shows
    correlation only, by holding name, ordered so similar holdings sit together;
    volatility is a column of the holdings table.

- [ ] **6. Show debts in the balance breakdown** (S)
  - *Why:* the treemap only shows positive balances, so credit cards and loans
    are invisible.
  - *Proposal:* a "Liabilities" group, or a separate debts bar next to it.
  - *Decision / notes:*

- [x] **7. Raw vs 7-day average account line** (S)
  - *Why:* the account line is always smoothed, which hides exact balances.
  - *Proposal:* a toggle on the chart card.
  - *Decision / notes:* Done as B6: the account balance line has a 7-day average / Daily toggle.

## Investments

- [ ] **8. Realized gains and returns** (M–L)
  - *Why:* the average-cost logic drops gains on sells; only unrealized P&L is
    visible.
  - *Proposal:* track realized P&L per sale and a money-weighted or time-weighted
    return.
  - *Decision / notes:* Realized gains are done (`positions.py`: per sale, at the
    account's average cost; shown per holding and for the year). Still open: a
    money- or time-weighted return for the portfolio.

- [ ] **9. Retry prices that failed before** (S)
  - *Why:* `price_cache.csv` keeps NaN markers for dates that couldn't be fetched
    and never retries them.
  - *Proposal:* retry markers older than a few days, or a "Refresh prices" button.
  - *Decision / notes:* A download that returns nothing no longer leaves markers, so it
    is tried again. Still open: markers written before that, and a day whose price
    wasn't published yet when the rest of its range was fetched.

## UX

- [x] **10. Survive a browser refresh** (S)
  - *Why:* the server still holds the workbook, but the UI forgets its id and
    sends you back to upload.
  - *Proposal:* keep the workbook id in `sessionStorage` (no data stored on disk).
  - *Decision / notes:* Done differently: Books live in Postgres and the URL names the Book and version, so a refresh reloads the same page.

- [ ] **11. One date-range filter for all charts** (M)
  - *Why:* each chart has its own range slider.
  - *Proposal:* a single date-range row above the charts it scopes.
  - *Decision / notes:*

- [ ] **12. Real transactions in the Transactions tab** (S–M)
  - *Why:* the tab shows daily balances, not transactions.
  - *Proposal:* list the entries from each account sheet with their change, or
    rename the tab "Daily balances".
  - *Decision / notes:*

- [ ] **13. CSV export and table views** (S)
  - *Why:* no way to get data out, and charts have no table equivalent.
  - *Proposal:* export from the grid; "view as table" on chart cards.
  - *Decision / notes:*

## Engineering

- [x] **14. Tests without network** (S)
  - *Why:* tests that build the Holdings account fetch prices missing from
    `price_cache.csv`, so they depend on the network and today's date.
  - *Proposal:* a fixture price cache or a mocked yfinance for tests.
  - *Decision / notes:* Done: `tests/offline_prices.py` stubs price fetching, so the tests run offline.

- [ ] **15. CI on GitHub Actions** (S)
  - *Why:* nothing runs the tests automatically.
  - *Proposal:* run both test suites and the Angular build on every push.
  - *Decision / notes:*

- [ ] **16. Generate TypeScript types from the API** (S)
  - *Why:* `web/src/app/core/models.ts` hand-copies the Pydantic models.
  - *Proposal:* generate them from `/openapi.json` with `openapi-typescript`.
  - *Decision / notes:*

- [ ] **17. Python linting** (S)
  - *Why:* no linter or formatter is configured.
  - *Proposal:* add `ruff`.
  - *Decision / notes:*

- [ ] **18. Upgrade system Node to 24** (trivial, manual)
  - *Why:* every frontend command currently needs `fnm exec --using=24 -- npm.cmd`.
  - *Proposal:* install Node 24 system-wide, or enable fnm's shell integration.
  - *Decision / notes:*

- [x] **19. Smaller Transactions chunk** (S)
  - *Why:* registering all AG Grid community modules makes the chunk 1.3 MB.
  - *Proposal:* register only the modules the grid uses.
  - *Decision / notes:* Done in `shared/grid-theme.ts`: 1.18 MB to 0.87 MB.

- [x] **20. Clean-ups** (S)
  - *Why:* `holdings.py` creates an unused `Date` column (`table.assign(Date=...)`);
    `main.py` is a scratch script; pandera emits a `FutureWarning` in the tests.
  - *Proposal:* remove or fix each.
  - *Decision / notes:* Done: the column and `main.py` are gone, and so are the warnings, except pandas' about a date column with mixed time zones, which an importer test makes on purpose.

## Accounts tab

Proposed to make the tab stand on its own. Balances in the account sheets are
snapshots, so "inflows"/"outflows" mean balance changes between entries.

### A. Accounts table

- [x] **A1. One row per account with its facts** (M)
  - *Decision / notes:* Done. `personal_finance/account_stats.py`, served at
    `GET /api/workbooks/{id}/accounts`. Columns grouped as Details (bank,
    type, last 4 digits, currency, status), Balance (current, share of
    positive balances, 12-month sparkline, 12-month average), Change (1 month,
    12 months, year to date), Range (lowest, highest, largest increase and
    decrease, each with its date) and Activity (first and last entry, last
    updated, entries, entries per month, age, closed date). Sorted by balance.
- [x] **A2. Staleness flag** (S)
  - *Decision / notes:* Done. An active account with no entry for over 60 days
    (`STALE_AFTER_DAYS`) shows "Stale · N days ago" with a warning icon, and
    the card header lists them. Closed accounts and Holdings are never stale.
- [x] **A3. 12-month sparkline per row** (S–M)
  - *Decision / notes:* Done, as a small inline-SVG cell (AG Grid's own
    sparklines need the Enterprise edition): weekly balances, a zero line
    when the balance crosses zero, and a dot on the latest value.
- [x] **A4. Click a row to select the account** (S)
  - *Decision / notes:* Done. Clicking a row shows that account in the
    balance chart below; picking an account in the chart's dropdown
    highlights its row.

### B. Account detail

The Accounts tab now shows one account at a time below the table: it opens on
the largest balance, and clicking a row or using the "Account details" picker
switches every panel. The "All accounts (total)" option moved out (the
Overview tab has the total line).

- [x] **B5. Summary cards for the selected account** (S)
  - *Decision / notes:* Done: balance with 12-month change, last updated
    (with the stale warning), entries and entries per month. The "in/out over
    the last 12 months" cards were tried and removed.
- [x] **B6. Balance line with raw/7-day toggle and min/max markers** (S)
  - *Decision / notes:* Done: a "7-day average | Daily" toggle (`smooth`
    parameter) and labelled markers on the highest and lowest points in view.
    The dashed zero line and the "Positive/Negative" legend are gone. Covers
    #7 for this chart.
- [x] **B7. Monthly net flow bars** (S–M)
  - *Decision / notes:* Done (`figures/account_detail.py`): inflows as green
    bars up, outflows as red bars down and a diamond for the net, per month.
    A net-only view with a toggle was tried and removed. Opens on the last two
    years with a range slider; drag it or double-click the chart for more.
- [x] **B8. Entries table for the account** (S)
  - *Decision / notes:* Done (`GET /entries?account=`): date, transaction
    number, balance and change, newest first; for Holdings, the trades.
    Covers #12 per account.
- [x] **B9. Activity calendar** (M)
  - *Decision / notes:* Done as a years x months grid of entries per month
    instead of a week x weekday calendar (which would be 300+ columns for six
    years). Months in the account's life with no entries show 0, so gaps
    stand out; months outside it are blank. One-hue blue scale, themed for
    dark mode.

### C. Across accounts

- [ ] **C10. Account timeline** (M): opened to closed/last entry per account,
  in bank colours, with gaps marked.
- [ ] **C11. Balance by account type over time** (S): Current / Savings /
  Credit card / Loan / Investment.
- [ ] **C12. Monthly change heat-table** (M): accounts by months.
- [ ] **C13. Concentration per bank** (S–M), with an optional threshold line
  such as the deposit-protection limit.
- [ ] **C14. Top movers** (S): largest growth and decline over 1 or 12 months.

### D. Needs new workbook columns

- [ ] **D15. `Credit limit`** (S): credit utilisation over time.
- [ ] **D16. `Interest rate`** (S–M): compare savings rates, estimate interest.
- [ ] **D17. `Opened date`** (S): correct account age.
