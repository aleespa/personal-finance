"""Check an importer script's output and split it into entries per account."""
from uuid import UUID

import pandas as pd

from personal_finance.books.content import AccountRecord, EntryRecord, ImporterRecord
from personal_finance.books.seed import entries_from_rows
from personal_finance.data import _check_trades, clean_trade_text, normalize_column_names
from personal_finance.schemas import (
    IMPORT_CASH_SCHEMA,
    IMPORT_INVESTMENT_SCHEMA,
    WorkbookValidationError,
    excel_rows,
    validate_sheet,
)

_ROWS = "row(s)"
_CORE = ("date", "amount", "balance", "account")
_TRADE = ("type", "isin", "name", "shares", "price")


class ImportProblems(ValueError):
    def __init__(self, lines: list[str]):
        super().__init__("\n".join(lines))
        self.lines = lines


def split_output(
    frame: pd.DataFrame, importer: ImporterRecord, accounts: dict[UUID, AccountRecord],
    skip_unmapped: bool = False,
) -> dict[UUID, list[EntryRecord]]:
    """Entries per account. `skip_unmapped` leaves out rows whose Account has no route, for a trial."""
    frame = normalize_column_names(frame).reset_index(drop=True)
    problems = _check_frame(frame, importer)
    if problems:
        raise ImportProblems(problems)
    if importer.routes is None and importer.account_uid is None:
        return {}  # a trial before an account is chosen

    parts, problems = _split(frame, importer, accounts, skip_unmapped)
    result: dict[UUID, list[EntryRecord]] = {}
    for uid, rows in parts.items():
        account = accounts[uid]
        try:
            result[uid] = _entries(account, rows)
        except WorkbookValidationError as error:
            problems.extend(str(error).splitlines())
    if problems:
        raise ImportProblems(problems)
    return result


def _repeated(frame: pd.DataFrame, names: tuple[str, ...]) -> list[str]:
    return [
        f"The output has more than one '{'ISIN' if name == 'isin' else name.title()}' column."
        for name in names if list(frame.columns).count(name) > 1
    ]


def _check_frame(frame: pd.DataFrame, importer: ImporterRecord) -> list[str]:
    problems = _repeated(frame, _CORE)
    if problems:
        return problems
    if "date" not in frame.columns:
        return ["The output has no 'Date' column."]
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    if not pd.api.types.is_datetime64_any_dtype(frame["date"]):
        # Mixed time zone offsets leave an object column of Timestamps.
        naive = frame["date"].map(lambda v: isinstance(v, pd.Timestamp) and v.tzinfo is None)
        aware = frame["date"].map(lambda v: isinstance(v, pd.Timestamp) and v.tzinfo is not None)
        bad = ~(naive | aware)
        if not bad.any():
            return ["'Date' has a time zone; use .dt.tz_localize(None)."]
    else:
        bad = frame["date"].isna()
    if bad.any():
        problems.append(f"'Date' is blank or not a date in {_ROWS} {excel_rows(frame.index[bad], 1)}")
    elif frame["date"].dt.tz is not None:
        problems.append("'Date' has a time zone; use .dt.tz_localize(None).")
    else:
        earlier = frame["date"] < frame["date"].shift()
        if earlier.any():
            i = int(earlier.idxmax())
            problems.append(f"Rows must be oldest first; row {i + 1} is earlier than row {i}.")
    present = [c for c in ("amount", "balance") if c in frame.columns]
    if not present:
        problems.append("The output needs an 'Amount' or a 'Balance' column.")
    else:
        numbers = frame[present].apply(pd.to_numeric, errors="coerce")
        empty = frame[present].isna().all(axis=1) & ~numbers.notna().any(axis=1)
        if empty.any():
            problems.append(
                f"Amount and Balance are both blank in {_ROWS} {excel_rows(frame.index[empty], 1)}"
            )
    if importer.routes is None and "account" in frame.columns:
        problems.append(
            "The output has an 'Account' column, but the importer sends rows to one account."
        )
    if importer.routes is not None and "account" not in frame.columns:
        problems.append("The output needs an 'Account' column; the importer routes rows by it.")
    return problems


def _text(value) -> str:
    if pd.isna(value):
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def _split(
    frame: pd.DataFrame, importer: ImporterRecord, accounts: dict[UUID, AccountRecord], skip_unmapped: bool
) -> tuple[dict[UUID, pd.DataFrame], list[str]]:
    problems: list[str] = []
    if importer.routes is None:
        targets = {importer.account_uid: frame}
    else:
        routes = {_text(key): uid for key, uid in importer.routes.items()}
        keys = frame["account"].map(_text)
        blank = keys == ""
        if blank.any():
            problems.append(f"Account is blank in {_ROWS} {excel_rows(frame.index[blank], 1)}")
        unknown = list(dict.fromkeys(keys[~keys.isin(routes) & ~blank]))
        if unknown and not skip_unmapped:
            shown = ", ".join(f"'{v}'" for v in unknown)
            problems.append(f"Account value(s) {shown} are not in the importer's routing table.")
        targets = {
            uid: frame[keys.map(routes) == uid].drop(columns="account")
            for uid in dict.fromkeys(routes.values())
        }
        targets = {uid: rows for uid, rows in targets.items() if not rows.empty}
    if any(uid not in accounts for uid in targets):
        problems.append("The importer sends rows to an account that no longer exists.")
    return {uid: rows for uid, rows in targets.items() if uid in accounts}, problems


def _entries(account: AccountRecord, rows: pd.DataFrame) -> list[EntryRecord]:
    investment = account.type == "Investment"
    if investment and (repeated := _repeated(rows, _TRADE)):
        raise WorkbookValidationError("\n".join(repeated))
    rows = rows.copy()
    rows["transaction_number"] = rows.groupby(rows["date"].dt.normalize()).cumcount() + 1.0
    if "balance" not in rows.columns:
        rows["balance"] = float("nan")
    rows = validate_sheet(
        rows,
        IMPORT_INVESTMENT_SCHEMA if investment else IMPORT_CASH_SCHEMA,
        account.account_id,
        where=_ROWS,
        offset=1,
        subject="Output for account",
    )
    if investment:
        rows = clean_trade_text(rows)
        _check_trades(rows, account.account_id, _ROWS, 1, "Output for account")
    return entries_from_rows(account.account_uid, rows, investment)
