"""Pure entry and ticker edits: each returns a Change computed from a Book's open rows.

An entry the user did not touch keeps its row: it is neither closed nor added again.
"""
import math
from dataclasses import dataclass, replace
from datetime import datetime
from uuid import UUID

from personal_finance.books.content import BookContent, EntryRecord, TradeDetails
from personal_finance.books.editing import Change, EditInvalid
from personal_finance.books.repository import BookRows, Closures

ENTRY_KIND = "manual edit"
TICKER_KIND = "ticker change"
NOTHING = [(("body",), "Nothing to save.")]


@dataclass(frozen=True)
class TradeInput:
    isin: str
    name: str
    type: str  # "Buy" or "Sell"
    shares: float  # entered positive
    price: float
    amount: float


@dataclass(frozen=True)
class EntryInput:
    id: int | None
    date: datetime
    balance: float
    description: str | None
    trade: TradeInput | None


Problems = list[tuple[tuple[str | int, ...], str]]


def number_entries(existing: list[float | None]) -> list[float]:
    """Transaction numbers keeping as many existing ones as possible, the rest placed between neighbours."""
    candidates = [i for i, n in enumerate(existing) if n is not None]
    # longest[k]: length of the longest strictly increasing run starting at candidates[k]
    longest = [1] * len(candidates)
    for k in range(len(candidates) - 1, -1, -1):
        for m in range(k + 1, len(candidates)):
            if existing[candidates[m]] > existing[candidates[k]]:
                longest[k] = max(longest[k], 1 + longest[m])
    kept: list[int] = []
    need = max(longest, default=0)
    last = None
    for k, i in enumerate(candidates):  # earliest index at each step
        if longest[k] == need and (last is None or existing[i] > existing[last]):
            kept.append(i)
            last, need = i, need - 1
    result: list[float | None] = [None] * len(existing)
    for i in kept:
        result[i] = float(existing[i])
    bounds = [-1] + kept + [len(existing)]
    for lo_i, hi_i in zip(bounds, bounds[1:]):
        k = hi_i - lo_i - 1
        if k == 0:
            continue
        lo = result[lo_i] if lo_i >= 0 else None
        hi = result[hi_i] if hi_i < len(existing) else None
        for j in range(1, k + 1):
            if lo is None and hi is None:
                value = float(j)
            elif hi is None:
                value = lo + j
            elif lo is None:
                value = hi - k + j - 1
            else:
                value = lo + (hi - lo) * j / (k + 1)
            result[lo_i + j] = value
    return result


def set_entries(
    rows: BookRows, account_uid: UUID, items: list[EntryInput], new_tickers: dict[str, str | None],
) -> Change:
    account = next((a for _, a in rows.accounts if a.account_uid == account_uid), None)
    if account is None:
        raise EditInvalid([(("path", "account_uid"), "Unknown account.")])
    stored = {i: e for i, e in rows.entries if e.account_uid == account_uid}
    problems = _validate(items, stored, account.type, account.closed_date)
    if problems:
        raise EditInvalid(problems)

    descriptions = [_text(item.description) for item in items]
    trades = [_trade(item.trade) for item in items]
    old = [stored.get(item.id) for item in items]
    same = [
        o is not None and o.date == item.date and o.balance == item.balance
        and o.description == d and o.trade == t
        for item, o, d, t in zip(items, old, descriptions, trades)
    ]
    # Unchanged rows without a number stay unnumbered, so they are left out of the numbering.
    numbered = [k for k, o in enumerate(old) if not (same[k] and o.transaction_number is None)]
    assigned = dict(zip(numbered, number_entries([old[k].transaction_number if old[k] else None for k in numbered])))

    add: list[EntryRecord] = []
    close: list[int] = []
    counts = {"added": 0, "changed": 0}
    for k, item in enumerate(items):
        o = old[k]
        if o is not None and same[k] and assigned.get(k, o.transaction_number) == o.transaction_number:
            continue
        previous = items[k - 1].balance if k else 0.0
        raw = dict(o.raw) if o else {}
        if o is not None and "description" in raw and descriptions[k] != o.description:
            raw["description"] = descriptions[k]
        add.append(EntryRecord(
            account_uid=account_uid, date=item.date, balance=item.balance,
            transaction_number=assigned[k], description=descriptions[k], amount=item.balance - previous,
            external_id=o.external_id if o else None, raw=raw, trade=trades[k],
        ))
        if o is None:
            counts["added"] += 1
        else:
            counts["changed"] += 1
            close.append(item.id)
    kept_ids = {item.id for item in items if item.id is not None}
    deleted = [i for i in stored if i not in kept_ids]
    parts = [f"{n} {word}" for n, word in [(counts["added"], "added"), (counts["changed"], "changed"), (len(deleted), "deleted")] if n]
    if not parts:
        raise EditInvalid(NOTHING)

    have = {isin for _, isin, _ in rows.tickers}
    tickers = {}
    for isin, yf_name in new_tickers.items():
        isin, yf_name = isin.strip().upper(), _text(yf_name)
        if yf_name is not None and isin and isin not in have:
            tickers[isin] = yf_name
    return Change(
        ENTRY_KIND, f"Edited {account.account_id}: {', '.join(parts)}",
        BookContent([], add, tickers), Closures(entries=close + deleted),
    )


def set_tickers(rows: BookRows, tickers: dict[str, str | None]) -> Change:
    current = {isin: (i, yf) for i, isin, yf in rows.tickers}
    wanted: dict[str, str | None] = {isin.strip().upper(): _text(yf) for isin, yf in tickers.items()}
    close: list[int] = []
    add: dict[str, str] = {}
    changed = 0
    for isin, yf in wanted.items():
        have = current.get(isin)
        if (have[1] if have else None) == yf:
            continue
        changed += 1
        if have:
            close.append(have[0])
        if yf is not None:
            add[isin] = yf
    if not changed:
        raise EditInvalid(NOTHING)
    return Change(TICKER_KIND, f"Edited tickers: {changed} changed", BookContent([], [], add), Closures(tickers=close))


def _text(value: str | None) -> str | None:
    value = (value or "").strip()
    return value or None


def _trade(trade: TradeInput | None) -> TradeDetails | None:
    if trade is None:
        return None
    shares = -trade.shares if trade.type == "Sell" else trade.shares
    return TradeDetails(trade.isin.strip().upper(), trade.name.strip(), trade.type, shares, trade.price, trade.amount)


def _finite(value) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(value)


def _validate(items: list[EntryInput], stored: dict[int, EntryRecord], account_type: str, closed_date) -> Problems:
    problems: Problems = []
    seen: set[int] = set()
    latest = None
    for i, item in enumerate(items):
        where = ("body", "entries", i)
        if latest is not None and item.date < latest:
            problems.append((where + ("date",), "Entries must be in date order."))
        latest = item.date if latest is None else max(latest, item.date)
        if closed_date is not None and item.date.date() > closed_date:
            problems.append((where + ("date",), f"Entry is after the closed date ({closed_date:%d/%m/%Y})."))
        if item.id is not None:
            if item.id not in stored:
                problems.append((where + ("id",), "Unknown entry"))
            elif item.id in seen:
                problems.append((where + ("id",), "Duplicate entry"))
            seen.add(item.id)
        if not _finite(item.balance):
            problems.append((where + ("balance",), "Balance must be a number."))
        if item.trade is not None:
            problems += _trade_problems(where + ("trade",), item.trade, account_type)
    return problems


def _trade_problems(where: tuple[str | int, ...], trade: TradeInput, account_type: str) -> Problems:
    if account_type != "Investment":
        return [(where, "Trades are only allowed on Investment accounts.")]
    problems: Problems = []
    if not trade.isin.strip():
        problems.append((where + ("isin",), "ISIN is required."))
    if not trade.name.strip():
        problems.append((where + ("name",), "Name is required."))
    if trade.type not in ("Buy", "Sell"):
        problems.append((where + ("type",), "Type must be Buy or Sell."))
    if not _finite(trade.shares) or trade.shares <= 0:
        problems.append((where + ("shares",), "Shares must be more than 0."))
    if not _finite(trade.price) or trade.price < 0:
        problems.append((where + ("price",), "Price must be 0 or more."))
    if not _finite(trade.amount) or trade.amount < 0:
        problems.append((where + ("amount",), "Amount must be 0 or more."))
    return problems
