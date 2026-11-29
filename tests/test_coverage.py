import unittest
from datetime import date, datetime
from uuid import UUID, uuid4

from personal_finance.books.content import BlockRecord, BookContent, EntryRecord
from personal_finance.books.coverage import (
    Gap, account_blocks, covered, covered_through, entries_outside, first_covered, gaps,
    place_block, uncovered_ranges,
)
from personal_finance.books.repository import BookRows

UID = UUID(int=1)
OTHER = UUID(int=2)


def blk(start, end, uid=UID, assumed=False):
    return BlockRecord(uid, date.fromisoformat(start), date.fromisoformat(end), assumed)


def rows_with_blocks(blocks):
    return BookRows(seq=1, accounts=[], entries=[], tickers=[],
                    blocks=[(i, b) for i, b in enumerate(blocks, 1)])


def entry(day, uid=UID):
    return EntryRecord(uid, day, 1.0, None, None, None, None, {}, None)


class TestCoverage(unittest.TestCase):
    def test_gaps_and_adjacent_blocks(self):
        bs = [blk("2025-01-01", "2025-01-31"), blk("2025-02-01", "2025-02-28"), blk("2025-04-01", "2025-04-30")]
        self.assertEqual(gaps(bs), [Gap(date(2025, 3, 1), date(2025, 3, 31))])
        self.assertEqual(gaps(bs)[0].days, 31)
        self.assertEqual(covered_through(bs), date(2025, 4, 30))
        self.assertEqual(first_covered(bs), date(2025, 1, 1))
        self.assertTrue(covered(bs, date(2025, 2, 28)))
        self.assertFalse(covered(bs, date(2025, 3, 1)))
        self.assertEqual(covered_through([]), None)
        self.assertEqual(gaps([]), [])

    def test_account_blocks_sorted_and_filtered(self):
        bs = [blk("2025-03-01", "2025-03-31"), blk("2025-01-01", "2025-01-31"), blk("2025-01-01", "2025-01-31", OTHER)]
        self.assertEqual([b.start for b in account_blocks(bs, UID)], [date(2025, 1, 1), date(2025, 3, 1)])

    def test_place_block_splits_middle(self):
        rows = rows_with_blocks([blk("2025-01-01", "2025-12-31")])
        add, close = place_block(rows, UID, date(2025, 6, 1), date(2025, 6, 30))
        self.assertEqual(close, [1])
        self.assertEqual(sorted((b.start, b.end) for b in add), [
            (date(2025, 1, 1), date(2025, 5, 31)), (date(2025, 6, 1), date(2025, 6, 30)),
            (date(2025, 7, 1), date(2025, 12, 31))])

    def test_place_block_trims_ends_and_swallows(self):
        rows = rows_with_blocks([
            blk("2025-01-01", "2025-01-31", assumed=True),
            blk("2025-02-01", "2025-02-10"),
            blk("2025-03-01", "2025-03-31"),
        ])
        add, close = place_block(rows, UID, date(2025, 1, 20), date(2025, 3, 10))
        self.assertEqual(sorted(close), [1, 2, 3])
        self.assertEqual(sorted((b.start, b.end, b.assumed) for b in add), [
            (date(2025, 1, 1), date(2025, 1, 19), True),
            (date(2025, 1, 20), date(2025, 3, 10), False),
            (date(2025, 3, 11), date(2025, 3, 31), False)])
        with self.assertRaises(ValueError):
            place_block(rows, UID, date(2025, 2, 1), date(2025, 1, 1))

    def test_place_block_remainders_keep_origin(self):
        read = BlockRecord(UID, date(2025, 1, 1), date(2025, 12, 31), True, 3, date(2026, 1, 2), 3)
        add, _ = place_block(rows_with_blocks([read]), UID, date(2025, 6, 1), date(2025, 6, 30))
        self.assertEqual(sorted((b.start, b.origin, b.assumed) for b in add), [
            (date(2025, 1, 1), 3, True), (date(2025, 6, 1), None, False), (date(2025, 7, 1), 3, True)])

    def test_place_block_other_accounts_untouched(self):
        rows = rows_with_blocks([blk("2025-01-01", "2025-12-31", OTHER)])
        add, close = place_block(rows, UID, date(2025, 6, 1), date(2025, 6, 30))
        self.assertEqual(close, [])
        self.assertEqual(len(add), 1)

    def test_uncovered_ranges_include_behind(self):
        self.assertEqual(uncovered_ranges([blk("2025-01-01", "2025-01-31")], date(2025, 2, 10)),
                         [Gap(date(2025, 2, 1), date(2025, 2, 10))])
        self.assertEqual(uncovered_ranges([], date(2025, 2, 10)), [])

    def test_entries_outside(self):
        content = BookContent(accounts=[], tickers={}, blocks=[blk("2025-01-01", "2025-01-31")], entries=[
            entry(datetime(2025, 1, 31, 9, 30)),
            entry(datetime(2025, 2, 1, 0, 0)),
            entry(datetime(2025, 1, 5), OTHER),
        ])
        self.assertEqual([i for i, _ in entries_outside(content)], [1, 2])


if __name__ == "__main__":
    unittest.main()
