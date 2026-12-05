"""Workbook sheet builders shared by the Books tests."""
import datetime

import pandas as pd

from personal_finance.books.content import BookContent
from personal_finance.books.repository import BookRows


def simple_sheets() -> dict[str, pd.DataFrame]:
    """One current account."""
    return {
        "Accounts": pd.DataFrame(
            [{"Account id": "Bank A", "Bank": "Northbank", "Type": "Current", "Currency": "GBP",
              "Covered from": "01/01/2025", "Covered to": "01/03/2025"}]
        ),
        "Bank A": pd.DataFrame(
            {
                "Date": ["01/01/2025", "01/02/2025", "01/03/2025"],
                "Balance": [100.0, 150.0, 120.0],
                "Transaction number": [1, 2, 3],
            }
        ),
    }


def sheets_with_extras() -> dict[str, pd.DataFrame]:
    """An account sheet with a time, a blank note and a reference column."""
    sheets = simple_sheets()
    sheets["Bank A"]["Time"] = [datetime.time(9, 30), datetime.time(10, 0), datetime.time(11, 0)]
    sheets["Bank A"]["Notes"] = [float("nan"), "rent", float("nan")]
    sheets["Bank A"]["Reference"] = ["AT123", "AT124", "AT125"]
    return sheets


def money_in_out_sheets() -> dict[str, pd.DataFrame]:
    """Money in / money out columns, with blanks."""
    return {
        "Accounts": pd.DataFrame(
            [{"Account id": "East", "Bank": "Eastbank", "Type": "Current", "Currency": "GBP",
              "Covered from": "01/01/2025", "Covered to": "02/01/2025"}]
        ),
        "East": pd.DataFrame(
            {
                "Date": ["01/01/2025", "02/01/2025"],
                "Money in": [924.0, float("nan")],
                "Money out": [float("nan"), 8.5],
                "Balance": [924.0, 915.5],
                "Transaction number": [1, 2],
            }
        ),
    }


def investment_sheets() -> dict[str, pd.DataFrame]:
    """One Investment account with a trade of every kind, plus a Tickers sheet."""
    nan = float("nan")
    return {
        "Accounts": pd.DataFrame(
            [{"Account id": "Broker", "Bank": "Demo Broker", "Type": "Investment", "Currency": "GBP",
              "Covered from": "01/01/2025", "Covered to": "31/03/2025"}]
        ),
        "Broker": pd.DataFrame(
            {
                "Date": ["02/01/2025", "10/01/2025", "20/01/2025", "05/02/2025",
                         "10/02/2025", "01/03/2025", "15/03/2025"],
                "Transaction number": [1, 1, 1, 1, 1, 1, 1],
                "Type": ["Deposit", "Buy", "Dividend", "Sell", "Interest", "Fee", "Withdrawal"],
                "ISIN": [nan, "XS0000000002", "XS0000000002", "XS0000000002", nan, nan, nan],
                "Name": [nan, "Demo Fund 2", nan, "Demo Fund 2", nan, nan, nan],
                "Shares": [nan, 4.0, nan, 1.0, nan, nan, nan],
                "Price": [nan, 100.0, nan, 110.0, nan, nan, nan],
                "Amount": [1000.0, 400.0, 5.0, 110.0, 1.0, 2.0, 50.0],
                "Balance": [1000.0, 600.0, 605.0, 715.0, 716.0, 714.0, 664.0],
            }
        ),
        "Tickers": pd.DataFrame({"ISIN": ["XS0000000002"], "YF name": ["DEMO2.L"]}),
    }


def bank_and_investment_sheets() -> dict[str, pd.DataFrame]:
    """The simple current account plus the Investment account of ``investment_sheets``."""
    simple, investment = simple_sheets(), investment_sheets()
    accounts = pd.concat([simple["Accounts"], investment["Accounts"]], ignore_index=True)
    return {**simple, **investment, "Accounts": accounts}


def rows_of(content: BookContent) -> BookRows:
    """A Book's open rows as the repository would load them: ids 1..n per table."""
    return BookRows(
        seq=1,
        accounts=list(enumerate(content.accounts, 1)),
        entries=list(enumerate(content.entries, 1)),
        tickers=[(n, isin, yf) for n, (isin, yf) in enumerate(content.tickers.items(), 1)],
        blocks=list(enumerate(content.blocks, 1)),
        banks=list(enumerate(content.banks, 1)),
    )
