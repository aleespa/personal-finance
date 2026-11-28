"""Build a Book's content from a parsed workbook, without fetching prices."""
import datetime as dt
import math
from dataclasses import dataclass
from uuid import UUID, uuid4

import numpy as np
import pandas as pd

from personal_finance.books.content import (
    AccountRecord,
    BlockRecord,
    BookContent,
    EntryRecord,
    TradeDetails,
)
from personal_finance.data import read_accounts_table, read_historical_data, read_holdings
from personal_finance.schemas import WorkbookValidationError, excel_rows

_CORE_COLUMNS = {"date", "balance", "transaction_number"}
_SHARES_TOLERANCE = 1e-6
_SHARE_COLUMNS = ("shares", "no_of_shares", "quantity", "units")


@dataclass(frozen=True)
class SeedResult:
    content: BookContent
    summary: str


def content_from_workbook(sheets: dict[str, pd.DataFrame]) -> SeedResult:
    accounts_table = read_accounts_table(sheets)
    has_holdings = "Holdings" in sheets
    if accounts_table is None and not has_holdings:
        raise WorkbookValidationError("The workbook has no 'Accounts' or 'Holdings' sheet.")

    accounts: list[AccountRecord] = []
    entries: list[EntryRecord] = []
    blocks: list[BlockRecord] = []

    if accounts_table is not None:
        _check_coverage_columns(accounts_table)
        for _, row in accounts_table.iterrows():
            transactions = read_historical_data(sheets, row["account_id"])
            accounts.append(_account_record(row, len(accounts)))
            blocks.append(_block(accounts[-1].account_uid, row, transactions))
            entries.extend(_entries(accounts[-1].account_uid, transactions))
        _check_closed_dates(accounts_table)

    tickers: dict[str, str] = {}
    attached = moved = 0
    if has_holdings:
        holdings = read_holdings(sheets["Holdings"])
        tickers = _tickers(holdings)
        known = len(accounts)
        attached, moved = _fold_holdings(holdings, accounts, entries)
        blocks.extend(_trade_blocks(accounts[known:], entries))

    if not accounts:
        # Sheets that are there but empty, as the old upload reported them.
        raise WorkbookValidationError("The workbook has no 'Accounts' or 'Holdings' sheet.")

    summary = f"Created from {len(accounts)} accounts and {len(entries)} entries"
    if has_holdings:
        summary += (
            f"; {attached} Holdings rows attached to existing entries, "
            f"{moved} moved to new investment accounts"
        )
    return SeedResult(BookContent(accounts, entries, tickers, blocks), summary)


def _check_coverage_columns(table: pd.DataFrame) -> None:
    columns = (("covered_from", "Covered from"), ("covered_to", "Covered to"))
    missing = [header for column, header in columns if column not in table.columns]
    if missing:
        names = ", ".join(f"'{m}'" for m in missing)
        raise WorkbookValidationError(
            f"Sheet 'Accounts' has problems:\n- missing required column(s) {names}"
        )
    for column, header in columns:
        blank = table[column].isna()
        if blank.any():
            raise WorkbookValidationError(
                f"Sheet 'Accounts': '{header}' is blank in Excel row(s) "
                f"{excel_rows(table.index[blank])}."
            )
    backwards = table["covered_from"] > table["covered_to"]
    if backwards.any():
        raise WorkbookValidationError(
            "Sheet 'Accounts' has 'Covered from' after 'Covered to' in Excel row(s) "
            f"{excel_rows(table.index[backwards])}."
        )


def _check_closed_dates(table: pd.DataFrame) -> None:
    if "closed_date" not in table.columns:
        return
    late = table["closed_date"].notna() & (table["closed_date"] > table["covered_to"])
    if late.any():
        raise WorkbookValidationError(
            "Sheet 'Accounts' has a 'Closed date' after 'Covered to' in Excel row(s) "
            f"{excel_rows(table.index[late])}."
        )


def _block(account_uid: UUID, row: pd.Series, transactions: pd.DataFrame) -> BlockRecord:
    start, end = row["covered_from"].normalize(), row["covered_to"].normalize()
    days = transactions["date"].dt.normalize()
    outside = (days < start) | (days > end)
    if outside.any():
        raise WorkbookValidationError(
            f"Sheet '{row['account_id']}' has balance entries outside the account's coverage "
            f"({start:%d/%m/%Y} to {end:%d/%m/%Y}) in Excel row(s) "
            f"{excel_rows(transactions.index[outside])}."
        )
    return BlockRecord(account_uid, start.date(), end.date())


def _trade_blocks(new_accounts: list[AccountRecord], entries: list[EntryRecord]) -> list[BlockRecord]:
    """Accounts the seed created from Holdings are covered from their first to last trade."""
    blocks = []
    for account in new_accounts:
        days = [e.date.date() for e in entries if e.account_uid == account.account_uid]
        blocks.append(BlockRecord(account.account_uid, min(days), max(days)))
    return blocks


def _account_record(row: pd.Series, position: int) -> AccountRecord:
    closed = row.get("closed_date")
    return AccountRecord(
        account_uid=uuid4(),
        account_id=row["account_id"],
        bank=_text_or_none(row.get("bank")),
        account_number=_account_number(row.get("account_number")),
        type=row["type"],
        currency=row["currency"],
        status=_text_or_none(row.get("status")),
        closed_date=None if pd.isna(closed) else pd.Timestamp(closed).date(),
        position=position,
    )


def _text_or_none(value) -> str | None:
    return None if _is_blank(value) else str(value)


def _account_number(value) -> str | None:
    if _is_blank(value):
        return None
    if isinstance(value, (float, np.floating)) and float(value).is_integer():
        return str(int(value))
    return str(value)


def _is_blank(value) -> bool:
    return value is None or (not isinstance(value, (str, list, dict)) and bool(pd.isna(value)))


def _json_safe(value):
    if _is_blank(value):
        return None
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if isinstance(value, dt.datetime):
        return value.isoformat()
    if isinstance(value, dt.date):
        return value.isoformat()
    if isinstance(value, dt.time):
        return value.strftime("%H:%M:%S")
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        return float(value)
    if isinstance(value, np.generic):
        return value.item()
    return value


def _number(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return None if math.isnan(value) else float(value)


def _entries(account_uid: UUID, transactions: pd.DataFrame) -> list[EntryRecord]:
    records = []
    for _, row in transactions.iterrows():
        raw = {
            column: _json_safe(value)
            for column, value in row.items()
            if column not in _CORE_COLUMNS
        }
        transaction_number = row["transaction_number"]
        description = raw.get("description") or raw.get("transaction_description")
        external_id = raw.get("reference") or raw.get("id")
        records.append(
            EntryRecord(
                account_uid=account_uid,
                date=pd.Timestamp(row["date"]).to_pydatetime(),
                balance=float(row["balance"]),
                transaction_number=None if pd.isna(transaction_number) else float(transaction_number),
                description=None if description is None else str(description),
                amount=_explicit_amount(raw),
                external_id=None if external_id is None else str(external_id),
                raw=raw,
                trade=None,
            )
        )
    return _fill_amounts(records)


def _explicit_amount(raw: dict) -> float | None:
    amount = _number(raw.get("amount"))
    if amount is not None:
        return amount
    money_in, money_out = _number(raw.get("money_in")), _number(raw.get("money_out"))
    if money_in is None and money_out is None:
        return None
    return (money_in or 0.0) - (money_out or 0.0)


def _fill_amounts(records: list[EntryRecord]) -> list[EntryRecord]:
    """Entries with no amount get the change from the previous balance."""
    order = sorted(
        range(len(records)),
        key=lambda i: (
            records[i].date,
            math.inf if records[i].transaction_number is None else records[i].transaction_number,
        ),
    )
    filled = list(records)
    previous = None
    for i in order:
        record = records[i]
        if record.amount is None:
            amount = record.balance if previous is None else record.balance - previous
            filled[i] = EntryRecord(**{**record.__dict__, "amount": amount})
        previous = record.balance
    return filled


def _tickers(holdings: pd.DataFrame) -> dict[str, str]:
    tickers: dict[str, str] = {}
    for isin, name in zip(holdings["isin"], holdings["yf_name"]):
        if not _is_blank(name) and str(name).strip() and isin not in tickers:
            tickers[isin] = str(name)
    return tickers


def _fold_holdings(
    holdings: pd.DataFrame, accounts: list[AccountRecord], entries: list[EntryRecord]
) -> tuple[int, int]:
    """Attach each Holdings row to a matching entry, else move it to an investment account."""
    sheet_names = {a.account_id for a in accounts}
    used: set[int] = set()
    new_accounts: dict[str, AccountRecord] = {}
    new_entries: list[tuple[str, pd.Timestamp, EntryRecord]] = []
    attached = moved = 0

    for _, row in holdings.iterrows():
        trade = _trade(row)
        match = _find_entry(entries, used, trade, row["date"])
        if match is not None:
            used.add(match)
            entries[match] = EntryRecord(**{**entries[match].__dict__, "trade": trade})
            attached += 1
            continue

        label = _text_or_none(row.get("account"))
        name = f"{label} - Stocks" if label else "Investments"
        if name in sheet_names:
            raise WorkbookValidationError(
                f"Sheet 'Holdings' would create account '{name}', but an account with "
                "that id already exists. Rename it in the Accounts sheet."
            )
        if name not in new_accounts:
            new_accounts[name] = AccountRecord(
                account_uid=uuid4(),
                account_id=name,
                bank=label,
                account_number=None,
                type="Investment",
                currency="GBP",
                status=None,
                closed_date=None,
                position=len(accounts) + len(new_accounts),
            )
        raw = {
            column: _json_safe(value)
            for column, value in row.items()
        }
        new_entries.append(
            (
                name,
                row["date"],
                EntryRecord(
                    account_uid=new_accounts[name].account_uid,
                    date=pd.Timestamp(row["date"]).to_pydatetime(),
                    balance=0.0,
                    transaction_number=None,
                    description=trade.name,
                    amount=None,
                    external_id=None,
                    raw=raw,
                    trade=trade,
                ),
            )
        )
        moved += 1

    accounts.extend(new_accounts.values())
    counters: dict[str, int] = {}
    for name, _, entry in sorted(new_entries, key=lambda item: item[1]):
        counters[name] = counters.get(name, 0) + 1
        entries.append(EntryRecord(**{**entry.__dict__, "transaction_number": float(counters[name])}))
    return attached, moved


def _trade(row: pd.Series) -> TradeDetails:
    shares, price = float(row["shares"]), float(row["price"])
    amount = _number(row.get("amount"))
    kind = _text_or_none(row.get("transaction_type"))
    return TradeDetails(
        isin=row["isin"],
        name=row["full_name"],
        type=kind or ("Sell" if shares < 0 else "Buy"),
        shares=shares,
        price=price,
        amount=shares * price if amount is None else amount,
    )


def _find_entry(entries, used, trade: TradeDetails, date) -> int | None:
    day = pd.Timestamp(date).date()
    for i, entry in enumerate(entries):
        if i in used or entry.trade is not None:
            continue
        shares = next(
            (n for n in (_number(entry.raw.get(c)) for c in _SHARE_COLUMNS) if n is not None),
            None,
        )
        if (
            entry.raw.get("isin") == trade.isin
            and entry.date.date() == day
            and shares is not None
            and abs(abs(shares) - abs(trade.shares)) <= _SHARES_TOLERANCE
        ):
            return i
    return None
