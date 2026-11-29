# Books: strict workbook layout (bank and investment accounts)

Date: 2026-11-29. Follows `2026-11-28-books-design.md` (Books), `2026-11-28-books-phase2-design.md`
(editing) and `2026-11-28-books-coverage-design.md` (coverage). Replaces the "Holdings sheet is
folded into accounts" part of "Create a Book" in the Books design.

## Why

Seeding a Book today guesses. Each row of the `Holdings` sheet is matched against entries of
any account (same ISIN, same day, same shares within a tolerance, shares read from whichever of
`shares` / `no_of_shares` / `quantity` / `units` is present). A match attaches the trade to that
entry. Rows with no match are moved to an account the seed invents: `<Account> - Stocks`, or
`Investments`. The user can't tell from the workbook what Book they'll get, and the code carries
the matching logic.

The user wants a strict input with a few rules that are easy to state, and no inference. Each
trade is written once, in the account it belongs to. The code should get **simpler**: this
change removes code, and anything that adds code has to be justified by a rule below.

## Goals

- Two account layouts, chosen by the account's `Type` in `Accounts`:
  - **Bank accounts:** the current sheet layout.
  - **Investment accounts:** one row per broker action, with the trade details in columns.
- A `Tickers` sheet replaces the `YF name` column.
- No `Holdings` sheet. Nothing is matched, moved or created that the workbook doesn't list.
- Every rule is checked when the Book is created. A broken rule is a 422 with the sheet and
  Excel rows, as today.
- `seed.py` and the parts of the pipeline that read workbooks get shorter.

## Non-goals

- Bank imports and recipes (Phase 4) and broker CSV recipes (Phase 5). They will produce rows in
  the same investment layout, but this design doesn't build them.
- Checking that `Balance` matches the running sum of amounts. Balances are taken as written.
- Currency conversion. Amounts and prices are GBP, as today.
- Migrating Books already in the database. The user's database is empty, and the user has
  converted their workbook to the new layout (`Balances 2026.10.09 (new layout).xlsx`).
- Editing an investment row's `Type` for non-trade rows in the entries editor (see "App
  changes").

## Anti-goals

- Any search for "the matching entry", any tolerance, any list of alternative column names.
- Accounts that appear in the Book but not in `Accounts`.
- A second place where a trade can be written.

## Approaches considered

1. **Strict per-type layouts with a Tickers sheet (chosen).** Trades live only in investment
   account sheets, in fixed columns. This makes the most rules checkable and removes the most
   code. Its cost is that the user's workbook has to be converted once; that has been done.
2. **Keep `Holdings`, but require an `Account` column naming an existing account.** This keeps
   one sheet for all trades. But every trade then lives in two places for a broker that also has
   cash rows (the Holdings row and the cash row), so the seed would still pair them, which is the
   inference we are removing.
3. **Keep the broker's export columns (`Action`, `No. of shares`, `Total`) as the investment
   layout.** There would be no conversion for Trading212-style exports. But it ties the format
   to one broker's column names and actions, and hand-kept accounts would have to imitate a
   broker export. Recipes (Phase 5) are the right place to map a broker's columns.

The user chose approach 1.

## The workbook

### `Accounts`

This sheet is unchanged: `Account id, Bank, Type, Currency, Covered from, Covered to`, plus
optional `Account number`, `Status`, `Closed date`. `Type` is one of `Current`, `Savings`,
`Credit Card`, `Loan`, `Investment`.

- **Bank accounts** are every type except `Investment`.
- **Investment accounts** are type `Investment`.

All existing Accounts rules stay: unique ids, coverage required with from ≤ to, closed date not
after `Covered to`, and every entry inside the coverage.

### Bank account sheet

This layout is unchanged. The sheet is named after the account id, with columns:

| Column | Rule |
|---|---|
| `Date` | required, day-first |
| `Balance` | required number |
| `Transaction number` | optional number |
| any other column | kept on the entry as extra data, as today (`description`, `amount`, `money_in`/`money_out`, `reference`/`id` keep their current meaning) |

### Investment account sheet

The sheet is named after the account id. There is one row per action, with these columns, all
required to exist as columns:

| Column | Rule |
|---|---|
| `Date` | required, day-first |
| `Transaction number` | optional number (orders rows within a day, as in bank sheets) |
| `Type` | required, one of `Buy`, `Sell`, `Deposit`, `Withdrawal`, `Dividend`, `Interest`, `Fee` |
| `ISIN` | required on `Buy`/`Sell` rows; optional elsewhere |
| `Name` | required on `Buy`/`Sell` rows; optional elsewhere |
| `Shares` | required on `Buy`/`Sell` rows, > 0; ignored elsewhere |
| `Price` | required on `Buy`/`Sell` rows, ≥ 0, GBP per share; ignored elsewhere |
| `Amount` | required, ≥ 0, GBP: the cash moved, always positive (the `Type` gives the direction) |
| `Balance` | required number: the account's cash after the row (0 for an account that only records trades) |
| any other column | kept on the entry as extra data |

Rules:

- **Only `Buy` and `Sell` rows are trades.**
  - Trade details: ISIN (trimmed, upper case), name, type, shares (stored negative for `Sell`,
    as `TradeDetails` does today), price and amount.
  - Price is the cost-basis price that the holdings maths uses. For a broker export, Price is
    Amount ÷ Shares.
- **Other rows are plain cash entries.** If `ISIN` or `Name` is filled on a `Dividend` row, it is
  kept as extra data and has no other effect.
- **The entry's amount comes from `Type`.** It is positive for `Deposit`, `Sell`, `Dividend` and
  `Interest`, and negative for `Withdrawal`, `Buy` and `Fee`. That is the only sign rule.
- **The entry's description is the `Name`** when present, else the `Type`.
- **`Type` stays on the entry** as extra data, under `type`, so a later export or editor can
  show it.

### `Tickers`

This sheet is required when any investment row is a `Buy` or `Sell`, and optional otherwise.

| Column | Rule |
|---|---|
| `ISIN` | required, unique |
| `YF name` | optional: the Yahoo Finance ticker. Blank means there is no Yahoo ticker, so prices fall back to EODHD and then cost, as today |

Every ISIN on a `Buy`/`Sell` row must be listed. ISINs listed but never traded are allowed and
kept.

### Rejected outright

- **A `Holdings` sheet:**
  > The 'Holdings' sheet is no longer read. Put each trade in its investment account's sheet
  > (Type Buy or Sell) and list its ISIN in a 'Tickers' sheet.
- **An investment account sheet that lacks a column of its layout,** for example a broker sheet
  left with its export columns: the usual missing-columns message, naming the sheet.
- **A workbook without an `Accounts` sheet.** There is no longer a "Holdings only" workbook.

## Seeding, after this change

`content_from_workbook`:

1. Read and validate `Accounts`, as today, coverage included.
2. For each account, read its sheet with the layout for its type. Bank sheets take the existing
   path. Investment sheets are validated by a new `INVESTMENT_SCHEMA`; the row-dependent
   `Buy`/`Sell` checks give messages with Excel rows. Then build entries as described above.
3. Read `Tickers`, and check that every traded ISIN is listed.
4. Make one block per account from `Covered from`/`Covered to`, as today. Investment accounts
   are no exception.
5. Summary: `Created from N accounts and M entries` (and `, K trades` when there are trades).

Removed code:

- `_fold_holdings`
- `_find_entry`
- `_SHARE_COLUMNS`
- `_SHARES_TOLERANCE`
- `_trade_blocks`
- the Holdings-derived `_tickers`
- the `has_holdings` branches
- the "would create account" error
- the attached/moved summary

`read_holdings` and `HOLDINGS_SCHEMA` leave the workbook path.

## The pipeline (versions)

A version is still built from Book content. The `Holdings` frame that `content_to_sheets` builds
from trade entries plus tickers is now internal only: it is no longer a workbook format.

- **Builder's call:** whether to keep `content_to_sheets` emitting that frame, or have
  `version.py` build the holdings frame directly and pass it in. Either is fine, provided that:
  - the dashboard output doesn't change for the same trades;
  - the synthetic `Holdings` account and the Investments tab behave exactly as today.
- **Scripts and tests** that read a workbook straight into the pipeline (`debug.py`, `main.py`,
  `create_accounts(path)` in tests) go through `content_from_workbook` → `build_version` (or
  `content_to_sheets`) instead of reading a `Holdings` sheet. There must be one reader of the
  workbook format: the seed.

## App changes

- **Trades are allowed only on `Investment` accounts, with no exceptions.**
  - `edit_entries` drops the "stored trade resent passes whatever the account type" exception:
    seeding can no longer put trades on other accounts.
  - `edit_account` rejects changing the type of an account that has trades away from
    `Investment` (422 on `account.type`: "This account has trades; it must stay an Investment
    account.").
- **The entries editor is unchanged.** It still adds trade details to entries of investment
  accounts. An entry added there without trade details is a cash entry with no `type` extra
  data. Showing or editing `Type` for cash rows is out of scope.
- **Help text** on the new-book page, if it describes the format, is updated to the two layouts
  and `Tickers`.

## Demo data, tests, docs

- **`data/demo_data.xlsx`:**
  - remove `Holdings`;
  - add one fictional investment account (for example `Example Broker ISA`, bank
    `Example Broker`) with Deposit, Buy, Sell, Dividend, Interest and Withdrawal rows and a cash
    `Balance`;
  - add one fictional trade-only investment account with Balance 0;
  - add a `Tickers` sheet.

  The fictional ISINs and tickers must still work with `tests/offline_prices.py`. No real banks,
  accounts or holdings anywhere.
- **Tests:** seed tests for every rule above (each rejection with its sheet and rows; sign rule;
  sells stored negative; ticker coverage; Holdings rejected; Accounts-less workbook rejected).
  Fixtures that build a Holdings sheet move to investment sheets. Existing dashboard and holdings
  tests keep their expected numbers where the trades are the same.
- **Docs:** `CLAUDE.md` "Workbook format" and "Data flow", and the Books design: decision 7 and
  the "Holdings" row (unchanged in meaning), "Create a Book" (fold → strict layouts, pointing
  here), and the Phase 5 broker recipe row (target layout is the investment layout).
- **The user's converted workbook** (`Balances 2026.10.09 (new layout).xlsx`) must create a Book
  with no errors once this lands. This is checked by the controller on the user's machine, and
  only counts are reported.

## Left to the builder

- **Where the investment sheet reader lives:** in `data.py` next to `read_historical_data`, or in
  `seed.py`.
- **How the row-dependent checks are expressed:** Pandera wide checks or plain pandas masks.
  Messages must use the human header and Excel rows like the rest.
- **The internal holdings frame** (see "The pipeline").
- **Wording** of messages not quoted above.
