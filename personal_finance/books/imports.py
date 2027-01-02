"""Plan an import: replace a date range of each account's entries and place its coverage."""
import math
from dataclasses import dataclass, replace
from datetime import date, timedelta
from uuid import UUID, uuid4

import pandas as pd

from personal_finance.books import coverage
from personal_finance.books.content import AccountRecord, BookContent, EntryRecord, ImporterRecord
from personal_finance.books.edit_coverage import entries_text, overlap_message
from personal_finance.books.editing import Change
from personal_finance.books.import_rows import ImportProblems, split_output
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


def balance_problems(name: str, entries: list[EntryRecord]) -> list[str]:
    """Problems with the balances an importer gave: blank on some rows, or not following the amounts."""
    given = [_balance(e) for e in entries]
    amounts = [e.amount for e in entries]
    blank = [n for n, b in enumerate(given, 1) if b is None]
    if blank:
        return [f"{name}: Balance is blank in {_rows_text(blank)}."] if len(blank) < len(given) else []
    if any(a is None for a in amounts):
        return []
    broken = [
        n + 1 for n in range(1, len(entries)) if abs(given[n] - (given[n - 1] + amounts[n])) > TOLERANCE
    ]
    if not broken:
        return []
    return [
        f"{name}: the balance in {_rows_text(broken)} doesn't follow from the previous balance and the amount."
    ]


def output_problems(
    frame: pd.DataFrame, account_uid: UUID | None, routes: dict[str, UUID] | None,
    accounts: dict[UUID, AccountRecord],
) -> list[str]:
    """What an import would refuse about a script's output, whatever the dates and the Book's entries.

    Rows without a route are left out. Without an account, only the checks that don't need one run.
    """
    trial = ImporterRecord(uuid4(), "", "", account_uid, routes)
    try:
        parsed = split_output(frame, trial, accounts, skip_unmapped=True)
    except ImportProblems as error:
        return error.lines
    if frame.empty:
        return ["The importer returned no rows."]
    return [
        problem for uid, entries in parsed.items()
        for problem in balance_problems(accounts[uid].account_id, entries)
    ]


def plan_import(
    rows: BookRows, importer: ImporterRecord, parsed: dict[UUID, list[EntryRecord]],
    file_name: str, start: date | None, end: date | None,
    opening_balances: dict[UUID, float], tickers: dict[str, str],
) -> ImportPlan:
    days = [e.date.date() for entries in parsed.values() for e in entries]
    first = start or (min(days) if days else date.today())
    last = end or (max(days) if days else first)
    day_before = first - timedelta(days=1)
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
        # The balance before the import: the one given, else the last one known from coverage.
        previous = opening_balances.get(uid)
        if previous is None and coverage.covered(blocks, day_before):
            previous = next((e.balance for d, _, _, e in reversed(existing) if d.date() <= day_before), 0.0)
        opening: float | None = None
        needs_opening = False
        given = [_balance(e) for e in entries]
        errors += balance_problems(name, entries)
        if not entries or any(b is not None for b in given):
            balances = [float("nan") if b is None else b for b in given]
        else:
            opening, needs_opening = previous, previous is None
            if needs_opening:
                errors.append(f"{name}: enter the balance at the end of {day_before:%d/%m/%Y}.")
            running = opening or 0.0
            balances = []
            for e in entries:
                running += e.amount or 0.0
                balances.append(running)
        filled = [replace(e, balance=b) for e, b in zip(entries, balances)]
        filled = _fill_from(filled, previous)

        add, close_blocks = coverage.place_block(rows, uid, first, last)
        replaced_ids = [i for i, e in rows.entries if e.account_uid == uid and first <= e.date.date() <= last]
        overlapped = [b for i, b in rows.blocks if i in close_blocks]
        message = (
            overlap_message(account, first, last, overlapped, len(replaced_ids))
            if close_blocks or replaced_ids else None
        )
        next_balance = next((e.balance for d, _, _, e in existing if d.date() > last), None)
        closing = balances[-1] if balances else (opening or 0.0)
        plans.append(AccountPlan(uid, name, filled, len(replaced_ids), message, opening, needs_opening,
                                 closing, next_balance))
        add_entries += filled
        add_blocks += add
        close_entries += replaced_ids
        close_all_blocks += close_blocks
        part = f"{name} {entries_text(len(filled))}"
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
        change = Change(
            KIND, summary, BookContent([], add_entries, given_tickers, add_blocks),
            Closures(entries=close_entries, blocks=close_all_blocks),
        )
    return ImportPlan(first, last, plans, missing, errors, overlaps, change)
