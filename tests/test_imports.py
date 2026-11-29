import unittest
from dataclasses import replace
from datetime import date, datetime
from uuid import uuid4

from personal_finance.books.content import (
    AccountRecord, BlockRecord, BookContent, EntryRecord, ImporterRecord, TradeDetails,
)
from personal_finance.books.imports import plan_import
from personal_finance.books.repository import BookRows

UID = uuid4()
NAN = float("nan")


def account(uid=UID, name="Acct", type="Current", closed=None):
    return AccountRecord(uid, name, "Northbank", None, type, "GBP", None, closed, 0)


def entry(day, balance=NAN, amount=None, n=1.0, uid=UID, trade=None):
    return EntryRecord(uid, datetime(2026, *day), balance, n, "x", amount, None, {}, trade)


def importer(uid=UID):
    return ImporterRecord(uuid4(), "Demo CSV", "", uid, None)


def rows(entries=(), blocks=(), accounts=None, tickers=()):
    return BookRows(
        seq=3, accounts=list(enumerate(accounts or [account()], 1)),
        entries=list(enumerate(entries, 1)), tickers=[(i, a, b) for i, (a, b) in enumerate(tickers, 1)],
        blocks=list(enumerate(blocks, 1)),
    )


def plan(r, parsed, start=None, end=None, opening=None, tickers=None, imp=None):
    return plan_import(r, imp or importer(), {UID: parsed}, "f.csv", start, end, opening or {}, tickers or {})


COVER = BlockRecord(UID, date(2026, 1, 1), date(2026, 12, 31))
NEW = [entry((8, 3), amount=10.0), entry((8, 10), amount=-4.0), entry((8, 20), amount=1.0)]


class TestRange(unittest.TestCase):
    def test_default_range_is_first_to_last_date(self):
        p = plan(rows(blocks=[COVER]), NEW, opening={UID: 0.0})
        self.assertEqual((p.start, p.end), (date(2026, 8, 3), date(2026, 8, 20)))

    def test_given_range_must_contain_rows(self):
        p = plan(rows(blocks=[COVER]), NEW + [entry((11, 29), amount=1.0)],
                 date(2026, 8, 1), date(2026, 11, 28), {UID: 0.0})
        self.assertEqual(p.errors, ["Acct: the account's row(s) 4 are outside 01/08/2026–28/11/2026."])
        self.assertIsNone(p.change)

    def test_replaces_entries_in_range(self):
        old = [entry((8, 5), 1.0, 1.0), entry((8, 6), 2.0, 1.0), entry((8, 7), 3.0, 1.0),
               entry((7, 1), 9.0, 1.0), entry((9, 1), 9.0, 1.0)]
        p = plan(rows(old, [COVER]), NEW, date(2026, 8, 1), date(2026, 8, 31), {UID: 0.0})
        self.assertEqual(p.accounts[0].replaced, 3)
        self.assertEqual(p.change.close.entries, [1, 2, 3])
        self.assertEqual(len(p.change.add.entries), 3)

    def test_coverage_block_placed(self):
        blk = BlockRecord(UID, date(2026, 1, 1), date(2026, 8, 31))
        p = plan(rows([], [blk]), NEW, opening={UID: 0.0})
        self.assertTrue(p.overlaps)
        self.assertEqual(p.change.close.blocks, [1])
        self.assertIn("03/08/2026", p.accounts[0].overlap_message)
        self.assertEqual(len(p.change.add.blocks), 3)


class TestBalances(unittest.TestCase):
    def test_balance_column_used_and_chain_checked(self):
        ok = [entry((8, 1), 10.0, 10.0), entry((8, 2), 15.0, 5.0)]
        p = plan(rows(blocks=[COVER]), ok)
        self.assertEqual(p.errors, [])
        bad = ok + [entry((8, 3), 15.0, 1.0), entry((8, 4), 16.004, 1.0)]
        p = plan(rows(blocks=[COVER]), bad)
        self.assertEqual(p.errors, ["Acct: the balance in the account's row(s) 3 doesn't follow from the previous balance and the amount."])
        bad = ok + [entry((8, 4), 20.0, 5.006)]
        self.assertEqual(len(plan(rows(blocks=[COVER]), bad).errors), 1)

    def test_partial_balance_column_is_an_error(self):
        es = [entry((8, 1), 10.0, 10.0), entry((8, 2), NAN, 5.0), entry((8, 3), NAN, 1.0)]
        p = plan(rows(blocks=[COVER]), es)
        self.assertEqual(p.errors, ["Acct: Balance is blank in the account's row(s) 2, 3."])
        self.assertIsNone(p.change)

    def test_computed_balance_from_opening(self):
        r = rows([entry((7, 30), 100.0, 5.0)], [COVER])
        p = plan(r, NEW)
        self.assertEqual([e.balance for e in p.accounts[0].entries], [110.0, 106.0, 107.0])
        self.assertEqual(p.accounts[0].opening_balance, 100.0)
        self.assertEqual(p.accounts[0].closing_balance, 107.0)

    def test_opening_balance_zero_when_covered_without_entries(self):
        p = plan(rows(blocks=[COVER]), NEW)
        self.assertEqual(p.accounts[0].opening_balance, 0.0)
        self.assertEqual(p.accounts[0].closing_balance, 7.0)
        self.assertFalse(p.accounts[0].needs_opening_balance)

    def test_opening_balance_asked_when_uncovered(self):
        r = rows(blocks=[BlockRecord(UID, date(2026, 8, 3), date(2026, 12, 31))])
        p = plan(r, NEW)
        self.assertTrue(p.accounts[0].needs_opening_balance)
        self.assertEqual(p.errors, ["Acct: enter the balance at the end of 02/08/2026."])
        self.assertIsNone(p.change)
        r = rows([entry((7, 30), 100.0, 5.0)], [COVER])
        p = plan(r, NEW, opening={UID: 50.0})
        self.assertEqual(p.errors, [])
        self.assertEqual(p.accounts[0].closing_balance, 57.0)

    def test_next_entry_balance_reported(self):
        r = rows([entry((9, 1), 40.0, 1.0), entry((9, 2), 41.0, 1.0)], [COVER])
        p = plan(r, NEW, opening={UID: 0.0})
        self.assertEqual(p.accounts[0].next_entry_balance, 40.0)
        self.assertIsNone(plan(rows(blocks=[COVER]), NEW, opening={UID: 0.0}).accounts[0].next_entry_balance)


class TestClosedAndTickers(unittest.TestCase):
    def test_rows_after_closed_date_rejected(self):
        r = rows(blocks=[COVER], accounts=[account(closed=date(2026, 8, 10))])
        p = plan(r, NEW, opening={UID: 0.0})
        self.assertEqual(p.errors, ["Acct: the account's row(s) 3 are after the account's closed date (10/08/2026)."])

    def test_missing_tickers_listed(self):
        inv = account(type="Investment")
        t = TradeDetails("XS0000000001", "Fund", "Buy", 1.0, 5.0, 5.0)
        t2 = TradeDetails("XS0000000002", "Fund 2", "Buy", 1.0, 5.0, 5.0)
        t3 = TradeDetails("XS0000000003", "Fund 3", "Buy", 1.0, 5.0, 5.0)
        es = [entry((8, 3), amount=-5.0, trade=t), entry((8, 4), amount=-5.0, trade=t2),
              entry((8, 5), amount=-5.0, trade=t3)]
        r = rows(blocks=[COVER], accounts=[inv], tickers=[("XS0000000003", "F3.L")])
        p = plan(r, es, opening={UID: 0.0}, tickers={"XS0000000001": "F1.L", "XS0000000002": " ", "XS0000000003": "NEW", "XS0000000009": "Z"})
        self.assertEqual(p.missing_tickers, ["XS0000000002"])
        self.assertEqual(p.errors, [])
        self.assertEqual(p.change.add.tickers, {"XS0000000001": "F1.L"})


class TestSummary(unittest.TestCase):
    def test_summary_text(self):
        p = plan(rows([entry((8, 5), 1.0, 1.0)], [COVER]), NEW, opening={UID: 0.0})
        self.assertEqual(p.change.kind, "import")
        self.assertEqual(p.change.summary, "Import Demo CSV: Acct 3 entries (1 replaced), 03 Aug–20 Aug 2026")
        p = plan(rows(blocks=[COVER]), NEW, opening={UID: 0.0})
        self.assertEqual(p.change.summary, "Import Demo CSV: Acct 3 entries, 03 Aug–20 Aug 2026")


if __name__ == "__main__":
    unittest.main()
