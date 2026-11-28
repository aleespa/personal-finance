"""Workbook sheet builders shared by the Books tests."""
import datetime

import pandas as pd

from personal_finance.books.content import BookContent
from personal_finance.books.repository import BookRows


def simple_sheets() -> dict[str, pd.DataFrame]:
    """One current account and no Holdings sheet."""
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


def _holdings(rows) -> pd.DataFrame:
    return pd.DataFrame(
        rows,
        columns=["Date", "Account", "Full name", "ISIN", "YF name",
                 "Transaction type", "Shares", "Price", "Amount"],
    )


def broker_sheets() -> dict[str, pd.DataFrame]:
    """Broker export with two identical market buys, plus matching Holdings rows."""
    row = ["05/01/2025", "Broker A", "Fund B", "XS0000000002", "FUNDB", "Buy", 2.0, 10.0, 20.0]
    return {
        "Accounts": pd.DataFrame(
            [{"Account id": "Broker A cash", "Bank": "Broker A",
              "Type": "Investment", "Currency": "GBP",
              "Covered from": "05/01/2025", "Covered to": "05/01/2025"}]
        ),
        "Broker A cash": pd.DataFrame(
            {
                "Action": ["Market buy", "Market buy"],
                "ISIN": ["XS0000000002"] * 2,
                "Ticker": ["FUNDB"] * 2,
                "No. of shares": [2.0, 2.0],
                "Price / share": [10.0, 10.0],
                "Amount": [20.0, 20.0],
                "Date": ["05/01/2025", "05/01/2025"],
                "Balance": [20.0, 40.0],
                "Transaction number": [1, 2],
            }
        ),
        "Holdings": _holdings([row, list(row)]),
    }


def hand_kept_sheets() -> dict[str, pd.DataFrame]:
    """Simple account plus Broker B Holdings with a buy and a sell."""
    sheets = simple_sheets()
    sheets["Holdings"] = _holdings(
        [
            ["10/01/2025", "Broker B", "Fund A", "XS0000000001", "FUNDA.L", "Buy", 10.0, 100.0, 1000.0],
            ["10/02/2025", "Broker B", "Fund A", "XS0000000001", "FUNDA", "Sell", -4.0, 110.0, -440.0],
        ]
    )
    return sheets


def hand_kept_collision_sheets() -> dict[str, pd.DataFrame]:
    """Accounts already lists the account the Broker B Holdings would create."""
    sheets = hand_kept_sheets()
    sheets["Accounts"] = pd.concat(
        [
            sheets["Accounts"],
            pd.DataFrame(
                [{"Account id": "Broker B - Stocks", "Bank": "Broker B",
                  "Type": "Investment", "Currency": "GBP",
                  "Covered from": "01/01/2025", "Covered to": "01/01/2025"}]
            ),
        ],
        ignore_index=True,
    )
    sheets["Broker B - Stocks"] = pd.DataFrame(
        {"Date": ["01/01/2025"], "Balance": [1.0], "Transaction number": [1]}
    )
    return sheets


def quantity_sheets() -> dict[str, pd.DataFrame]:
    """Like broker_sheets, but the export calls the share count 'Quantity'."""
    sheets = broker_sheets()
    cash = sheets["Broker A cash"].rename(columns={"No. of shares": "Quantity"})
    sheets["Broker A cash"] = cash
    return sheets


def rows_of(content: BookContent) -> BookRows:
    """A Book's open rows as the repository would load them: ids 1..n per table."""
    return BookRows(
        seq=1,
        accounts=list(enumerate(content.accounts, 1)),
        entries=list(enumerate(content.entries, 1)),
        tickers=[(n, isin, yf) for n, (isin, yf) in enumerate(content.tickers.items(), 1)],
        blocks=list(enumerate(content.blocks, 1)),
    )
