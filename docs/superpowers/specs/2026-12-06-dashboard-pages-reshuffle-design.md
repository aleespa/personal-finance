# Dashboard pages reshuffle (short design)

Approved 2026-12-06.

## Intent

Tidy the dashboard: the Overview shows the whole picture (one balances chart with a choice of
breakdown, a treemap for any day), banks get their own page, the Accounts page holds everything
per account (including the daily balances grid that was the Transactions page), and Manage
accounts stops hiding its actions behind a horizontal scroll.

## Approaches

- **Chosen: the frontend switches between existing endpoints.** The Overview's Balances chart
  calls `charts/account-line?account=total&window=N` for View "None" and
  `charts/balances-by-bank?view=bank|account` for the breakdowns. No new chart builder.
- Rejected: one new merged chart endpoint (duplicates the by-bank builder).
- Rejected: computing the total line client-side (breaks "the backend builds every figure").
- The user chose that the smoothing window applies to the total only (option B); the by-bank and
  by-account views stay month-end, as today.

## Design

### Overview
- KPIs, coverage line, treemap and monthly bars stay.
- Treemap: the Month dropdown becomes a datepicker (day-first adapter, `pfDateText`, limited to
  the version's date range). `charts/balance-treemap` uses that day's balances instead of snapping
  to the previous month-end (investment tiles at that day too).
- "Balances" chart replaces "Total balance (7-day average)": a **View** select (None / Bank /
  Account). None shows the total line with a **Window** select: Daily, 7-day (default), 30-day,
  90-day. Bank and Account show the month-end chart and hide the Window select.
- `charts/account-line` takes `window` (whole days >= 1, 1 = daily, default 7) instead of
  `smooth`. The Accounts detail toggle sends 7 / 1 and looks unchanged.
- The banks card leaves the Overview.

### Banks page (new)
- Route `banks`; holds today's banks card unchanged (colour editing included). Sidebar: Dashboard
  group, between Overview and Accounts.

### Accounts
- Order: **Accounts** table (renamed from "All accounts") → Account details (KPIs, **Entries**,
  balance chart, coverage, flows/activity) → **Balances**.
- Entries gain Description, Amount and Reference; Investment accounts also Type, ISIN, Name,
  Shares, Price. A column empty for the whole account is left out. Raw extra import columns are
  not shown.
- Balances is the former Transactions grid with its date range and account filters, plus a
  **Total** column first after Date: the sum of the selected accounts.

### Removed
- The Transactions page and route; `transactions` redirects to `accounts`.

### Manage accounts
- Drop the 960px width cap so the table uses the page width and the actions stay visible.

## Left to the builder
Tests, file layout, and updating CLAUDE.md and the UI spec to match.
