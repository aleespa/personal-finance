import unittest
from dataclasses import replace
from datetime import date, datetime
from uuid import uuid4

import sqlalchemy as sa

from personal_finance.books.content import BlockRecord, BookContent, EntryRecord, ImporterRecord, TradeDetails
from personal_finance.auth.repository import UserRepository
from personal_finance.books.repository import (
    BookNotFound,
    BookRepository,
    Closures,
    InvalidClosure,
    NotLatestUpdate,
    StaleUpdate,
    VersionNotFound,
)
from personal_finance.books.seed import content_from_workbook
from personal_finance.db import tables
from tests.book_fixtures import investment_sheets, simple_sheets
from tests.auth_client import user_named
from tests.db_support import reset_database

EMPTY = BookContent(accounts=[], entries=[], tickers={})


def sorted_entries(content: BookContent) -> list[EntryRecord]:
    return sorted(content.entries, key=lambda e: (str(e.account_uid), e.date, e.balance))


class TestBookRepository(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = reset_database()
        cls.repo = BookRepository(cls.engine)

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()

    def seeded(self):
        content = content_from_workbook(investment_sheets()).content
        book = self.repo.create_book("Test")
        self.repo.apply_update(book.id, "seed", "s", content, as_of=date(2026, 10, 9))
        return book, content

    def entry_ids(self, book_id):
        with self.engine.connect() as conn:
            return conn.execute(
                sa.select(tables.entries.c.id).where(tables.entries.c.book_id == book_id).order_by("id")
            ).scalars().all()

    def test_blocks_round_trip_with_vintage(self):
        content = content_from_workbook(simple_sheets()).content
        uid = content.accounts[0].account_uid
        content = replace(content, blocks=[BlockRecord(uid, date(2025, 1, 1), date(2025, 3, 31))])
        book = self.repo.create_book("Blocks")
        self.repo.apply_update(book.id, "seed", "s", content, as_of=date(2026, 1, 2))
        (b,) = self.repo.load_content(book.id, 1).blocks
        self.assertEqual(
            (b.start, b.end, b.update, b.vintage),
            (date(2025, 1, 1), date(2025, 3, 31), 1, date(2026, 1, 2)),
        )

    def test_undo_restores_trimmed_blocks(self):
        content = content_from_workbook(simple_sheets()).content
        uid = content.accounts[0].account_uid
        original = BlockRecord(uid, date(2025, 1, 1), date(2025, 3, 31))
        book = self.repo.create_book("Trim")
        self.repo.apply_update(book.id, "seed", "s", replace(content, blocks=[original]), as_of=date(2026, 1, 2))
        before = self.repo.load_rows(book.id).blocks
        ((block_id, _),) = before
        add = BookContent([], [], {}, blocks=[
            BlockRecord(uid, date(2025, 1, 1), date(2025, 1, 31)),
            BlockRecord(uid, date(2025, 3, 1), date(2025, 3, 31)),
            BlockRecord(uid, date(2025, 2, 1), date(2025, 2, 28)),
        ])
        self.repo.apply_update(book.id, "edit", "trim", add, close=Closures(blocks=[block_id]), as_of=date(2026, 2, 1))
        rows = self.repo.load_rows(book.id).blocks
        self.assertEqual([b.start for _, b in rows], [date(2025, 1, 1), date(2025, 2, 1), date(2025, 3, 1)])
        self.repo.undo(book.id, 2)
        self.assertEqual(self.repo.load_rows(book.id).blocks, before)

    def test_trimmed_remainders_keep_their_vintage_and_undo_restores(self):
        from personal_finance.books.edit_coverage import declare_coverage
        content = content_from_workbook(simple_sheets()).content
        uid = content.accounts[0].account_uid
        original = BlockRecord(uid, date(2025, 1, 1), date(2025, 3, 1))
        book = self.repo.create_book("Vintage")
        self.repo.apply_update(book.id, "seed", "s", replace(content, blocks=[original]), as_of=date(2026, 1, 2))
        before = self.repo.load_rows(book.id).blocks
        change = declare_coverage(self.repo.load_rows(book.id), uid, date(2025, 2, 10), date(2025, 2, 10), True)
        self.repo.apply_update(
            book.id, change.kind, change.summary, change.add, change.close, as_of=date(2026, 6, 1),
        )
        got = [(b.start, b.end, b.update, b.vintage) for b in self.repo.load_content(book.id, 2).blocks]
        self.assertEqual(got, [
            (date(2025, 1, 1), date(2025, 2, 9), 1, date(2026, 1, 2)),
            (date(2025, 2, 10), date(2025, 2, 10), 2, date(2026, 6, 1)),
            (date(2025, 2, 11), date(2025, 3, 1), 1, date(2026, 1, 2)),
        ])
        # Splitting again keeps the first update's vintage on what is left of it.
        change = declare_coverage(self.repo.load_rows(book.id), uid, date(2025, 1, 15), date(2025, 1, 15), True)
        self.repo.apply_update(
            book.id, change.kind, change.summary, change.add, change.close, as_of=date(2026, 7, 1),
        )
        vintages = {(b.start, b.vintage) for b in self.repo.load_content(book.id, 3).blocks}
        self.assertIn((date(2025, 1, 1), date(2026, 1, 2)), vintages)
        self.assertIn((date(2025, 1, 16), date(2026, 1, 2)), vintages)
        self.repo.undo(book.id, 3)
        self.repo.undo(book.id, 2)
        self.assertEqual(self.repo.load_rows(book.id).blocks, before)

    def test_delete_book_cascades_blocks(self):
        content = content_from_workbook(simple_sheets()).content
        uid = content.accounts[0].account_uid
        book = self.repo.create_book("Del")
        blocks = [BlockRecord(uid, date(2025, 1, 1), date(2025, 3, 1))]
        self.repo.apply_update(book.id, "seed", "s", replace(content, blocks=blocks))
        self.repo.delete_book(book.id)
        with self.engine.connect() as conn:
            n = conn.execute(
                sa.select(sa.func.count()).select_from(tables.blocks).where(tables.blocks.c.book_id == book.id)
            ).scalar_one()
        self.assertEqual(n, 0)

    def test_seed_round_trip(self):
        content = content_from_workbook(investment_sheets()).content
        self.assertTrue(any(e.trade for e in content.entries))
        self.assertTrue(content.tickers)
        book = self.repo.create_book("Test")
        update = self.repo.apply_update(
            book.id, "seed", "s", content, as_of=date(2026, 10, 9), file=("b.xlsx", b"xx")
        )
        self.assertEqual(update.seq, 1)
        self.assertEqual(update.as_of, date(2026, 10, 9))
        loaded = self.repo.load_content(book.id, 1)
        self.assertEqual(sorted_entries(loaded), sorted_entries(content))
        self.assertEqual(loaded.accounts, content.accounts)
        self.assertEqual(loaded.tickers, content.tickers)
        self.assertEqual(self.repo.update_file(book.id, 1), ("b.xlsx", b"xx"))

    def test_fields_survive_exactly(self):
        uid = uuid4()
        account = replace(content_from_workbook(simple_sheets()).content.accounts[0], account_uid=uid)
        trade = TradeDetails("XS1", "Fund", "Sell", -1.0 / 3.0, 0.1, -0.1 / 3.0)
        entry = EntryRecord(
            uid, datetime(2025, 3, 4, 9, 30, 15), 0.1 + 0.2, None, None, None, None,
            {"a": None, "b": 1.5, "c": "x", "d": True}, trade,
        )
        content = BookContent([account], [entry], {"XS1": "F"})
        book = self.repo.create_book("Exact")
        self.repo.apply_update(book.id, "seed", "s", content)
        self.assertEqual(self.repo.load_content(book.id, 1), content)

    def test_versions_are_isolated_and_undo_restores(self):
        book, content = self.seeded()
        original = sorted_entries(self.repo.load_content(book.id, 1))
        self.assertEqual(len(original), len(content.entries))
        closing = self.entry_ids(book.id)[0]
        added = BookContent([], [replace(content.entries[0], balance=999.0)], {})
        self.repo.apply_update(book.id, "edit", "e", added, close=Closures(entries=[closing]))
        self.assertEqual(sorted_entries(self.repo.load_content(book.id, 1)), original)
        v2 = self.repo.load_content(book.id, 2)
        self.assertEqual(len(v2.entries), len(content.entries))
        self.assertIn(999.0, [e.balance for e in v2.entries])
        self.repo.undo(book.id, 2)
        self.assertEqual(sorted_entries(self.repo.load_content(book.id, 1)), original)
        with self.assertRaises(VersionNotFound):
            self.repo.load_content(book.id, 2)
        self.assertEqual(len(self.entry_ids(book.id)), len(content.entries))
        self.assertEqual(self.repo.apply_update(book.id, "seed", "again", EMPTY).seq, 3)

    def ids(self, table, book_id):
        with self.engine.connect() as conn:
            return conn.execute(
                sa.select(table.c.id).where(table.c.book_id == book_id).order_by("id")
            ).scalars().all()

    def test_undo_reopens_closed_rows_of_every_kind(self):
        book, content = self.seeded()
        original = self.repo.load_content(book.id, 1)
        close = Closures(
            accounts=self.ids(tables.accounts, book.id),
            entries=self.ids(tables.entries, book.id),
            tickers=self.ids(tables.tickers, book.id),
            blocks=self.ids(tables.blocks, book.id),
            banks=self.ids(tables.banks, book.id),
        )
        self.repo.apply_update(book.id, "edit", "close all", EMPTY, close=close)
        self.assertEqual(self.repo.load_content(book.id, 2), EMPTY)
        self.repo.undo(book.id, 2)
        self.repo.apply_update(book.id, "edit", "noop", EMPTY)
        self.assertEqual(self.repo.load_content(book.id, 3), original)

    def test_account_added_then_entries_closed_undo_in_steps(self):
        book, content = self.seeded()
        v1 = self.repo.load_content(book.id, 1)
        extra = replace(content.accounts[0], account_uid=uuid4(), account_id="Extra", position=99)
        new_entry = replace(content.entries[0], account_uid=extra.account_uid, balance=5.0)
        self.repo.apply_update(book.id, "add", "a", BookContent([extra], [new_entry], {}))
        v2 = self.repo.load_content(book.id, 2)
        self.assertEqual(len(v2.accounts), len(v1.accounts) + 1)
        close = Closures(
            entries=[i for i in self.entry_ids(book.id)][-1:],
            accounts=self.ids(tables.accounts, book.id)[-1:],
        )
        self.repo.apply_update(book.id, "edit", "c", EMPTY, close=close)
        self.assertEqual(self.repo.load_content(book.id, 3), v1)
        self.repo.undo(book.id, 3)
        self.repo.apply_update(book.id, "edit", "noop", EMPTY)
        self.assertEqual(self.repo.load_content(book.id, 4), v2)
        self.repo.undo(book.id, 4)
        self.repo.undo(book.id, 2)
        self.assertEqual(self.repo.load_content(book.id, 1), v1)

    def test_entry_order_is_independent_of_edit_history(self):
        book, content = self.seeded()
        before = self.repo.load_content(book.id, 1)
        first = before.entries[0]
        first_id = self.entry_ids(book.id)[0]
        self.repo.apply_update(book.id, "edit", "re-add", BookContent([], [first], {}),
                               close=Closures(entries=[first_id]))
        after = self.repo.load_content(book.id, 2)
        self.assertEqual(after.entries, before.entries)

    def test_only_latest_can_be_undone(self):
        book, _ = self.seeded()
        self.repo.apply_update(book.id, "edit", "e", EMPTY)
        with self.assertRaises(NotLatestUpdate):
            self.repo.undo(book.id, 1)
        self.repo.undo(book.id, 2)
        with self.assertRaises(NotLatestUpdate):
            self.repo.undo(book.id, 2)
        self.repo.undo(book.id, 1)

    def test_undo_seed_leaves_empty_book(self):
        book, _ = self.seeded()
        self.repo.undo(book.id, 1)
        row = self.repo.get_book(book.id)
        self.assertIsNone(row.latest_update)
        self.assertEqual(row.updates, 0)
        self.assertTrue(self.repo.list_updates(book.id)[0].undone)

    def test_undone_update_keeps_file(self):
        book = self.repo.create_book("F")
        self.repo.apply_update(book.id, "seed", "s", EMPTY, file=("a.xlsx", b"1"))
        self.repo.undo(book.id, 1)
        self.assertEqual(self.repo.update_file(book.id, 1), ("a.xlsx", b"1"))
        self.assertEqual(self.repo.get_update(book.id, 1).file_name, "a.xlsx")

    def test_update_file_missing(self):
        book = self.repo.create_book("N")
        self.repo.apply_update(book.id, "seed", "s", EMPTY)
        with self.assertRaises(VersionNotFound):
            self.repo.update_file(book.id, 1)
        with self.assertRaises(VersionNotFound):
            self.repo.update_file(book.id, 7)

    def test_book_row_counts_and_listing(self):
        book, _ = self.seeded()
        self.repo.apply_update(book.id, "edit", "e", EMPTY)
        self.repo.apply_update(book.id, "edit", "e2", EMPTY)
        self.repo.undo(book.id, 3)
        row = self.repo.get_book(book.id)
        self.assertEqual((row.latest_update, row.updates), (2, 2))
        self.assertEqual([u.seq for u in self.repo.list_updates(book.id)], [3, 2, 1])
        
    def test_books_are_listed_per_owner_newest_first(self):
        users = UserRepository(self.engine)
        user_named(users, "zero")  # the first user takes the unowned Books
        one, two = user_named(users, "one").id, user_named(users, "two").id
        old, new = self.repo.create_book("Old", one), self.repo.create_book("New", one)
        other = self.repo.create_book("Other", two)
        unowned = self.repo.create_book("Unowned")
        self.assertEqual([b.id for b in self.repo.list_books(one)], [new.id, old.id])
        self.assertEqual([b.id for b in self.repo.list_books(two)], [other.id])
        self.assertTrue(self.repo.is_owner(old.id, one))
        for book in (other, unowned):
            self.assertFalse(self.repo.is_owner(book.id, one))

    def test_rename(self):
        book = self.repo.create_book("Old")
        self.assertEqual(self.repo.rename_book(book.id, "New").name, "New")
        self.assertEqual(self.repo.get_book(book.id).name, "New")

    def test_unknown_book(self):
        missing = uuid4()
        for call in (
            lambda: self.repo.get_book(missing),
            lambda: self.repo.rename_book(missing, "x"),
            lambda: self.repo.delete_book(missing),
            lambda: self.repo.apply_update(missing, "seed", "s", EMPTY),
            lambda: self.repo.load_content(missing, 1),
            lambda: self.repo.get_update(missing, 1),
            lambda: self.repo.list_updates(missing),
            lambda: self.repo.undo(missing, 1),
            lambda: self.repo.update_file(missing, 1),
        ):
            with self.assertRaises(BookNotFound):
                call()

    def test_unknown_version(self):
        book = self.repo.create_book("V")
        with self.assertRaises(VersionNotFound):
            self.repo.load_content(book.id, 1)
        with self.assertRaises(VersionNotFound):
            self.repo.get_update(book.id, 1)

    def test_failed_update_rolls_back(self):
        book, content = self.seeded()
        with self.assertRaises(InvalidClosure):
            self.repo.apply_update(book.id, "edit", "e", content, close=Closures(entries=[-1]))
        self.assertEqual(len(self.repo.list_updates(book.id)), 1)
        self.assertEqual(len(self.repo.load_content(book.id, 1).entries), len(content.entries))
        self.assertEqual(len(self.entry_ids(book.id)), len(content.entries))

    def test_delete_book_cascades(self):
        book, _ = self.seeded()
        self.repo.delete_book(book.id)
        with self.assertRaises(BookNotFound):
            self.repo.get_book(book.id)
        with self.engine.connect() as conn:
            for table in (tables.updates, tables.accounts, tables.entries, tables.tickers):
                n = conn.execute(
                    sa.select(sa.func.count()).select_from(table).where(table.c.book_id == book.id)
                ).scalar()
                self.assertEqual(n, 0, table.name)


    def importer_content(self, source="v1"):
        a, r = uuid4(), uuid4()
        return [
            ImporterRecord(uuid4(), "Single", source, a, None),
            ImporterRecord(uuid4(), "Routed", source, None, {"Main": r, "Other": a}),
        ]

    def test_importer_round_trip(self):
        book = self.repo.create_book("Imp")
        importers = self.importer_content()
        self.repo.apply_update(book.id, "importer change", "i", replace(EMPTY, importers=importers))
        self.assertEqual([i for _, i in self.repo.load_rows(book.id).importers], importers)
        self.assertEqual(self.repo.load_content(book.id, 1).importers, importers)

    def test_importer_versioned_and_undone(self):
        book = self.repo.create_book("Imp")
        (single, routed) = self.importer_content()
        self.repo.apply_update(book.id, "importer change", "i", replace(EMPTY, importers=[single]))
        ((row_id, _),) = self.repo.load_rows(book.id).importers
        self.repo.apply_update(
            book.id, "importer change", "j", replace(EMPTY, importers=[replace(single, source="v2")]),
            close=Closures(importers=[row_id]),
        )
        self.assertEqual(self.repo.load_content(book.id, 1).importers[0].source, "v1")
        self.assertEqual(self.repo.load_content(book.id, 2).importers[0].source, "v2")
        self.repo.undo(book.id, 2)
        self.assertEqual(self.repo.load_rows(book.id).importers, [(row_id, single)])

    def test_import_update_records_importer_row(self):
        book = self.repo.create_book("Imp")
        self.repo.apply_update(book.id, "importer change", "i", replace(EMPTY, importers=self.importer_content()))
        ((row_id, _), _) = self.repo.load_rows(book.id).importers
        self.repo.apply_update(book.id, "import", "x", EMPTY, importer_row=row_id)
        with self.engine.connect() as conn:
            got = conn.execute(
                sa.select(tables.updates.c.seq, tables.updates.c.importer_row)
                .where(tables.updates.c.book_id == book.id).order_by("seq")
            ).all()
        self.assertEqual([tuple(r) for r in got], [(1, None), (2, row_id)])

    def test_delete_book_removes_importers(self):
        book = self.repo.create_book("Imp")
        self.repo.apply_update(book.id, "importer change", "i", replace(EMPTY, importers=self.importer_content()))
        self.repo.delete_book(book.id)
        with self.engine.connect() as conn:
            n = conn.execute(
                sa.select(sa.func.count()).select_from(tables.importers).where(tables.importers.c.book_id == book.id)
            ).scalar_one()
        self.assertEqual(n, 0)

    def test_load_rows_matches_load_content(self):
        book, _ = self.seeded()
        rows = self.repo.load_rows(book.id)
        content = self.repo.load_content(book.id, 1)
        self.assertEqual(rows.seq, 1)
        self.assertEqual([r for _, r in rows.entries], content.entries)
        self.assertEqual([r for _, r in rows.accounts], content.accounts)
        self.assertEqual({i: y for _, i, y in rows.tickers}, content.tickers)
        self.assertEqual(len({i for i, _ in rows.entries}), len(rows.entries))

    def test_load_rows_of_empty_book(self):
        rows = self.repo.load_rows(self.repo.create_book("Empty").id)
        self.assertEqual((rows.seq, rows.accounts, rows.entries, rows.tickers), (None, [], [], []))

    def test_stale_expected_latest_writes_nothing(self):
        book, _ = self.seeded()
        with self.assertRaises(StaleUpdate):
            self.repo.apply_update(book.id, "manual edit", "x", EMPTY, expected_latest=99)
        self.assertEqual(len(self.repo.list_updates(book.id)), 1)

    def test_expected_latest_none_for_empty_book(self):
        empty = self.repo.create_book("Empty")
        self.assertEqual(
            self.repo.apply_update(empty.id, "account change", "x", EMPTY, expected_latest=None).seq, 1)
        with self.assertRaises(StaleUpdate):
            self.repo.apply_update(empty.id, "account change", "x", EMPTY, expected_latest=None)


if __name__ == "__main__":
    unittest.main()
