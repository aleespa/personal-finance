# Accounts in different currencies

**Why.** An account's currency was only a label: 10,000 pesos counted as £10,000 in every total.

**Goal.** Each account keeps its own currency; anything that adds accounts together is in pounds,
converted with Yahoo Finance's daily exchange rates.

## Decisions

- **Each day's own rate** (Alejandro, 27 Dec 2026). A past total is what the accounts were worth in
  pounds that day, so totals move with the exchange rate even without entries.
- **Entries aren't touched.** They are stored in the account's currency; conversion happens when a
  version is built. No schema change, so backups are unaffected.
- **Own currency:** the account's facts, entries, balance line, monthly flows and entries editor, with the
  balance's value in pounds beside it. **Pounds:** Overview, Banks, treemap, stacked balances, the
  Balances grid and shares of assets.
- **Currencies:** GBP, MXN, USD, EUR. Pounds stay the only currency totals can be shown in.
- **A missing rate is never 1.** Days without a rate (weekends, a failed download) use the last known
  one, shown with its date. An account whose currency has no rate at all is left out of the totals, and the
  dashboard says so. Days before Yahoo's history use its first rate, also said.
- **Demo data** has a peso account.

## Approaches considered

1. *Convert while building the version, from a rate cache on disk* (picked). It works like share
   prices, and corrected rates apply to old versions too.
2. *Store rates in Postgres with the Book.* Reproducible forever, but needs a migration, backup support
   and a refresh rule, for data that can be downloaded again.
3. *Store the pound value on each entry.* Balances change value between entries, so it can't give a
   daily total.

## Parts

- `personal_finance/fx.py`: `daily_rates(currencies, start, end) -> FxRates` (pounds per unit, one column per
  currency; `through`, `since`, `failed`). It downloads `GBP<CCY>=X` and inverts it, which keeps more
  digits than `<CCY>GBP=X` for currencies worth a few pence. Cached in `fx_rates.csv` in the data
  directory. A failed download isn't remembered, and `VersionCache` rebuilds such a version after a while.
- `AccountList`: `native_balances` (each account's currency) beside `merged_balances` (pounds, with `total`).
- Share prices use the same rates. If there is no rate, the price counts as not fetched; before, the
  unconverted price was saved as pounds.

## Not in this step

Investment accounts in another currency that hold trades. Each purchase needs the rate of its own date.
Until then such an account's amounts count as pounds, as before, and the dashboard says so.
