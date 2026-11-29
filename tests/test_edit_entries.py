import unittest
from dataclasses import replace
from datetime import date, datetime
from uuid import uuid4

from personal_finance.books.content import BookContent
from personal_finance.books.edit_entries import (
    EntryInput, TradeInput, number_entries, set_entries, set_tickers,
)
from personal_finance.books.editing import EditInvalid, preview
from personal_finance.books.seed import content_from_workbook
from tests.book_fixtures import investment_sheets, rows_of, simple_sheets


def current_items(rows, uid):
    items = []
    for row_id, e in rows.entries:
        if e.account_uid != uid:
            continue
        trade = None
        if e.trade is not None:
            t = e.trade
            trade = TradeInput(t.isin, t.name, t.type, abs(t.shares), t.price, t.amount)
        items.append(EntryInput(row_id, e.date, e.balance, e.description, trade))
    return items


def locs_of(ctx):
    return [loc for loc, _ in ctx.exception.problems]


class TestNumberEntries(unittest.TestCase):
    def test_number_entries(self):
        self.assertEqual(number_entries([1, 2, None, 3]), [1, 2, 2.5, 3])
        self.assertEqual(number_entries([1, 3, 2]), [1, 3, 4])
        self.assertEqual(number_entries([None, None]), [1, 2])
        self.assertEqual(number_entries([None, 5]), [4, 5])
        self.assertEqual(number_entries([1, None, None, 4]), [1, 2, 3, 4])
        self.assertEqual(number_entries([3, 3]), [3, 4])
        self.assertEqual(number_entries([]), [])


class TestSetEntries(unittest.TestCase):
    def setUp(self):
        self.content = content_from_workbook(simple_sheets()).content
        self.rows = rows_of(self.content)
        self.uid = self.content.accounts[0].account_uid

    def items(self):
        return current_items(self.rows, self.uid)

    def test_insert_between_leaves_others_untouched(self):
        items = self.items()
        items.insert(1, EntryInput(None, datetime(2025, 1, 15), 130.0, "Typed", None))
        change = set_entries(self.rows, self.uid, items, {})
        self.assertEqual(change.close.entries, [])
        (new,) = change.add.entries
        self.assertEqual((new.transaction_number, new.amount), (1.0, 30.0))
        self.assertEqual(change.summary, "Edited Bank A: 1 added")
        self.assertEqual(change.kind, "manual edit")
        self.assertEqual((new.raw, new.external_id, new.description), ({}, None, "Typed"))

    def test_edit_and_delete(self):
        items = self.items()
        items[2] = replace(items[2], balance=125.0)
        del items[0]
        change = set_entries(self.rows, self.uid, items, {})
        self.assertEqual(sorted(change.close.entries), [1, 3])
        self.assertEqual(change.summary, "Edited Bank A: 1 changed, 1 deleted")
        (new,) = change.add.entries
        self.assertEqual((new.balance, new.amount, new.transaction_number), (125.0, -25.0, 3.0))

    def test_untouched_rows_never_closed_or_readded(self):
        items = self.items()
        items.insert(0, EntryInput(None, datetime(2025, 1, 1), 90.0, None, None))
        items[2] = replace(items[2], balance=151.0)
        del items[3]
        change = set_entries(self.rows, self.uid, items, {})
        stored = dict(self.rows.entries)
        self.assertNotIn(1, change.close.entries)
        self.assertNotIn(stored[1], change.add.entries)
        self.assertEqual(sorted(change.close.entries), [2, 3])
        after = preview(self.rows, change)
        self.assertEqual([e.balance for e in after.entries], [90.0, 100.0, 151.0])

    def test_unchanged_batch_is_nothing_to_save(self):
        with self.assertRaises(EditInvalid) as ctx:
            set_entries(self.rows, self.uid, self.items(), {})
        self.assertEqual(ctx.exception.problems, [(("body",), "Nothing to save.")])

    def test_unnumbered_rows_stay_unnumbered_when_untouched(self):
        entries = [replace(e, transaction_number=None) for e in self.content.entries]
        rows = rows_of(BookContent(self.content.accounts, entries, {}))
        items = current_items(rows, self.uid)
        items[1] = replace(items[1], balance=151.0)
        items.append(EntryInput(None, datetime(2025, 4, 1), 130.0, None, None))
        change = set_entries(rows, self.uid, items, {})
        self.assertEqual(change.close.entries, [2])
        self.assertEqual([e.transaction_number for e in change.add.entries], [1.0, 1.0])

    def rows_with(self, entries):
        return rows_of(BookContent(self.content.accounts, entries, {}, self.content.blocks))

    def test_per_day_and_repeated_numbers_are_a_noop(self):
        e = self.content.entries
        day1, day2 = datetime(2025, 1, 1), datetime(2025, 1, 2)
        for numbers in ([1, 2, 1, 2], [3, 3, 3, 3]):
            entries = [replace(e[0], date=d, balance=100.0 + n, transaction_number=float(t))
                       for n, (d, t) in enumerate(zip([day1, day1, day2, day2], numbers))]
            rows = self.rows_with(entries)
            with self.assertRaises(EditInvalid) as ctx:
                set_entries(rows, self.uid, current_items(rows, self.uid), {})
            self.assertEqual(ctx.exception.problems, [(("body",), "Nothing to save.")])

    def test_untidy_stored_text_is_untouched(self):
        entries = list(self.content.entries)
        entries[0] = replace(entries[0], description="  Rent ")
        rows = self.rows_with(entries)
        items = current_items(rows, self.uid)
        items.append(EntryInput(None, datetime(2025, 4, 1), 130.0, None, None))
        change = set_entries(rows, self.uid, items, {})
        self.assertEqual(change.close.entries, [])
        self.assertEqual(len(change.add.entries), 1)

    def test_unnumbered_row_then_new_item_keeps_listed_order(self):
        entries = [replace(self.content.entries[0], transaction_number=None)]
        rows = self.rows_with(entries)
        items = current_items(rows, self.uid)
        items.append(EntryInput(None, datetime(2025, 1, 1), 150.0, None, None))
        change = set_entries(rows, self.uid, items, {})
        self.assertEqual([e.balance for e in preview(rows, change).entries], [100.0, 150.0])

    def test_swapping_same_date_rows_is_saved_in_that_order(self):
        for numbers in ([None, None], [1.0, 2.0]):
            entries = [replace(self.content.entries[0], balance=b, transaction_number=n)
                       for b, n in zip([100.0, 150.0], numbers)]
            rows = self.rows_with(entries)
            items = current_items(rows, self.uid)[::-1]
            change = set_entries(rows, self.uid, items, {})
            self.assertEqual([e.balance for e in preview(rows, change).entries], [150.0, 100.0])

    def test_validation_problems(self):
        items = self.items()
        items[1] = replace(items[1], date=datetime(2024, 1, 1))
        items.append(replace(items[0], id=99))
        items.append(replace(items[0], id=1, date=datetime(2025, 5, 1)))
        items.append(replace(items[0], id=1, date=datetime(2025, 5, 2)))
        items.append(EntryInput(None, datetime(2025, 5, 3), float("nan"), None, None))
        with self.assertRaises(EditInvalid) as ctx:
            set_entries(self.rows, self.uid, items, {})
        locs = locs_of(ctx)
        self.assertIn(("body", "entries", 1, "date"), locs)
        self.assertIn(("body", "entries", 3, "date"), locs)
        self.assertIn(("body", "entries", 3, "id"), locs)
        self.assertIn(("body", "entries", 5, "id"), locs)
        self.assertIn(("body", "entries", 6, "balance"), locs)
        msgs = dict(ctx.exception.problems)
        self.assertEqual(msgs[("body", "entries", 3, "id")], "Unknown entry")
        self.assertEqual(msgs[("body", "entries", 5, "id")], "Duplicate entry")
        self.assertEqual(msgs[("body", "entries", 1, "date")], "Entries must be in date order.")

    def test_entry_after_closed_date_is_invalid(self):
        closed = replace(self.content.accounts[0], status="Closed", closed_date=date(2025, 3, 1))
        rows = rows_of(BookContent([closed], self.content.entries, {}))
        items = current_items(rows, self.uid)
        items.append(EntryInput(None, datetime(2025, 3, 5), 10.0, None, None))
        with self.assertRaises(EditInvalid) as ctx:
            set_entries(rows, self.uid, items, {})
        self.assertEqual(locs_of(ctx), [("body", "entries", 3, "date")])

    def test_trade_not_allowed_on_non_investment(self):
        items = self.items()
        items.append(EntryInput(None, datetime(2025, 4, 1), 5.0, None,
                                TradeInput("XS0000000009", "Fund Z", "Buy", 1.0, 5.0, 5.0)))
        with self.assertRaises(EditInvalid) as ctx:
            set_entries(self.rows, self.uid, items, {})
        self.assertEqual(locs_of(ctx), [("body", "entries", 3, "trade")])

    def test_unknown_account(self):
        with self.assertRaises(EditInvalid) as ctx:
            set_entries(self.rows, uuid4(), [], {})
        self.assertEqual(locs_of(ctx), [("path", "account_uid")])


class TestTrades(unittest.TestCase):
    def setUp(self):
        self.content = content_from_workbook(investment_sheets()).content
        self.rows = rows_of(self.content)
        self.uid = self.content.accounts[0].account_uid
        self.buy = next(k for k, e in enumerate(self.content.entries) if e.trade is not None)

    def new_item(self, **trade):
        fields = dict(isin=" xs0000000009 ", name="Fund Z", type="Buy", shares=1.0, price=5.0, amount=5.0)
        fields.update(trade)
        return EntryInput(None, datetime(2025, 3, 20), 669.0, None, TradeInput(**fields))

    def test_unchanged_trades_are_untouched(self):
        items = current_items(self.rows, self.uid)
        self.assertEqual(items[self.buy].trade.type, "Buy")
        with self.assertRaises(EditInvalid):
            set_entries(self.rows, self.uid, items, {})

    def test_trade_rules(self):
        items = current_items(self.rows, self.uid)
        new = len(items)
        items.append(self.new_item(shares=0.0, price=-1.0, amount=-1.0, name=" ", isin=" ", type="Hold"))
        with self.assertRaises(EditInvalid) as ctx:
            set_entries(self.rows, self.uid, items, {})
        locs = set(locs_of(ctx))
        for field in ["shares", "price", "amount", "name", "isin", "type"]:
            self.assertIn(("body", "entries", new, "trade", field), locs)

    def test_sell_is_stored_negative_and_isin_normalised(self):
        items = current_items(self.rows, self.uid)
        items.append(self.new_item(type="Sell", shares=2.0))
        change = set_entries(self.rows, self.uid, items, {})
        (new,) = change.add.entries
        self.assertEqual((new.trade.shares, new.trade.isin, new.trade.type), (-2.0, "XS0000000009", "Sell"))
        self.assertEqual(new.amount, 5.0)

    def test_new_ticker_added_with_trade(self):
        items = current_items(self.rows, self.uid)
        items.append(self.new_item())
        change = set_entries(self.rows, self.uid, items, {"XS0000000009": "FUNDZ.L", "XS0000000002": "OTHER"})
        self.assertEqual(change.add.tickers, {"XS0000000009": "FUNDZ.L"})
        blank = set_entries(self.rows, self.uid, items, {"XS0000000009": " "})
        self.assertEqual(blank.add.tickers, {})

    def test_seeded_trade_resent_unchanged_still_saves(self):
        buy = self.content.entries[self.buy]
        sell = replace(buy.trade, isin=" xs0000000002", name=" Demo Fund 2 ",
                       type="Market sell", shares=-4.0, amount=-400.0)
        entries = list(self.content.entries)
        entries[self.buy] = replace(buy, trade=sell)
        rows = rows_of(BookContent(self.content.accounts, entries, {}))
        items = current_items(rows, self.uid)
        items.append(self.new_item())
        change = set_entries(rows, self.uid, items, {})
        self.assertEqual(change.close.entries, [])
        self.assertEqual(len(change.add.entries), 1)

    def test_trade_on_a_non_investment_account_is_invalid(self):
        accounts = [replace(self.content.accounts[0], type="Current")]
        rows = rows_of(BookContent(accounts, self.content.entries, self.content.tickers))
        items = current_items(rows, self.uid)
        k = next(i for i, item in enumerate(items) if item.trade is not None)
        with self.assertRaises(EditInvalid) as ctx:  # resent unchanged
            set_entries(rows, self.uid, items, {})
        msg = "Trades are only allowed on Investment accounts."
        self.assertIn((("body", "entries", k, "trade"), msg), ctx.exception.problems)
        self.assertEqual({m for _, m in ctx.exception.problems}, {msg})
        items[k] = replace(items[k], trade=replace(items[k].trade, shares=items[k].trade.shares + 1))
        with self.assertRaises(EditInvalid) as ctx:
            set_entries(rows, self.uid, items, {})
        self.assertIn(("body", "entries", k, "trade"), locs_of(ctx))

    def test_edited_trade_syncs_raw(self):
        items = current_items(self.rows, self.uid)
        old = items[self.buy]
        self.assertEqual(self.content.entries[self.buy].raw["type"], "Buy")
        items[self.buy] = replace(old, trade=replace(old.trade, type="Sell", shares=7.0))
        change = set_entries(self.rows, self.uid, items, {})
        new = next(e for e in change.add.entries if e.trade is not None)
        self.assertEqual(new.raw["type"], "Sell")
        self.assertEqual(new.raw["shares"], 7.0)
        self.assertEqual(new.trade.shares, -7.0)

    def test_description_updates_raw(self):
        entries = list(self.content.entries)
        entries[0] = replace(entries[0], description="old", raw={"description": "old", "k": 1})
        rows = rows_of(BookContent(self.content.accounts, entries, self.content.tickers))
        items = current_items(rows, self.uid)
        items[0] = replace(items[0], description=" new ")
        (new,) = set_entries(rows, self.uid, items, {}).add.entries
        self.assertEqual((new.description, new.raw), ("new", {"description": "new", "k": 1}))
        items[0] = replace(items[0], description="  ")
        (blank,) = set_entries(rows, self.uid, items, {}).add.entries
        self.assertIsNone(blank.description)


class TestSetTickers(unittest.TestCase):
    def setUp(self):
        content = BookContent([], [], {"XS0000000001": "A.L", "XS0000000002": "B.L", "XS0000000003": "C.L"})
        self.rows = rows_of(content)

    def test_set_tickers(self):
        change = set_tickers(self.rows, {"XS0000000001": "A2.L", "XS0000000002": None})
        self.assertEqual(change.kind, "ticker change")
        self.assertEqual(change.summary, "Edited tickers: 2 changed")
        self.assertEqual(sorted(change.close.tickers), [1, 2])
        self.assertEqual(change.add.tickers, {"XS0000000001": "A2.L"})
        self.assertEqual(preview(self.rows, change).tickers, {"XS0000000003": "C.L", "XS0000000001": "A2.L"})

    def test_add_ticker_and_noop_parts(self):
        change = set_tickers(self.rows, {"xs0000000009": " N.L ", "XS0000000003": "C.L", "XS0000000008": ""})
        self.assertEqual(change.summary, "Edited tickers: 1 changed")
        self.assertEqual((change.close.tickers, change.add.tickers), ([], {"XS0000000009": "N.L"}))

    def test_noop_is_invalid(self):
        with self.assertRaises(EditInvalid) as ctx:
            set_tickers(self.rows, {"XS0000000001": "A.L", "XS0000000008": None})
        self.assertEqual(ctx.exception.problems, [(("body",), "Nothing to save.")])


class TestCoverageInEntries(unittest.TestCase):
    def setUp(self):
        self.content = content_from_workbook(simple_sheets()).content  # covered 2025-01-01 to 2025-03-01
        self.rows = rows_of(self.content)
        self.uid = self.content.accounts[0].account_uid

    def items(self):
        return current_items(self.rows, self.uid)

    def test_new_entries_extend_coverage(self):
        items = self.items() + [EntryInput(None, datetime(2025, 4, 15), 140.0, None, None)]
        change = set_entries(self.rows, self.uid, items, {})
        (b,) = change.add.blocks
        self.assertEqual((b.start, b.end), (date(2025, 3, 2), date(2025, 4, 15)))
        self.assertEqual(change.close.blocks, [])
        self.assertTrue(change.summary.endswith(", covered to 15 Apr 2025 (+1 block)"), change.summary)

    def test_covered_to_extends_without_entries(self):
        change = set_entries(self.rows, self.uid, self.items(), {}, covered_to=date(2025, 3, 31))
        (b,) = change.add.blocks
        self.assertEqual((b.start, b.end), (date(2025, 3, 2), date(2025, 3, 31)))
        self.assertEqual(change.summary, "Edited Bank A: covered to 31 Mar 2025 (+1 block)")

    def test_entry_before_coverage_and_bad_covered_to(self):
        items = [EntryInput(None, datetime(2024, 12, 31), 1.0, None, None)] + self.items()
        with self.assertRaises(EditInvalid) as ctx:
            set_entries(self.rows, self.uid, items, {})
        self.assertEqual(locs_of(ctx), [("body", "entries", 0, "date")])
        self.assertIn("Declare coverage first", ctx.exception.problems[0][1])
        items = self.items() + [EntryInput(None, datetime(2025, 4, 15), 140.0, None, None)]
        with self.assertRaises(EditInvalid) as ctx:
            set_entries(self.rows, self.uid, items, {}, covered_to=date(2025, 4, 10))
        self.assertEqual(locs_of(ctx), [("body", "covered_to")])
        self.assertEqual(ctx.exception.problems[0][1], "Covered to can't be before the latest entry (15/04/2025).")

    def test_corrections_inside_coverage_add_no_block(self):
        items = self.items()
        items[1] = replace(items[1], balance=155.0)
        change = set_entries(self.rows, self.uid, items, {})
        self.assertEqual((change.add.blocks, change.close.blocks), ([], []))
        self.assertNotIn("block", change.summary)

    def test_account_without_blocks_uses_covered_from_and_earliest_entry(self):
        rows = rows_of(BookContent(self.content.accounts, [], {}))
        items = [EntryInput(None, datetime(2025, 1, 10), 5.0, None, None),
                 EntryInput(None, datetime(2025, 1, 20), 6.0, None, None)]
        (b,) = set_entries(rows, self.uid, items, {}).add.blocks
        self.assertEqual((b.start, b.end), (date(2025, 1, 10), date(2025, 1, 20)))
        (b,) = set_entries(
            rows, self.uid, items, {}, covered_from=date(2025, 1, 1), covered_to=date(2025, 2, 1),
        ).add.blocks
        self.assertEqual((b.start, b.end), (date(2025, 1, 1), date(2025, 2, 1)))
        with self.assertRaises(EditInvalid):
            set_entries(rows, self.uid, items, {}, covered_from=date(2025, 1, 15))


if __name__ == "__main__":
    unittest.main()
