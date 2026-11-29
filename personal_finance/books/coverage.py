"""Coverage blocks: periods of an account with complete data. Pure functions, no database."""
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from uuid import UUID

from personal_finance.books.content import BlockRecord, BookContent, EntryRecord
from personal_finance.books.repository import BookRows

_DAY = timedelta(days=1)


@dataclass(frozen=True)
class Gap:
    start: date
    end: date

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1


def account_blocks(blocks: Iterable[BlockRecord], account_uid: UUID) -> list[BlockRecord]:
    return sorted((b for b in blocks if b.account_uid == account_uid), key=lambda b: (b.start, b.end))


def covered_through(blocks: list[BlockRecord]) -> date | None:
    return max((b.end for b in blocks), default=None)


def first_covered(blocks: list[BlockRecord]) -> date | None:
    return min((b.start for b in blocks), default=None)


def gaps(blocks: list[BlockRecord]) -> list[Gap]:
    result: list[Gap] = []
    ordered = sorted(blocks, key=lambda b: (b.start, b.end))
    if not ordered:
        return result
    reach = ordered[0].end
    for b in ordered[1:]:
        if b.start > reach + _DAY:
            result.append(Gap(reach + _DAY, b.start - _DAY))
        reach = max(reach, b.end)
    return result


def covered(blocks: list[BlockRecord], day: date) -> bool:
    return any(b.start <= day <= b.end for b in blocks)


def uncovered_ranges(blocks: list[BlockRecord], until: date) -> list[Gap]:
    through = covered_through(blocks)
    if through is None:
        return []
    result = gaps(blocks)
    if until > through:
        result.append(Gap(through + _DAY, until))
    return result


def place_block(
    rows: BookRows, account_uid: UUID, start: date, end: date
) -> tuple[list[BlockRecord], list[int]]:
    """Blocks to add (the new one plus trimmed remainders) and ids of the overlapped rows to close."""
    if start > end:
        raise ValueError("Coverage start must not be after its end.")
    add = [BlockRecord(account_uid, start, end)]
    close: list[int] = []
    for row_id, b in rows.blocks:
        if b.account_uid != account_uid or b.end < start or b.start > end:
            continue
        close.append(row_id)
        # Remainders keep the coverage's first update, so their vintage doesn't change.
        if b.start < start:
            add.append(BlockRecord(account_uid, b.start, start - _DAY, b.assumed, origin=b.origin))
        if b.end > end:
            add.append(BlockRecord(account_uid, end + _DAY, b.end, b.assumed, origin=b.origin))
    return add, close


def entries_outside(content: BookContent) -> list[tuple[int, EntryRecord]]:
    by_account: dict[UUID, list[BlockRecord]] = {}
    for b in content.blocks:
        by_account.setdefault(b.account_uid, []).append(b)
    return [
        (i, e) for i, e in enumerate(content.entries)
        if not covered(by_account.get(e.account_uid, []), e.date.date())
    ]
