"""Turn Book content back into the workbook-shaped sheets the pipeline reads."""
from uuid import UUID

import pandas as pd

from personal_finance.books.content import BookContent, EntryRecord
from personal_finance.books.seed import content_from_workbook
from personal_finance.data import read_workbook

_HOLDINGS_COLUMNS = [
    "Date", "Account", "Full name", "ISIN", "YF name", "Transaction type", "Shares", "Price", "Amount",
]


def content_to_sheets(content: BookContent) -> dict[str, pd.DataFrame]:
    entries: dict[UUID, list[EntryRecord]] = {}
    for entry in content.entries:
        entries.setdefault(entry.account_uid, []).append(entry)
    accounts = sorted(
        (a for a in content.accounts if a.account_uid in entries), key=lambda a: a.position
    )
    position = {a.account_uid: a.position for a in accounts}
    ids = {a.account_uid: a.account_id for a in accounts}
    bank_names = {b.bank_uid: b.name for b in content.banks}
    sheets: dict[str, pd.DataFrame] = {
        "Accounts": pd.DataFrame(
            {
                "Account id": [a.account_id for a in accounts],
                "Bank": [bank_names.get(a.bank_uid) for a in accounts],
                "Account number": [a.account_number for a in accounts],
                "Type": [a.type for a in accounts],
                "Currency": [a.currency for a in accounts],
                "Status": [a.status for a in accounts],
                "Closed date": [
                    None if a.closed_date is None else pd.Timestamp(a.closed_date)
                    for a in accounts
                ],
            }
        )
    }
    for account in accounts:
        rows = entries[account.account_uid]
        sheets[account.account_id] = pd.DataFrame(
            {
                "Date": pd.to_datetime([e.date for e in rows]).normalize(),
                "Balance": [e.balance for e in rows],
                "Transaction number": [e.transaction_number for e in rows],
                # Shown in the entries table only (account_stats.account_entries).
                "Description": [e.description for e in rows],
                # A trade's own amount, signed (a Buy is money out); a hand-entered trade
                # stores the cash change instead, which can be 0.
                "Amount": [
                    e.amount if e.trade is None
                    else -e.trade.amount if e.trade.type == "Buy" else e.trade.amount
                    for e in rows
                ],
                "Reference": [e.external_id for e in rows],
                "Trade type": [e.trade.type if e.trade else None for e in rows],
                "ISIN": [e.trade.isin if e.trade else None for e in rows],
                "Name": [e.trade.name if e.trade else None for e in rows],
                "Shares": [e.trade.shares if e.trade else None for e in rows],
                "Price": [e.trade.price if e.trade else None for e in rows],
            }
        )

    trades = sorted(
        (e for e in content.entries if e.trade is not None),
        key=lambda e: (
            e.date,
            position.get(e.account_uid, 0),
            float("inf") if e.transaction_number is None else e.transaction_number,
        ),
    )
    if trades:
        sheets["Holdings"] = pd.DataFrame(
            {
                "Date": pd.to_datetime([e.date for e in trades]).normalize(),
                # The Investment account the trade belongs to (its account id).
                "Account": [ids[e.account_uid] for e in trades],
                "Full name": [e.trade.name for e in trades],
                "ISIN": [e.trade.isin for e in trades],
                # NaN, like a blank cell read from Excel, so a missing ticker
                # is dropped by groupby rather than becoming "".
                "YF name": [content.tickers.get(e.trade.isin, float("nan")) for e in trades],
                "Transaction type": [e.trade.type for e in trades],
                "Shares": [e.trade.shares for e in trades],
                "Price": [e.trade.price for e in trades],
                "Amount": [e.trade.amount for e in trades],
            },
            columns=_HOLDINGS_COLUMNS,
        )
    return sheets


def workbook_to_sheets(source) -> dict[str, pd.DataFrame]:
    """The pipeline sheets for a workbook, read the one way the app reads workbooks: the seed.

    ``source`` is a path, a file-like object, or an already parsed sheets dict.
    """
    sheets = source if isinstance(source, dict) else read_workbook(source)
    return content_to_sheets(content_from_workbook(sheets).content)
