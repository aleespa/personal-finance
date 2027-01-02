"""The prompt that asks an AI assistant to write an importer script.

The user sends it with a bank file attached, outside the app. It holds the script's contract
and the helper module's source, and nothing from the Book. tests/test_import_prompt.py runs the
examples and checks the facts here against the code.
"""
from pathlib import Path
from typing import Literal

import pandas as pd

from personal_finance.imports import pf_import
from personal_finance.imports.run import TIMEOUT_SECONDS
from personal_finance.schemas import INVESTMENT_TYPES

Content = Literal["cash", "investment", "both"]

_INTRO = """\
The attached file is an export from my bank or broker. Write a Python script that
converts it, and future exports in the same format, into rows for my personal finance
app.

FIRST, STUDY THE WHOLE FILE
Work these out from the data, not from the first few rows:
- where the table starts, and any title, total or footer lines
- the date format (a day above 12 settles day/month order)
- which sign or column means money out (a balance column can confirm it)
- whether the newest or the oldest rows come first
- whether there are pending or declined transactions
Ask me only if the file doesn't settle something that would change the result.
Otherwise go ahead. If no file is attached, or it is a PDF, tell me and stop: the app
needs a CSV, Excel, HTML or other text export.

THE SCRIPT
- Define one top-level function, parse(file), that returns a pandas DataFrame.
- Import only the Python standard library, pandas ({pandas}) and pf_import.
- Use only the `file` argument: no other files, network, subprocesses or input().
- It must finish within {timeout} seconds and give the same result every time.
- It must work on next month's export: don't hard-code dates, row counts or amounts
  from this file.
- Don't copy names, account numbers or transactions into the code or comments."""

_DATE = """\
- Date (required): real datetimes from dates(...), never text, never blank, with no
  time zone."""

_CASH = """\
- Amount and/or Balance (at least one; both if the file has both): plain numbers.
  - Amount: positive for money in, negative for money out. On a credit card, purchases
    are negative and payments to the card are positive.
  - Balance: the account's balance after that row; money owed is negative. Fill it on
    every row or leave the column out.
  - With both, each Balance must equal the previous Balance plus the Amount.
- Description (optional): text."""

_INVESTMENT = """\
- These columns must all exist: Date, Type, ISIN, Name, Shares, Price, Amount.
- Type is one of: {types}. Map the
  file's own words to these, and raise ValueError for any you don't recognise.
- Buy and Sell rows need ISIN, Name, Shares (more than 0, also for Sell) and Price (per
  share). On other rows these may be blank, but give a Dividend its ISIN if the file
  has it.
- Amount: a plain number, never negative. The app takes the direction from Type:
  {outflows} take money out, the others bring it in.
- Balance (optional): the cash balance after that row. Fill it on every row or leave the
  column out. Each one must follow from the previous Balance and the Amount."""

_COMMON = """\
- Reference (optional): text, for the bank's own transaction ID.
{account}
- Oldest rows first. If the file is newest first, reverse it instead of sorting, so that
  rows on the same day stay in the right order.
- Keep every completed transaction, including transfers and duplicates. Leave out only
  pending or declined ones, and totals or footer lines.
- If something is unexpected, such as an unknown status, raise ValueError with a clear
  message. Never skip or guess silently."""

_NO_ACCOUNT = "- No column called Account."
_ACCOUNT = """\
- Account (required): text saying which account each row belongs to, exactly as the file
  identifies it. Never blank.
- The balance rules apply within each account. The rows as a whole must also be oldest
  first."""

_HELPER = """\
THE HELPER MODULE
The app provides pf_import, and this is its full source. Don't include it in your answer.
money() turns blanks into 0, so don't let it turn a blank balance into 0. It refuses
formats it can't be sure of, such as 1.234,56 or 12.30 DR: convert those first.

--- pf_import.py ---
{helper}
--- end of pf_import.py ---"""

CASH_EXAMPLE = '''\
import pandas as pd
from pf_import import ImportFile, clean, dates, money


def parse(file: ImportFile) -> pd.DataFrame:
    table = file.csv(skiprows=3, dtype=str)  # three title lines above the header
    table = table.iloc[::-1]  # the file is newest first
    return pd.DataFrame({
        "Date": dates(table["Date"], "%d/%m/%Y"),
        "Amount": money(table["Paid in"]) - money(table["Paid out"]),
        "Balance": money(table["Balance"]),
        "Description": clean(table["Details"]),
    })
'''

INVESTMENT_EXAMPLE = '''\
import pandas as pd
from pf_import import ImportFile, clean, dates, money

TYPES = {"Purchase": "Buy", "Sale": "Sell", "Top-up": "Deposit", "Income": "Dividend"}


def parse(file: ImportFile) -> pd.DataFrame:
    table = file.csv(dtype=str)
    unknown = set(table["Action"].fillna("")) - set(TYPES)
    if unknown:
        raise ValueError(f"Unknown actions: {sorted(unknown)}")
    return pd.DataFrame({
        "Date": dates(table["Time"], "%Y-%m-%d %H:%M:%S"),
        "Type": table["Action"].map(TYPES),
        "ISIN": table["ISIN"],
        "Name": clean(table["Investment"]),
        "Shares": pd.to_numeric(table["Quantity"]),
        "Price": pd.to_numeric(table["Price per share"]),
        "Amount": money(table["Total"]).abs(),
    })
'''

_TEST = """\
TEST IT
If you can run code, save the helper as pf_import.py and run parse(ImportFile(name, data))
on the whole attached file. Check that:
- every transaction in the file is in the result, or you can say why it isn't
- dates are never blank and never go backwards
- each balance, if there are any, follows from the one before
Fix the script until all of this holds. If you can't run code, say so.

YOUR ANSWER
1. The complete script in one code block, ready to paste.
2. What you checked: rows in the file, rows returned, rows left out and why, the first and
   last dates, and the total in and out{values}.
3. Any assumptions you made, in a short list.
If I send back an error from the app, reply with the whole corrected script.
"""


def build_prompt(content: Content, routed: bool) -> str:
    """The prompt for a file with this content; `routed` when rows go to several accounts."""
    investment = _INVESTMENT.format(types=", ".join(INVESTMENT_TYPES), outflows="Buy, Withdrawal and Fee")
    rules = {
        "cash": _CASH,
        "investment": investment,
        "both": f"Rows of a bank account or card:\n{_CASH}\nRows of an investment account:\n{investment}\n"
                "All rows:",
    }[content]
    common = _COMMON.format(account=_ACCOUNT if routed else _NO_ACCOUNT)
    helper = Path(pf_import.__file__).read_text(encoding="utf-8").strip()
    examples = {
        "cash": CASH_EXAMPLE, "investment": INVESTMENT_EXAMPLE,
        "both": f"{CASH_EXAMPLE}\nand for an investment account:\n\n{INVESTMENT_EXAMPLE}",
    }[content]
    missing = "; this one has no Account column" if routed else ""
    return "\n\n".join([
        _INTRO.format(pandas=".".join(pd.__version__.split(".")[:2]), timeout=TIMEOUT_SECONDS),
        f"THE ROWS IT RETURNS\n{_DATE}\n{rules}\n{common}",
        _HELPER.format(helper=helper),
        f"EXAMPLE (the style only; my file will differ{missing})\n\n{examples.strip()}",
        _TEST.format(values=", and the distinct Account values" if routed else ""),
    ])
