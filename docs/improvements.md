# Improvements backlog

Follow-ups after the Angular migration ([spec](specs/2026-10-11-angular-ui-design.md)).
Assess them one at a time: tick the box when done, or strike it through with a note
if it's rejected.

Effort: **S** = under an hour or so, **M** = a few hours, **L** = a day or more.

## Charts and numbers

- [x] **1. Bank colours everywhere** (S)
  - *Why:* the treemap uses brand colours from `bank_colors.json`, the stacked
    by-bank chart uses Plotly's default palette, so a bank changes colour between
    charts. Near-black brands (Revolut, Trading212) disappear on the dark theme.
  - *Proposal:* one shared bank palette for both charts; the frontend lightens
    explicit colours that fall below 3:1 contrast on the dark surface.
  - *Decision / notes:* Done. `personal_finance/figures/bank_colors.py` builds one
    palette from all accounts; the treemap and the by-bank chart both use it, so
    an account has the same colour everywhere and colours no longer change with
    the month or between server restarts. A bank with a single account now gets
    its exact brand colour (it used to be 15% darker). In the browser,
    `themedData()` nudges any explicit colour below 3:1 contrast towards the
    surface's opposite: lighter in dark mode (Revolut, Trading212, Starling),
    darker in light mode (pale brands such as Moneybox). Brand colours that
    share a hue (e.g. Santander and HSBC reds) are still told apart by the
    legend and hover labels.

- [ ] **2. Holdings P&L chart doesn't stack gains with losses** (S)
  - *Why:* gains and losses stacked in one pile make the stacked top meaningless.
  - *Proposal:* one line per holding plus a bold total line, or diverging stacks
    (gains up, losses down) like the balances chart.
  - *Decision / notes:*

- [ ] **3. Net worth at market value** (S–M)
  - *Why:* the Holdings account's `balance` is the invested cost basis, so "Total
    balance" and the treemap ignore unrealized gains (£755 in the demo).
  - *Proposal:* value holdings at market in balances and the summary, or add a
    cost/market toggle.
  - *Decision / notes:*

- [ ] **4. Convert MXN balances to GBP** (M)
  - *Why:* MXN accounts are summed as pounds. `holdings.py` already fetches
    `<CCY>GBP=X` rates.
  - *Proposal:* convert non-GBP account balances with daily FX rates before
    merging.
  - *Decision / notes:*

- [ ] **5. Split the volatility/correlation heatmap** (S)
  - *Why:* annualized volatility (diagonal) and correlation (off-diagonal) share
    one colour scale but are different units.
  - *Proposal:* correlation-only heatmap plus a small volatility bar chart.
  - *Decision / notes:*

- [ ] **6. Show debts in the balance breakdown** (S)
  - *Why:* the treemap only shows positive balances, so credit cards and loans
    are invisible.
  - *Proposal:* a "Liabilities" group, or a separate debts bar next to it.
  - *Decision / notes:*

- [ ] **7. Raw vs 7-day average account line** (S)
  - *Why:* the account line is always smoothed, which hides exact balances.
  - *Proposal:* a toggle on the chart card.
  - *Decision / notes:*

## Investments

- [ ] **8. Realized gains and returns** (M–L)
  - *Why:* the average-cost logic drops gains on sells; only unrealized P&L is
    visible.
  - *Proposal:* track realized P&L per sale and a money-weighted or time-weighted
    return.
  - *Decision / notes:*

- [ ] **9. Retry prices that failed before** (S)
  - *Why:* `price_cache.csv` keeps NaN markers for dates that couldn't be fetched
    and never retries them.
  - *Proposal:* retry markers older than a few days, or a "Refresh prices" button.
  - *Decision / notes:*

## UX

- [ ] **10. Survive a browser refresh** (S)
  - *Why:* the server still holds the workbook, but the UI forgets its id and
    sends you back to upload.
  - *Proposal:* keep the workbook id in `sessionStorage` (no data stored on disk).
  - *Decision / notes:*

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

- [ ] **14. Tests without network** (S)
  - *Why:* tests that build the Holdings account fetch prices missing from
    `price_cache.csv`, so they depend on the network and today's date.
  - *Proposal:* a fixture price cache or a mocked yfinance for tests.
  - *Decision / notes:*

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

- [ ] **19. Smaller Transactions chunk** (S)
  - *Why:* registering all AG Grid community modules makes the chunk 1.3 MB.
  - *Proposal:* register only the modules the grid uses.
  - *Decision / notes:*

- [ ] **20. Clean-ups** (S)
  - *Why:* `holdings.py` creates an unused `Date` column (`table.assign(Date=...)`);
    `main.py` is a scratch script; pandera emits a `FutureWarning` in the tests.
  - *Proposal:* remove or fix each.
  - *Decision / notes:*
