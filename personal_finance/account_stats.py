"""Per-account facts for the Accounts tab table.

Balances in the account sheets are snapshots taken after each transaction, so
"increase" and "decrease" are differences between consecutive entries (a
transfer between two of your accounts shows on both). Changes and averages use
the daily balance series (``merged_balances``), which carries the last entry
forward; ``calculate_balances`` must have run first.
"""
from datetime import date
from typing import Optional

import pandas as pd

from personal_finance.account import AccountList

HOLDINGS = "Holdings"

# An active account with no entry for longer than this is flagged as stale:
# its "current" balance is just its last recorded one carried forward.
STALE_AFTER_DAYS = 60


def account_stats(
    accounts: AccountList,
    holdings: Optional[pd.DataFrame] = None,
    today: Optional[date] = None,
) -> list[dict]:
    """One dict of facts per account, in workbook order.

    ``holdings`` is the validated Holdings sheet (``create_holdings``); its
    trades are the Holdings account's entries. ``today`` decides staleness.
    """
    today = pd.Timestamp(today or date.today()).normalize()
    mb = accounts.merged_balances
    end = mb.index.max()
    latest = mb.drop(columns="total").iloc[-1]
    assets = float(latest.clip(lower=0).sum())

    rows = []
    for acc in accounts.values():
        daily = mb[acc.account_id]
        if acc.account_id == HOLDINGS:
            entries = _holdings_entries(holdings, daily)
        else:
            entries = recorded_entries(acc.transactions)
        rows.append(_stats(acc, entries, daily, end, today, assets))
    return rows


def recorded_entries(transactions: pd.DataFrame) -> pd.DataFrame:
    """Recorded balances in order (within a day, by transaction number).

    Columns: ``date``, ``transaction_number``, ``balance`` and ``change`` (the
    difference from the previous entry; blank for the first, which is the
    opening balance rather than a flow).
    """
    t = transactions.assign(date=pd.to_datetime(transactions["date"]))
    t = t.sort_values(["date", "transaction_number"], kind="stable", na_position="first")
    t = t[["date", "transaction_number", "balance"]].reset_index(drop=True)
    return t.assign(change=t["balance"].diff())


def _holdings_entries(holdings: Optional[pd.DataFrame], daily: pd.Series) -> pd.DataFrame:
    """One entry per trade, with the invested amount at the end of that day."""
    if holdings is None or holdings.empty:
        return pd.DataFrame({
            "date": pd.Series(dtype="datetime64[ns]"),
            "balance": pd.Series(dtype=float),
            "change": pd.Series(dtype=float),
        })
    dates = pd.to_datetime(holdings["date"]).sort_values().reset_index(drop=True)
    balance = pd.Series(daily.reindex(dates).to_numpy())
    return pd.DataFrame({"date": dates, "balance": balance, "change": balance.diff()})


def _stats(acc, entries: pd.DataFrame, daily: pd.Series, end, today, assets: float) -> dict:
    is_holdings = acc.account_id == HOLDINGS
    balance = float(daily.iloc[-1])
    first = entries["date"].min() if len(entries) else None
    last = entries["date"].max() if len(entries) else None
    closed = acc.closed_date

    days_since_update = None if is_holdings or last is None else int((today - last).days)
    stale = (
        acc.status == "Active"
        and days_since_update is not None
        and days_since_update > STALE_AFTER_DAYS
    )

    steps = entries["change"]
    recent = steps[entries["date"] > end - pd.Timedelta(days=365)]
    lowest = entries.loc[entries["balance"].idxmin()] if len(entries) else None
    highest = entries.loc[entries["balance"].idxmax()] if len(entries) else None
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
        "share_of_assets": balance / assets if balance > 0 and assets > 0 else None,
        "change_1m": balance - value_at(end - pd.DateOffset(months=1)),
        "change_12m": balance - value_at(end - pd.DateOffset(years=1)),
        "change_ytd": balance - value_at(pd.Timestamp(year=end.year - 1, month=12, day=31)),
        "average_12m": float(year.mean()),
        # Sum of rises / falls between entries over the last year.
        "inflow_12m": float(recent[recent > 0].sum()),
        "outflow_12m": float(recent[recent < 0].sum()),
        "lowest": _point(lowest),
        "highest": _point(highest),
        "largest_increase": _step(entries, steps, up),
        "largest_decrease": _step(entries, steps, down),
        "first_entry": _date(first),
        "last_entry": _date(last),
        "closed_date": _date(closed),
        "age_years": (lifetime_end - first).days / 365.25 if first is not None else None,
        "entries": len(entries),
        "entries_per_month": len(entries) / active_months if active_months else None,
        "days_since_update": days_since_update,
        "stale": stale,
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
    ("balance", "Balance", "money"),
    ("change", "Change", "signed_money"),
]
_HOLDINGS_COLUMNS = [
    ("date", "Date", "date"),
    ("full_name", "Holding", "text"),
    ("transaction_type", "Type", "text"),
    ("shares", "Shares", "number"),
    ("price", "Price", "money"),
    ("amount", "Amount", "money"),
]


def account_entries(
    accounts: AccountList, account_id: str, holdings: Optional[pd.DataFrame] = None
) -> dict:
    """The account's entries, newest first, as ``{"columns": [...], "rows": [...]}``.

    Bank accounts list their recorded balances with the change from the
    previous entry; Holdings lists the trades from the Holdings sheet.
    """
    if account_id == HOLDINGS:
        frame = holdings if holdings is not None else pd.DataFrame(columns=["date"])
        columns = [c for c in _HOLDINGS_COLUMNS if c[0] in frame.columns]
        frame = frame.assign(date=pd.to_datetime(frame["date"]))
    else:
        columns = _ACCOUNT_COLUMNS
        frame = recorded_entries(accounts[account_id].transactions)

    frame = frame.iloc[::-1]  # newest first, keeping same-day order reversed too
    rows = [
        {field: _cell(row[field], kind) for field, _, kind in columns}
        for _, row in frame.iterrows()
    ]
    return {
        "columns": [{"field": f, "header": h, "kind": k} for f, h, k in columns],
        "rows": rows,
    }


def _cell(value, kind: str):
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return None
    if kind == "date":
        return pd.Timestamp(value).date().isoformat()
    if kind == "text":
        return str(value)
    return float(value)
