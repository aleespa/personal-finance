# User guide

How to use the app once it's installed. To install it on your computer, see the [README](../README.md#installation); for a private server, see [docs/server.md](server.md).

The pictures show the demo workbook, `data/demo_data.xlsx`, with made-up banks and simulated fund prices. To make plain that the figures are illustrative too, each account's latest balance is the first digits of a mathematical constant: π (£31,415.92), e (£2,718.28), √2 (-£141.42), √3 (£1,732.05), √5 (£2,236.06), the golden ratio (£161.80), ln 2 (£693.14) and 2π (62,831.85 pesos). Harbor Saver, now empty, peaked at √6 (£2,449.48).

* [The basics](#the-basics)
* [Signing in and users](#signing-in-and-users)
* [Books](#books)
* [Accounts](#accounts)
* [Entries and trades](#entries-and-trades)
* [Coverage](#coverage)
* [Importing bank files](#importing-bank-files)
* [Importers](#importers)
* [Tickers and prices](#tickers-and-prices)
* [Currencies](#currencies)
* [The dashboard](#the-dashboard)
* [History, undo and past versions](#history-undo-and-past-versions)
* [Backups](#backups)
* [Workbook format](#workbook-format)
* [Troubleshooting](#troubleshooting)

## The basics

* A **Book** holds your accounts, their history and your investments. You can have several.
* An **entry** is one line of an account: a date, an amount and the balance after it.
* **Coverage** is the period for which an account's data is complete. It lets the app show missing stretches instead of assuming nothing happened.
* An **update** is one saved change. Each update makes a new **version** of the Book, and you can look at any past version.

The usual routine:

1. Create a Book, from an Excel workbook or empty.
2. Bring in new data now and then, by importing bank files or typing entries.
3. Look at the dashboard.

`Dashboard` and `Manage` are in the side menu (a drawer on narrow screens). `Coverage`, `History` and the version picker are in the toolbar at the top, with the light/dark switch and your account menu.

## Signing in and users

The app always asks you to sign in, and keeps you signed in until you've been away for 30 days. Use the account menu in the toolbar to change your password or sign out, here or on every device. If your session ends while you're editing, you can sign in again without losing your changes.

Each Book belongs to the user who created it, and nobody else can open it.

Users are managed from the command line, in the project folder:

| Command | What it does |
| ------- | ------------ |
| `uv run personal-finance users add <name>` | Adds a user and asks for a password (at least 12 characters) |
| `uv run personal-finance users set-password <name>` | Sets a new password, also for a forgotten one, and signs that user out |
| `uv run personal-finance users disable <name>` | Stops a user from signing in |
| `uv run personal-finance users enable <name>` | Lets them in again |
| `uv run personal-finance users list` | Lists the users |
| `uv run personal-finance users importers <name> on` | Lets a user run importers (`off` to stop it) |

Importer scripts run with the app's own access to the computer, so only allow people you'd trust with everyone's data. The first user is allowed; others aren't until you say so.

## Books

On the Books page:

* **New Book from workbook** creates a Book from an `.xlsx` file in the [workbook format](#workbook-format). If the file has problems, they're all listed with the sheet, column and Excel row, and no Book is created. The first time can be slow if there are investments, because prices are downloaded.
* **New empty Book** starts with nothing. The Book opens on History; press `Add your first account`, then add entries. The dashboard appears once an account has its first entry.
* **Restore from backup** creates a Book from a [backup](#backups).

Each Book in the list can be renamed, backed up or deleted. Deleting removes the Book, its history and its stored files for good, so you have to type its name to confirm.

A workbook can only start a Book. Uploading a newer one into an existing Book isn't available; use imports or edit entries instead.

## Accounts

Open `Manage` > `Accounts`.

![The list of accounts with their bank, type, entries and coverage](images/manage-accounts.png)

* **Add account:** give it an id (the name shown everywhere), a bank, a type, a currency and, if you like, an account number. Types are Current, Savings, Credit Card, Loan and Investment. Choose `New bank…` to create a bank with its colour.
* **Edit account** changes those details. An account that has trades must stay an Investment account.
* **Reorder:** drag an account, or use `Move up` and `Move down` in its menu.
* **Close account** sets a closed date. From the next day its balance counts as zero, and no entries may come after that date. `Reopen account` removes the date.
* **Delete account** removes it from the latest version. If it has entries, you're asked to confirm deleting them too. An account that an importer writes to can't be deleted until you delete the importer or change its target.

An account without entries stays in this list but doesn't appear on the dashboard.

To rename a bank or change its colour, use the menu on its card on the [Banks](#banks) page.

## Entries and trades

Open an account's entries with `Edit entries`, in `Manage` > `Accounts` or in the account's details on the Accounts page.

* `Add entry` adds a row. Double-click a cell to change it. Entries are listed newest first.
* Select a row to delete it or move it within its day. When a day has several entries, the last one sets that day's closing balance.
* The balance is yours to enter. `Balance from amount` works it out from the previous balance and the amount. Changing one entry never changes the balances of the others.
* Nothing is saved until you press `Save`, and you're asked before leaving with unsaved changes.

**Signs.** Money in is positive and money out is negative. Money you owe, on a credit card or a loan, is a negative balance.

**Trades.** In an Investment account an entry can be a Buy or a Sell, with its ISIN, name, shares, price and amount. If an ISIN is new, you can enter its Yahoo Finance ticker in the same place.

**Coverage.** Entries must fall inside the account's coverage. Entries after its `Covered to` date extend it, up to the latest entry or the date you set. For an account with no coverage yet, set `Covered from` too.

## Coverage

Coverage answers "do I have everything for this period?" It's made of **blocks**, each a period with complete data.

* A **gap** is a period between two blocks.
* An account is **behind** when its coverage ends before the version's date. Closed accounts are never behind.

The Coverage page shows a timeline per account, with gaps and the time an account is behind marked. It shows up to five years at once; scroll left for earlier ones. Uncovered periods are also shaded on the balance charts.

![Coverage timeline with one block selected, a gap in red and an account that is behind in grey](images/coverage.png)

**Declare coverage** records a period as complete, for example a quiet month with no entries. It's on the Coverage page and in `Manage` > `Accounts`. If the period already has coverage or entries, you're told what's there and asked to confirm, because **declaring replaces those entries**.

**Remove** takes coverage away. Select a block on the timeline by clicking it, or with Tab and Enter. That block, all the account's later blocks and every entry in them are deleted once you confirm. So:

* You can't remove only part of a block, or a block in the middle.
* An account with no coverage left has no entries and leaves the dashboard.
* A closed account is reopened if its closed date is no longer covered.

Like any other change, both can be undone in History.

## Importing bank files

You need an [importer](#importers) for that kind of file. Then open `Manage` > `Import`:

1. Choose the importer and the file. A preview appears without saving anything.
2. Check the dates. `From` and `To` start as the first and last date in the file. Widen them if the file covers more days than it has entries for, such as a whole month.
3. Check each account: the rows, how many existing entries will be replaced, and the closing balance, which should match your statement.
4. Fill in anything the app asks for:
   * **Opening balance:** when the file has no balances and the day before isn't covered.
   * **Tickers:** for investments the Book doesn't know yet.
5. Press `Import … entries`.

The whole period becomes covered, and **entries already in it are replaced** by those in the file. You're asked to confirm if that affects existing coverage or entries. That makes it safe to import a file again or to import files that overlap.

Each import is one update. It keeps the original file, which you can download from History.

![Preview of an import, with the dates, the number of rows and the closing balance](images/import.png)

## Importers

An importer is a short Python script that turns one bank's or broker's file into entries. You write it once per file format. It's kept in the Book.

### Create one

Open `Manage` > `Importers` and press `New importer`.

1. Give it a name.
2. Choose where its rows go: **One account**, or a **Routing table** when one file holds several accounts. The table says which account each value in the script's `Account` column belongs to.
3. Write the script, or have an AI assistant write it.
4. Use `Try with a file`. It shows the first rows and anything an import would refuse, without saving.
5. Press `Save importer`.

### Have an AI assistant write it

Press `Get a prompt for an AI assistant`, copy the prompt, and send it to your assistant **with the bank file attached**. Paste the script it writes into `Script` and try it with the same file. If something fails, `Copy error for the assistant` gives you the message to send back.

* The file contains your transactions and may include your account number. Only share it with an assistant you trust with them. The app itself sends nothing.
* Read the script before you try it. It runs on the computer the app runs on and isn't isolated from it.
* The assistant needs a CSV, Excel, HTML or other text export. PDFs don't work.

![The dialog with the prompt to copy](images/assistant-prompt.png)

### Write it yourself

The script defines `parse(file)` and returns a pandas DataFrame, oldest row first:

```python
import pandas as pd
from pf_import import ImportFile, clean, dates, money


def parse(file: ImportFile) -> pd.DataFrame:
    table = file.csv()
    return pd.DataFrame({
        "Date": dates(table["Date"], "%d/%m/%Y"),
        "Amount": money(table["Amount"]),
        "Description": clean(table["Description"]),
    })
```

Columns for a bank account or card:

| Column | |
| ------ | --- |
| `Date` | Required. Use `dates(...)`; text isn't accepted |
| `Amount` | Money in is positive, money out is negative. Give this, `Balance` or both |
| `Balance` | The balance after the row, on every row. With both, each balance must follow from the one before |
| `Description`, `Reference` | Optional text |
| `Account` | Only with a routing table, and then required |

For an Investment account the columns are `Date`, `Type`, `ISIN`, `Name`, `Shares`, `Price` and `Amount`, with `Balance` optional. They follow the same rules as in the [workbook](#investment-accounts).

Scripts can import the Python standard library, `pandas` and the helper `pf_import`, and have 30 seconds to finish. The helper has:

| Helper | |
| ------ | --- |
| `file.csv()`, `file.excel(sheet, header)`, `file.html_table(header)`, `file.text()` | Read the file. With `header="Date"`, the table starts at the row with that heading |
| `money(column)` | `£1,234.56`, `-12.30` or `(12.30)` to numbers; blank becomes 0. It refuses what it can't be sure of, such as `1.234,56` or `12.30 DR` |
| `dates(column, format)` | Dates in the format you give, such as `"%d/%m/%Y"` |
| `clean(column)` | Removes extra spaces |

## Tickers and prices

Shares are valued at each day's market price, in pounds. The app looks for it in this order:

1. Yahoo Finance, with the ticker set in `Manage` > `Tickers`.
2. [EODHD](https://eodhd.com/), by ISIN, if you've [set up a key](../README.md#optional-eodhd-api-key).
3. The price of the last trade. The gain is then unknown.

A holding without a ticker is flagged on the Tickers page. On the Investments page, a clock marks a price more than a few days old and a warning marks a trade price.

Downloaded prices are kept in `price_cache.csv` in the project folder. Delete the file, or rows from it, to download them again.

## Currencies

An account can be in pounds (GBP), US dollars (USD), euros (EUR) or Mexican pesos (MXN). Enter its balances in its own currency. Its own page uses that currency; totals and charts that combine accounts are in pounds, at each day's rate from Yahoo Finance.

If a currency has no rate yet, its accounts are left out of the totals, with a warning, until one can be downloaded.

An Investment account with trades is always counted in pounds, so use GBP for it.

## The dashboard

Most charts have hover details and can be zoomed by dragging; double-click to reset.

An Investment account's balance is its cash plus what its shares **cost**. Gains at market prices are shown separately, so the total balance doesn't include them.

### Overview

![Overview page with summary figures, balance by bank, monthly change and the balance over time](images/overview.png)

* **Summary figures:** the total balance and its change over a year, unrealized gains, and the number of accounts and entries. `Total credit` is what you owe: the sum of the negative balances. `In debit / in credit` counts accounts with a positive and a negative balance.
* **Coverage line:** how many accounts have gaps or are behind.
* **Balance by bank:** a map of your positive balances on any day you choose, by bank and account. Debts aren't shown.
* **Monthly change:** how much the total changed each month of a year. `Cumulative` shows each year's running total from January, one line per year.
* **Balances:** the total over time, daily or averaged over 7, 30 or 90 days. `Breakdown` splits it by bank or account, at month ends.

### Banks

![Banks page with a card per bank](images/banks.png)

A card per bank with its balance, change over a year, share of the total and accounts. Banks whose accounts are all closed are under `Old banks`. On the latest version, a card's menu renames the bank or changes its colour, which the charts use; its accounts get shades of it.

### Accounts

![Accounts page with the table and the details of one account](images/accounts.png)

* **Table:** every account with its balance, 12-month trend, changes, lowest and highest, activity, coverage and any flag.
* **Account details:** click a row, or pick an account, to see its summary, entries, balance (daily or 7-day average), monthly money in and out, entries per month and coverage.
* **Balances:** each day's balance for the dates and accounts you choose, with their total.

### Investments

Shown when the Book has holdings.

![Investments page with the summary, the holdings table and the details of one holding](images/investments.png)

* **Summary:** market value, cost, unrealized gain or loss, profit from this year's sales, and dividends of the last 12 months.
* **Holdings:** current or closed holdings with their price, value, gain, weight, one-year return and volatility. `Export CSV` downloads the table.
* **Holding details:** one holding's accounts, trades, and price per share against what you paid on average.
* **Compare performance:** up to eight lines, all starting at 100, over the period you choose. Add a benchmark by its Yahoo Finance ticker.
* **Portfolio value vs cost**, and **how the holdings move together** over the last year.

Cost and profit use the average-cost method, for each account separately. Returns, comparison and correlation use each holding's own currency.

## History, undo and past versions

Every save is an update, listed in `History` with its date and a summary.

![History page with the updates of a Book](images/history.png)

* **Undo** removes the latest update. To go further back, undo again. An undone update stays in the list but can't be brought back.
* **View**, or the version picker in the toolbar, opens the Book as it was after that update. Past versions are read-only; `Go to latest` takes you back.
* **Download file** gets the file of an import.

Figures on a version stop at its date. A new day doesn't change the dashboard until you save something.

## Backups

On the Books page, `Download backup` saves a Book with its whole history and stored files as a `.pfbook.zip` file. `Restore from backup` makes a new Book from it, owned by whoever restores it, and leaves your other Books alone.

A backup isn't encrypted, so keep it somewhere safe. To back up every Book and user on a server, see [docs/server.md](server.md#backups).

## Workbook format

For creating a Book from Excel. `data/demo_data.xlsx` is a complete example. Its figures are illustrative. Capital letters and spaces in headers don't matter, and empty rows are ignored.

### `Accounts` sheet

| Account id | Bank | Account number | Type | Currency | Covered from | Covered to | Closed date |
| ---------- | ---- | -------------- | ---- | -------- | ------------ | ---------- | ----------- |
| Northbank Current | Northbank | 12345678 | Current | GBP | 01/01/2023 | 31/12/2025 | |
| Pocket Savings | Pocket | 98765432 | Savings | GBP | 01/01/2023 | 31/03/2024 | 31/03/2024 |

* `Account id` must be unique. `Account number` is optional.
* `Type` is `Current`, `Savings`, `Credit Card`, `Loan` or `Investment`.
* `Currency` is `GBP`, `USD`, `EUR` or `MXN`.
* `Covered from` and `Covered to` are the period the account's sheet covers completely. Every entry must fall inside it.
* `Closed date` is blank for open accounts. It can't be after `Covered to`, and no entries may come after it.
* `Status` is optional: `Active` or `Closed`. An account marked `Closed` without a date is closed on its last entry; one marked `Active` can't have a `Closed date`.

### One sheet per account

Named exactly like its `Account id`:

| Date | Balance | Transaction number |
| ---- | ------- | ------------------ |
| 01/01/2025 | 1000 | 1 |
| 02/01/2025 | 1200 | 2 |
| 02/01/2025 | 1150 | 3 |

* `Date` is read day first when it's text.
* `Balance` is the balance after that transaction. It can't be blank.
* When a day has several rows, the highest `Transaction number` is that day's closing balance.

### Investment accounts

These sheets have more columns:

| Date | Transaction number | Type | ISIN | Name | Shares | Price | Amount | Balance |
| ---- | ------------------ | ---- | ---- | ---- | ------ | ----- | ------ | ------- |
| 01/03/2025 | 1 | Deposit | | | | | 2000 | 2000 |
| 15/03/2025 | 2 | Buy | XS0000000001 | Demo World Fund | 10 | 110.50 | 1105 | 895 |

* `Type` is `Buy`, `Sell`, `Deposit`, `Withdrawal`, `Dividend`, `Interest` or `Fee`.
* `Amount` is never negative; the type says whether money came in or went out.
* `Balance` is the cash after the row, or 0 if you only track trades.
* `Buy` and `Sell` rows need an `ISIN`, `Name`, `Shares` and `Price`. `Shares` is positive for a sale too.
* To count a dividend for a holding, give its row the `ISIN`.

### `Tickers` sheet

Needed when there are trades. It must list every ISIN you traded:

| ISIN | YF name |
| ---- | ------- |
| XS0000000001 | DEMO1.L |

`YF name` is the Yahoo Finance ticker, and can be blank.

An old-style `Holdings` sheet isn't accepted. List those trades in the Investment account's sheet.

## Troubleshooting

* **"This Book changed since you opened it":** it was changed in another tab or by another device. Reload, then make your change again.
* **The Book opens on History:** the dashboard can't be shown yet. The reason is at the top, usually that no account has entries.
* **An account is missing from the dashboard:** it has no entries in this version.
* **Save is refused:** the problems are listed. Common ones are an entry outside the account's coverage or after its closed date.
* **`Importers` and `Import` aren't in the menu:** you're on a past version, or your user isn't [allowed to run importers](#signing-in-and-users).
* **Investment figures look flat or are marked with a warning:** there's no market price. Check the holding's [ticker](#tickers-and-prices).
* **"Postgres is not reachable":** start it with `docker compose up -d`.
