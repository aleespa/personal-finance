# Investments belong to their accounts (no Holdings pseudo-account)

## Why

The user wants to see where each investment is held: which Investment account
bought which shares, and how big each broker really is. Today every trade, from
every Investment account, is pooled into a made-up "Holdings" account with its
own bank group and colour, while the real Investment accounts show only their
uninvested cash. A Book can have several Investment accounts holding different
stocks; each should carry its own investments.

## Goals

- An Investment account's daily balance is its cash plus the cost basis of the
  shares bought in it (same valuation rule as Holdings today: average cost;
  `balance` = invested cost basis).
- The Holdings pseudo-account disappears everywhere: accounts lists and tables,
  balance charts, the Banks table, bank groups and colours, coverage.
- Totals do not change: the same cash and the same cost basis, attributed to
  the account that holds them.
- The Investments page keeps working on all trades combined until it is
  reworked.

## Non-goals

- Reworking the Investments page (per-account filters, per-broker analysis):
  later.
- Switching balances from cost basis to market value: later, with the
  Investments rework. Unrealized gains stay a separate KPI.
- Moving shares between accounts (in-specie transfers).

## Approaches

- **A (chosen): cash entries plus a per-account investment series.** Each
  Investment account keeps its real entries (deposits, trades, dividends;
  balance = cash). The pipeline values the account's own trades with
  `get_historical_holdings` and adds the invested cost basis to the account's
  daily cash balance. Editors, imports and coverage are untouched.
- **B: an Investment account's history becomes its daily valuation frame**, as
  Holdings works today. Reuses the Holdings code paths, but the account's real
  entries vanish from its lists and figures, which defeats seeing which account
  did what. Rejected.

## Design

**Pipeline.** `content_to_sheets` tags each trade in the internal trades frame
with its account. `create_accounts` no longer builds a "Holdings" account; it
values each Investment account's trades (`get_historical_holdings`, ending on
the version's `as_of`) and gives the `Account` that frame (`investments`).
`Account.calculate_balance` adds the frame's `balance` (invested cost basis) to
the forward-filled cash; after a `closed_date` the whole balance is 0, as now.
Prices are fetched per ISIN and cached as today; the same ISIN in two accounts
is valued for each from its own trades.

**Combined frame.** The version keeps one combined investment frame, the
per-account frames summed column by column on a shared daily index (same
column names: per-asset P&L, `<name>_valuation`, `<name>_invested`, `balance`,
`valuation`). The holdings P&L chart, the unrealized-gains KPI and the
holdings analysis charts read it instead of `accounts["Holdings"]`;
`has_holdings` becomes "the version has trades".

**Account facts.** For an Investment account, the recorded-entry facts (lowest,
highest, largest increase/decrease) add the invested cost basis on each entry's
date to its cash balance, so a buy is a change of 0, not a fall. The entries
list and the account activity chart show the account's own entries (its cash
balance column), as for any account.

**Treemap.** An Investment account's tile is subdivided into one tile per
asset it holds (at cost, coloured gain/loss as the Holdings tiles are today)
plus a "Cash" tile when its cash is positive.

**Banks.** The Holdings bank row goes: migration `0002` drops `banks.holdings`
and deletes the Holdings rows; `BankRecord.holdings`, `HOLDINGS_NAME`,
`HOLDINGS_COLOR`, `HOLDINGS_BRAND` and every Holdings special case
(`bank_colors`, `bank_stats`, `finalize_banks`, `edit_banks`, seeding) are
removed. "Holdings" stops being a reserved bank name; it stays a reserved account id, since the pipeline's internal trades sheet is called "Holdings". Backups
gain `UPGRADES["0001"]` (drop the Holdings bank rows and the `holdings`
field), and the pin test moves to `0002`.

**Frontend.** Remove the Holdings special cases: the Accounts tab's
`hasCoverage`, the Banks card's Holdings row, the account form's bank list
filter, `BankOut.holdings`, and the "Null for Holdings" comments. An
Investment account now has a uid, coverage and an "Edit entries" link like any
other.

## Left to the builder

- How the combined frame aligns accounts that start on different days
  (reindex to the union of dates, fill invested and shares with 0).
- Test fixtures: one Book with two Investment accounts holding different
  ISINs, and one with the same ISIN in both.

## Calls made without asking

- Cost basis, not market value, for balances (as today).
- "Cash" as the treemap's tile for an investment account's uninvested money.
- A schema migration rather than leaving `banks.holdings` unused, since the
  user's Book now holds real data.
