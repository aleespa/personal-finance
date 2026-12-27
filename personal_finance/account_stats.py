"""Per-account facts for the Accounts tab table.

Balances in the account sheets are snapshots taken after each transaction, so
"increase" and "decrease" are differences between consecutive entries (a
transfer between two of your accounts shows on both). Changes and averages use
the daily balance series (``native_balances``), which carries the last entry
forward; ``calculate_balances`` must have run first. Amounts are in the account's own
currency; only ``balance_gbp`` and ``share_of_assets`` are converted to pounds.
"""
from datetime import date
from typing import Optional

import pandas as pd

from personal_finance.account import AccountList
from personal_finance.books.content import BlockRecord
from personal_finance.books.coverage import covered_through, gaps


def account_stats(
    accounts: AccountList,
    coverage: Optional[dict[str, list[BlockRecord]]] = None,
    end_date: Optional[date] = None,
) -> list[dict]:
    """One dict of facts per account, in workbook order.

    ``coverage`` maps account ids
    to their blocks; an active account is flagged when it has gaps or its
    covered-through date is before ``end_date`` (default: the last balance date).
    """
    coverage = coverage or {}
    mb = accounts.merged_balances
    end = mb.index.max()
    end_day = end_date or end.date()
    latest = mb.drop(columns="total").iloc[-1]
    assets = float(latest.clip(lower=0).sum())

    rows = []
    for acc in accounts.values():
        daily = accounts.native_balances[acc.account_id]
        pounds = float(latest[acc.account_id])
        entries = recorded_entries(acc.transactions)
        values = _with_investments(entries, acc.investments) if acc.investments is not None else entries
        rows.append(_stats(acc, entries, values, daily, pounds, end, end_day, assets, coverage.get(acc.account_id, [])))
    return rows


def coverage_flag(status: str, blocks: list[BlockRecord], end_day: date) -> Optional[str]:
    """What is wrong with an active account's coverage: "gaps", "behind" (it ends before
    ``end_day``), "gaps_behind" or None."""
    through = covered_through(blocks)
    if status != "Active" or through is None:
        return None
    return {(True, True): "gaps_behind", (True, False): "gaps", (False, True): "behind"}.get(
        (bool(gaps(blocks)), through < end_day)
    )


def recorded_entries(transactions: pd.DataFrame) -> pd.DataFrame:
    """Recorded balances in order (within a day, by transaction number).

    Columns: ``date``, ``transaction_number``, ``balance``, the entry details
    (``_DETAIL_FIELDS``, NaN where the frame has none) and ``change`` (the
    difference from the previous entry; blank for the first, which is the
    opening balance rather than a flow).
    """
    t = transactions.assign(date=pd.to_datetime(transactions["date"]))
    t = t.sort_values(["date", "transaction_number"], kind="stable", na_position="first")
    t = t.reindex(columns=["date", "transaction_number", "balance", *_DETAIL_FIELDS])
    t = t.reset_index(drop=True)
    return t.assign(change=t["balance"].diff())


def _with_investments(entries: pd.DataFrame, investments: pd.DataFrame) -> pd.DataFrame:
    """An Investment account's values as its daily balance has them: one per day with entries,
    the cash after that day's last entry plus the cost basis of its shares at the end of the day.

    Within a day the cash and the shares move together (a deposit then a buy), so values are
    per day: a buy is no change, and no value the account never held at a day's end appears.
    """
    invested = (
        investments.assign(date=pd.to_datetime(investments["date"]).dt.normalize())
        .groupby("date")["balance"].last()
    )
    last = entries.assign(day=entries["date"].dt.normalize()).groupby("day", sort=True).tail(1)
    days = pd.DatetimeIndex(last["day"])
    at = invested.reindex(invested.index.union(days)).ffill().fillna(0.0).reindex(days)
    balance = last["balance"].to_numpy() + at.to_numpy()
    values = last.drop(columns="day").assign(balance=balance).reset_index(drop=True)
    return values.assign(change=values["balance"].diff())


def _stats(
    acc, entries: pd.DataFrame, values: pd.DataFrame, daily: pd.Series,
    pounds: float, end, end_day: date, assets: float, blocks: list[BlockRecord],
) -> dict:
    """`entries` are the recorded entries; `values` the balances the lowest/highest and largest
    increase/decrease are read from (the entries, or an Investment account's daily values)."""
    balance = float(daily.iloc[-1])
    first = entries["date"].min() if len(entries) else None
    last = entries["date"].max() if len(entries) else None
    closed = acc.closed_date

    found = gaps(blocks)

    steps = values["change"]
    lowest = values.loc[values["balance"].idxmin()] if len(values) else None
    highest = values.loc[values["balance"].idxmax()] if len(values) else None
    up = steps.idxmax() if steps.notna().any() else None
    down = steps.idxmin() if steps.notna().any() else None

    active_months = max(1.0, (last - first).days / 30.44) if first is not None else None
    lifetime_end = closed if closed is not None else end

    def value_at(when) -> float:
        before = daily.loc[:when]
        return float(before.iloc[-1]) if len(before) else 0.0

    year = daily.loc[end - pd.Timedelta(days=364):]
    return {
        "id": acc.account_id,
        "bank": acc.bank if isinstance(acc.bank, str) and acc.bank else None,
        "type": acc.type,
        "currency": acc.currency,
        "status": acc.status,
        "account_number": _last4(acc.account_number),
        "balance": balance,
        "balance_currency": acc.balance_currency,
        # None when there is no exchange rate for the currency.
        "balance_gbp": None if pd.isna(pounds) else pounds,
        "share_of_assets": pounds / assets if pounds > 0 and assets > 0 else None,
        "change_1m": balance - value_at(end - pd.DateOffset(months=1)),
        "change_12m": balance - value_at(end - pd.DateOffset(years=1)),
        "change_ytd": balance - value_at(pd.Timestamp(year=end.year - 1, month=12, day=31)),
        "average_12m": float(year.mean()),
        "lowest": _point(lowest),
        "highest": _point(highest),
        "largest_increase": _step(values, steps, up),
        "largest_decrease": _step(values, steps, down),
        "first_entry": _date(first),
        "last_entry": _date(last),
        "closed_date": _date(closed),
        "age_years": (lifetime_end - first).days / 365.25 if first is not None else None,
        "entries": len(entries),
        "entries_per_month": len(entries) / active_months if active_months else None,
        "covered_through": covered_through(blocks),
        "gaps": len(found),
        "gap_days": sum(g.days for g in found),
        "flag": coverage_flag(acc.status, blocks, end_day),
        # Weekly balances over the last year, for the sparkline.
        "trend": [round(float(v), 2) for v in year.resample("W").last()],
    }


def _point(row) -> Optional[dict]:
    if row is None:
        return None
    return {"value": float(row["balance"]), "date": _date(row["date"])}


def _step(entries: pd.DataFrame, steps: pd.Series, index) -> Optional[dict]:
    if index is None:
        return None
    return {"value": float(steps[index]), "date": _date(entries.loc[index, "date"])}


def _date(value) -> Optional[date]:
    return None if value is None or pd.isna(value) else pd.Timestamp(value).date()


def _last4(number) -> Optional[str]:
    """Last four digits of an account number; Excel may have read it as a float."""
    if number is None or (isinstance(number, float) and pd.isna(number)):
        return None
    if isinstance(number, float) and number.is_integer():
        number = int(number)
    digits = "".join(ch for ch in str(number) if ch.isdigit())
    return digits[-4:] or None


# Columns of the entries table: (field, header, kind). The frontend formats by
# kind: "date", "text", "number", "money" or "signed_money".
_ACCOUNT_COLUMNS = [
    ("date", "Date", "date"),
    ("transaction_number", "Transaction", "number"),
    ("description", "Description", "text"),
    ("amount", "Amount", "signed_money"),
    ("balance", "Balance", "money"),
    ("change", "Change", "signed_money"),
    ("reference", "Reference", "text"),
    ("trade_type", "Type", "text"),
    ("isin", "ISIN", "text"),
    ("name", "Name", "text"),
    ("shares", "Shares", "number"),
    ("price", "Price", "money"),
]
# Always shown; the other columns only when the account has a value in them.
_ALWAYS_SHOWN = {"date", "balance", "change"}
_DETAIL_FIELDS = [f for f, _, _ in _ACCOUNT_COLUMNS
                  if f not in _ALWAYS_SHOWN and f != "transaction_number"]


def account_entries(accounts: AccountList, account_id: str) -> dict:
    """The account's entries, newest first, as ``{"columns": [...], "rows": [...]}``.

    Every account lists its recorded balances (an Investment account's cash) with the change
    from the previous entry, and the entry details it has (description, amount, reference,
    trade); a column with no value for the account is left out.
    """
    frame = recorded_entries(accounts[account_id].transactions)
    columns = [c for c in _ACCOUNT_COLUMNS if c[0] in _ALWAYS_SHOWN or frame[c[0]].notna().any()]

    frame = frame.iloc[::-1]  # newest first, keeping same-day order reversed too
    rows = [
        {field: _cell(row[field], kind) for field, _, kind in columns}
        for row in frame.to_dict("records")
    ]
    return {
        "columns": [{"field": f, "header": h, "kind": k} for f, h, k in columns],
        "rows": rows,
        "currency": accounts[account_id].balance_currency,
    }


def _cell(value, kind: str):
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return None
    if kind == "date":
        return pd.Timestamp(value).date().isoformat()
    if kind == "text":
        return str(value)
    return float(value)
