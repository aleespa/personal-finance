"""Pure entry and ticker edits: each returns a Change computed from a Book's open rows.

An entry the user did not touch keeps its row: it is neither closed nor added again.
"""
import math
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from uuid import UUID

from personal_finance.books import coverage
from personal_finance.books.content import BlockRecord, BookContent, EntryRecord, TradeDetails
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
    covered_from: date | None = None, covered_to: date | None = None,
) -> Change:
    account = next((a for _, a in rows.accounts if a.account_uid == account_uid), None)
    if account is None:
        raise EditInvalid([(("path", "account_uid"), "Unknown account.")])
    stored = {i: e for i, e in rows.entries if e.account_uid == account_uid}
    old = [stored.get(item.id) for item in items]
    same = [o is not None and _unchanged(o, item) for o, item in zip(old, items)]
    problems = _validate(items, old, same, stored, account.type, account.closed_date)
    new_blocks, close_blocks, block_problems = _plan_coverage(
        rows, account_uid, items, same,
        {loc[2] for loc, _ in problems if len(loc) > 3 and loc[3] == "date"}, covered_from, covered_to,
    )
    problems += block_problems
    if problems:
        raise EditInvalid(problems)

    descriptions = [_text(item.description) for item in items]
    trades = [_trade(item.trade) for item in items]

    def stored_order(row_id: int):
        n = stored[row_id].transaction_number
        return (n is None, n or 0.0, row_id)

    # Numbers only matter within one date. A date whose rows are all untouched and listed in their
    # stored order is left alone; any other date is numbered, keeping every number that can stay.
    assigned: dict[int, float] = {}
    untouched: set[int] = set()
    start = 0
    while start < len(items):
        end = start
        while end < len(items) and items[end].date == items[start].date:
            end += 1
        run = list(range(start, end))
        start = end
        ids = [items[k].id for k in run]
        if all(same[k] for k in run) and ids == sorted(ids, key=stored_order):
            untouched.update(run)
            continue
        numbers = number_entries([old[k].transaction_number if old[k] else None for k in run])
        for k, n in zip(run, numbers):
            assigned[k] = n
            if same[k] and n == old[k].transaction_number:
                untouched.add(k)

    add: list[EntryRecord] = []
    close: list[int] = []
    counts = {"added": 0, "changed": 0}
    for k, item in enumerate(items):
        if k in untouched:
            continue
        o = old[k]
        previous = items[k - 1].balance if k else 0.0
        raw = dict(o.raw) if o else {}
        if o is not None and "description" in raw and descriptions[k] != _text(o.description):
            raw["description"] = descriptions[k]
        t = trades[k]
        if o is not None and t is not None and "type" in raw:
            raw.update(type=t.type, isin=t.isin, name=t.name, shares=abs(t.shares),
                       price=t.price, amount=abs(t.amount))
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
    if not parts and not new_blocks:
        raise EditInvalid(NOTHING)

    have = {isin for _, isin, _ in rows.tickers}
    tickers = {}
    for isin, yf_name in new_tickers.items():
        isin, yf_name = isin.strip().upper(), _text(yf_name)
        if yf_name is not None and isin and isin not in have:
            tickers[isin] = yf_name
    if new_blocks:
        parts.append(f"covered to {new_blocks[0].end:%d %b %Y} (+1 block)")
    summary = f"Edited {account.account_id}: {', '.join(parts)}"
    return Change(
        ENTRY_KIND, summary,
        BookContent([], add, tickers, new_blocks), Closures(entries=close + deleted, blocks=close_blocks),
    )


def _plan_coverage(
    rows: BookRows, account_uid: UUID, items: list[EntryInput], same: list[bool], dated: set[int],
    covered_from: date | None, covered_to: date | None,
) -> tuple[list[BlockRecord], list[int], Problems]:
    """The block this edit adds (if any), the rows it closes, and coverage problems."""
    blocks = coverage.account_blocks((b for _, b in rows.blocks), account_uid)
    through = coverage.covered_through(blocks)
    days = [item.date.date() for item in items]
    latest = max(days, default=None)
    problems: Problems = []
    if covered_to is not None and latest is not None and covered_to < latest:
        problems.append((("body", "covered_to"), f"Covered to can't be before the latest entry ({latest:%d/%m/%Y})."))
    extend = (through is None and bool(days or covered_from or covered_to)) or (
        through is not None and ((latest is not None and latest > through) or (covered_to is not None and covered_to > through))
    )
    add: list[BlockRecord] = []
    close: list[int] = []
    if extend and not problems:
        start = through + timedelta(days=1) if through is not None else (covered_from or min(days, default=covered_to))
        end = covered_to or latest or start
        if start is None or end < start:
            problems.append((("body", "covered_to"), "Covered to can't be before the coverage start."))
        else:
            add, close = coverage.place_block(rows, account_uid, start, end)
    if not problems:
        all_blocks = [b for i, b in rows.blocks if i not in set(close) and b.account_uid == account_uid] + add
        first = coverage.first_covered(all_blocks)
        for i, (item, day) in enumerate(zip(items, days)):
            if same[i] or i in dated or coverage.covered(all_blocks, day):
                continue
            where = ("body", "entries", i, "date")
            if first is None or day < first:
                shown = f" ({first:%d/%m/%Y})" if first else ""
                problems.append((where, f"Before this account's coverage starts{shown}. Declare coverage first."))
            else:
                problems.append((where, "Outside this account's coverage. Declare coverage first."))
    return add, close, problems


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


def _normal(trade: TradeInput | None) -> TradeInput | None:
    if trade is None:
        return None
    return replace(trade, isin=trade.isin.strip().upper(), name=trade.name.strip())


def _display(trade: TradeDetails | None) -> TradeInput | None:
    """A stored trade as the user sees and resends it, normalised."""
    if trade is None:
        return None
    return TradeInput(trade.isin.strip().upper(), trade.name.strip(), trade.type,
                      abs(trade.shares), trade.price, trade.amount)


def _unchanged(old: EntryRecord, item: EntryInput) -> bool:
    return (
        old.date == item.date and old.balance == item.balance
        and _text(old.description) == _text(item.description)
        and _display(old.trade) == _normal(item.trade)
    )


def _finite(value) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(value)


def _validate(
    items: list[EntryInput], old: list[EntryRecord | None], same: list[bool],
    stored: dict[int, EntryRecord], account_type: str, closed_date,
) -> Problems:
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
        if item.trade is not None and account_type != "Investment":
            problems += _trade_problems(where + ("trade",), item.trade, account_type)
            continue
        if same[i]:
            continue  # stored values are only checked once the user changes them
        if not _finite(item.balance):
            problems.append((where + ("balance",), "Balance must be a number."))
        if item.trade is not None:
            old_trade = old[i] is not None and _display(old[i].trade) == _normal(item.trade)
            if not old_trade:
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
