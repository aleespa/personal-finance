"""Plan an import: replace a date range of each account's entries and place its coverage."""
import math
from dataclasses import dataclass, replace
from datetime import date, timedelta
from uuid import UUID

from personal_finance.books import coverage
from personal_finance.books.content import BookContent, EntryRecord, ImporterRecord
from personal_finance.books.edit_coverage import entries_text, overlap_message
from personal_finance.books.editing import Change
from personal_finance.books.seed import _explicit_amount
from personal_finance.books.repository import BookRows, Closures

KIND = "import"
TOLERANCE = 0.005


@dataclass(frozen=True)
class AccountPlan:
    account_uid: UUID
    account_id: str
    entries: list[EntryRecord]
    replaced: int
    overlap_message: str | None
    opening_balance: float | None
    needs_opening_balance: bool
    closing_balance: float
    next_entry_balance: float | None


@dataclass(frozen=True)
class ImportPlan:
    start: date
    end: date
    accounts: list[AccountPlan]
    missing_tickers: list[str]
    errors: list[str]
    overlaps: bool
    change: Change | None


def _rows_text(numbers: list[int]) -> str:
    return "the account's row(s) " + ", ".join(str(n) for n in numbers)


def _fill_from(entries: list[EntryRecord], previous: float | None) -> list[EntryRecord]:
    """Balance-only rows get the change from the previous balance, the first from the opening balance."""
    result = []
    for e in entries:
        balance = _balance(e)
        if balance is not None and _explicit_amount(e.raw) is None and e.trade is None:
            e = replace(e, amount=balance if previous is None else balance - previous)
        if balance is not None:
            previous = balance
        result.append(e)
    return result


def _balance(entry: EntryRecord) -> float | None:
    return None if entry.balance is None or math.isnan(entry.balance) else entry.balance


def plan_import(
    rows: BookRows, importer: ImporterRecord, parsed: dict[UUID, list[EntryRecord]],
    file_name: str, start: date | None, end: date | None,
    opening_balances: dict[UUID, float], tickers: dict[str, str],
) -> ImportPlan:
    days = [e.date.date() for entries in parsed.values() for e in entries]
    first = start or (min(days) if days else date.today())
    last = end or (max(days) if days else first)
    accounts = {a.account_uid: a for _, a in rows.accounts}
    errors: list[str] = []
    plans: list[AccountPlan] = []
    add_entries: list[EntryRecord] = []
    add_blocks = []
    close_entries: list[int] = []
    close_all_blocks: list[int] = []
    summary_parts: list[str] = []

    for uid, entries in parsed.items():
        account = accounts[uid]
        name = account.account_id
        outside = [n for n, e in enumerate(entries, 1) if not first <= e.date.date() <= last]
        if outside:
            errors.append(f"{name}: {_rows_text(outside)} are outside {first:%d/%m/%Y}–{last:%d/%m/%Y}.")
        if account.closed_date is not None:
            late = [n for n, e in enumerate(entries, 1) if e.date.date() > account.closed_date]
            if late:
                errors.append(
                    f"{name}: {_rows_text(late)} are after the account's closed date"
                    f" ({account.closed_date:%d/%m/%Y})."
                )

        existing = sorted(
            ((e.date, e.transaction_number or 0.0, i, e) for i, e in rows.entries if e.account_uid == uid),
            key=lambda t: t[:3],
        )
        blocks = coverage.account_blocks((b for _, b in rows.blocks), uid)
        opening: float | None = None
        needs_opening = False
        given = [_balance(e) for e in entries]
        amounts = [e.amount for e in entries]
        blank = [n for n, b in enumerate(given, 1) if b is None]
        if blank and len(blank) < len(given):
            errors.append(f"{name}: Balance is blank in {_rows_text(blank)}.")
            balances = [float("nan") if b is None else b for b in given]
        elif not blank:
            balances = given
            if all(a is not None for a in amounts):
                broken = [
                    n for n in range(1, len(entries))
                    if abs(given[n] - (given[n - 1] + amounts[n])) > TOLERANCE
                ]
                if broken:
                    errors.append(
                        f"{name}: the balance in {_rows_text([n + 1 for n in broken])}"
                        " doesn't follow from the previous balance and the amount."
                    )
        else:
            day = first - timedelta(days=1)
            if uid in opening_balances:
                opening = opening_balances[uid]
            elif coverage.covered(blocks, day):
                before = [e for d, _, _, e in existing if d.date() <= day]
                opening = before[-1].balance if before else 0.0
            else:
                needs_opening = True
                errors.append(f"{name}: enter the balance at the end of {day:%d/%m/%Y}.")
            running = opening if opening is not None else 0.0
            balances = []
            for e in entries:
                running += e.amount or 0.0
                balances.append(running)
        filled = [replace(e, balance=b) for e, b in zip(entries, balances)]
        previous = opening
        if previous is None and uid in opening_balances:
            previous = opening_balances[uid]
        if previous is None:
            day = first - timedelta(days=1)
            if coverage.covered(blocks, day):
                before = [e for d, _, _, e in existing if d.date() <= day]
                previous = before[-1].balance if before else 0.0
        filled = _fill_from(filled, previous)

        add, close_blocks = coverage.place_block(rows, uid, first, last)
        replaced_ids = [i for i, e in rows.entries if e.account_uid == uid and first <= e.date.date() <= last]
        overlapped = [b for i, b in rows.blocks if i in set(close_blocks)]
        message = (
            overlap_message(account, first, last, overlapped, len(replaced_ids))
            if close_blocks or replaced_ids else None
        )
        after = [e for d, _, _, e in existing if d.date() > last]
        next_balance = after[0].balance if after else None
        closing = balances[-1] if balances else (opening or 0.0)
        plans.append(AccountPlan(uid, name, filled, len(replaced_ids), message, opening, needs_opening,
                                 closing, next_balance))
        add_entries += filled
        add_blocks += add
        close_entries += replaced_ids
        close_all_blocks += close_blocks
        n = len(filled)
        part = f"{name} {entries_text(n)}"
        if replaced_ids:
            part += f" ({len(replaced_ids)} replaced)"
        summary_parts.append(part)

    known = {isin for _, isin, _ in rows.tickers}
    traded = {e.trade.isin for e in add_entries if e.trade is not None}
    given_tickers = {k: v.strip() for k, v in tickers.items() if k in traded and k not in known and v and v.strip()}
    missing = sorted(i for i in traded if i not in known and i not in given_tickers)
    overlaps = any(p.overlap_message is not None for p in plans)
    change = None
    if not errors:
        summary = (
            f"Import {importer.name}: {', '.join(summary_parts)}, {first:%d %b}–{last:%d %b %Y}"
        )
        change = Change(KIND, summary, BookContent([], add_entries, given_tickers, add_blocks), Closures(entries=close_entries, blocks=close_all_blocks))
    return ImportPlan(first, last, plans, missing, errors, overlaps, change)
