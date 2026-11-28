"""Workbook sheet builders shared by the Books tests."""
import datetime

import pandas as pd


def simple_sheets() -> dict[str, pd.DataFrame]:
    """One current account and no Holdings sheet."""
    return {
        "Accounts": pd.DataFrame(
            [{"Account id": "Bank A", "Bank": "Barclays", "Type": "Current", "Currency": "GBP"}]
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


def santander_sheets() -> dict[str, pd.DataFrame]:
    """Money in / money out columns, with blanks."""
    return {
        "Accounts": pd.DataFrame(
            [{"Account id": "San", "Bank": "Santander", "Type": "Current", "Currency": "GBP"}]
        ),
        "San": pd.DataFrame(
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


def t212_sheets() -> dict[str, pd.DataFrame]:
    """Trading212 export with two identical market buys, plus matching Holdings rows."""
    row = ["05/01/2025", "Trading212", "Apple", "US0378331005", "AAPL", "Buy", 2.0, 10.0, 20.0]
    return {
        "Accounts": pd.DataFrame(
            [{"Account id": "Trading212-Stocks", "Bank": "Trading212",
              "Type": "Investment", "Currency": "GBP"}]
        ),
        "Trading212-Stocks": pd.DataFrame(
            {
                "Action": ["Market buy", "Market buy"],
                "ISIN": ["US0378331005"] * 2,
                "Ticker": ["AAA"] * 2,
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


def moneybox_sheets() -> dict[str, pd.DataFrame]:
    """Simple account plus Moneybox Holdings with a buy and a sell."""
    sheets = simple_sheets()
    sheets["Holdings"] = _holdings(
        [
            ["10/01/2025", "Moneybox", "World", "IE00BK5BQT80", "VWRP.L", "Buy", 10.0, 100.0, 1000.0],
            ["10/02/2025", "Moneybox", "World", "IE00BK5BQT80", "VWRP", "Sell", -4.0, 110.0, -440.0],
        ]
    )
    return sheets


def moneybox_collision_sheets() -> dict[str, pd.DataFrame]:
    """Accounts already lists the account the Moneybox Holdings would create."""
    sheets = moneybox_sheets()
    sheets["Accounts"] = pd.concat(
        [
            sheets["Accounts"],
            pd.DataFrame(
                [{"Account id": "Moneybox - Stocks", "Bank": "Moneybox",
                  "Type": "Investment", "Currency": "GBP"}]
            ),
        ],
        ignore_index=True,
    )
    sheets["Moneybox - Stocks"] = pd.DataFrame(
        {"Date": ["01/01/2025"], "Balance": [1.0], "Transaction number": [1]}
    )
    return sheets
