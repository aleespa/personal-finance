"""Build a Book's content from a parsed workbook, without fetching prices."""
import datetime as dt
import math
from dataclasses import dataclass
from uuid import UUID, uuid4

import numpy as np
import pandas as pd

from personal_finance.books.banks import HOLDINGS_COLOR, HOLDINGS_NAME, bank_key, check_name, default_color
from personal_finance.books.content import (
    AccountRecord,
    BankRecord,
    BlockRecord,
    BookContent,
    EntryRecord,
    TradeDetails,
)
from personal_finance.data import (
    read_accounts_table,
    read_historical_data,
    read_investment_data,
    read_tickers,
)
from personal_finance.schemas import WorkbookValidationError, excel_rows

_CORE_COLUMNS = {"date", "balance", "transaction_number"}
_OUTFLOWS = {"Buy", "Withdrawal", "Fee"}


@dataclass(frozen=True)
class SeedResult:
    content: BookContent
    summary: str


def content_from_workbook(sheets: dict[str, pd.DataFrame]) -> SeedResult:
    if "Holdings" in sheets:
        raise WorkbookValidationError(
            "The 'Holdings' sheet is no longer read. Put each trade in its investment "
            "account's sheet (Type Buy or Sell) and list its ISIN in a 'Tickers' sheet."
        )
    accounts_table = read_accounts_table(sheets)
    if accounts_table is None or accounts_table.empty:
        raise WorkbookValidationError("The workbook has no 'Accounts' sheet.")
    _check_coverage_columns(accounts_table)
    banks, bank_uids = _banks(accounts_table)

    accounts: list[AccountRecord] = []
    entries: list[EntryRecord] = []
    blocks: list[BlockRecord] = []
    traded: dict[str, set[str]] = {}
    for _, row in accounts_table.iterrows():
        investment = row["type"] == "Investment"
        read = read_investment_data if investment else read_historical_data
        transactions = read(sheets, row["account_id"])
        accounts.append(_account_record(row, len(accounts), bank_uids))
        blocks.append(_block(accounts[-1].account_uid, row, transactions))
        account_entries = entries_from_rows(accounts[-1].account_uid, transactions, investment)
        entries.extend(account_entries)
        isins = {e.trade.isin for e in account_entries if e.trade}
        if isins:
            traded[row["account_id"]] = isins
    _check_closed_dates(accounts_table)

    listed = read_tickers(sheets) or {}
    _check_traded_isins(traded, listed)
    tickers = {isin: name for isin, name in listed.items() if name}

    summary = f"Created from {len(accounts)} accounts and {len(entries)} entries"
    trades = sum(e.trade is not None for e in entries)
    if trades:
        summary += f", {trades} trades"
    banks.append(BankRecord(uuid4(), HOLDINGS_NAME, HOLDINGS_COLOR, holdings=True))
    return SeedResult(BookContent(accounts, entries, tickers, blocks, banks=banks), summary)


def _check_traded_isins(traded: dict[str, set[str]], listed: dict[str, str | None]) -> None:
    problems = [
        f"Sheet '{account_id}' trades ISIN(s) {', '.join(sorted(missing))} "
        "that are not listed in the 'Tickers' sheet."
        for account_id, isins in traded.items()
        if (missing := isins - listed.keys())
    ]
    if problems:
        raise WorkbookValidationError("\n".join(problems))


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


def _banks(table: pd.DataFrame) -> tuple[list[BankRecord], dict[str, UUID]]:
    """One bank per name, ignoring case and surrounding spaces; named by its first spelling."""
    banks: list[BankRecord] = []
    uids: dict[str, UUID] = {}
    reserved = []
    for index, value in table.get("bank", pd.Series(dtype=object)).items():
        name = (_text_or_none(value) or "").strip()
        if not name or bank_key(name) in uids:
            continue
        if check_name(name, [], None) is not None:  # only reserved names can fail on an empty list
            reserved.append(index)
            continue
        bank = BankRecord(uuid4(), name, default_color(banks))
        banks.append(bank)
        uids[bank_key(name)] = bank.bank_uid
    if reserved:
        raise WorkbookValidationError(
            f"Sheet 'Accounts' uses a reserved bank name in Excel row(s) {excel_rows(reserved)}."
        )
    return banks, uids


def _account_record(row: pd.Series, position: int, bank_uids: dict[str, UUID]) -> AccountRecord:
    closed = row.get("closed_date")
    bank = (_text_or_none(row.get("bank")) or "").strip()
    return AccountRecord(
        account_uid=uuid4(),
        account_id=row["account_id"],
        bank_uid=bank_uids.get(bank_key(bank)) if bank else None,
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


def entries_from_rows(account_uid: UUID, transactions: pd.DataFrame, investment: bool) -> list[EntryRecord]:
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
        amount, trade = _explicit_amount(raw), None
        if investment:
            amount = _signed_amount(raw)
            description = raw["name"] if raw["type"] in ("Buy", "Sell") else raw["type"]
            trade = _trade(raw)
        records.append(
            EntryRecord(
                account_uid=account_uid,
                date=pd.Timestamp(row["date"]).to_pydatetime(),
                balance=float(row["balance"]),
                transaction_number=None if pd.isna(transaction_number) else float(transaction_number),
                description=None if description is None else str(description),
                amount=amount,
                external_id=None if external_id is None else str(external_id),
                raw=raw,
                trade=trade,
            )
        )
    return _fill_amounts(records)


def _signed_amount(raw: dict) -> float:
    amount = float(raw["amount"])
    return -amount if raw["type"] in _OUTFLOWS else amount


def _trade(raw: dict) -> TradeDetails | None:
    if raw["type"] not in ("Buy", "Sell"):
        return None
    shares = float(raw["shares"])
    return TradeDetails(
        isin=raw["isin"],
        name=raw["name"],
        type=raw["type"],
        shares=-shares if raw["type"] == "Sell" else shares,
        price=float(raw["price"]),
        amount=float(raw["amount"]),
    )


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
        if math.isnan(record.balance):
            continue
        if record.amount is None:
            amount = record.balance if previous is None else record.balance - previous
            filled[i] = EntryRecord(**{**record.__dict__, "amount": amount})
        previous = record.balance
    return filled
