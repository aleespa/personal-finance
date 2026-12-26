import unittest
from dataclasses import replace
from datetime import date
from uuid import uuid4

import sqlalchemy as sa

from personal_finance.books.backup import TABLES
from personal_finance.books.content import BookContent, ImporterRecord
from personal_finance.books.repository import BookNotFound, BookRepository, Closures
from personal_finance.books.seed import content_from_workbook
from personal_finance.db import tables
from tests.book_fixtures import investment_sheets
from tests.db_support import reset_database

EMPTY = BookContent(accounts=[], entries=[], tickers={})


def positional(data):
    """Rows of each table with row ids replaced by their position; importer_row likewise."""
    importer_pos = {row["id"]: n for n, row in enumerate(data.tables["importers"])}
    out = {}
    for table in TABLES:
        rows = []
        for n, row in enumerate(data.tables[table]):
            row = {**row, "id": n}
            if table == "updates" and row["importer_row"] is not None:
                row["importer_row"] = importer_pos.get(row["importer_row"])
            rows.append(row)
        out[table] = rows
    return out


class BackupRepositoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = reset_database()
        cls.repo = BookRepository(cls.engine)

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()

    def book_count(self):
        with self.engine.connect() as conn:
            return conn.execute(sa.select(sa.func.count()).select_from(tables.books)).scalar_one()

    def importer(self, account_uid):
        return ImporterRecord(uuid4(), "Card", "def parse(file):\n    pass\n", account_uid, None)

    def importer_row_id(self, book_id):
        with self.engine.connect() as conn:
            return conn.execute(
                sa.select(sa.func.max(tables.importers.c.id)).where(tables.importers.c.book_id == book_id)
            ).scalar_one()

    def importer_rows(self, book_id):
        with self.engine.connect() as conn:
            return dict(conn.execute(
                sa.select(tables.updates.c.seq, tables.updates.c.importer_row)
                .where(tables.updates.c.book_id == book_id)
            ).all())

    def rich_book(self):
        """Seed with a file; importer (2) and an import using it (3), both undone; an edit (4)."""
        content = content_from_workbook(investment_sheets()).content
        book = self.repo.create_book("Rich")
        self.repo.apply_update(book.id, "seed", "s", content, as_of=date(2026, 10, 9), file=("seed.xlsx", b"bytes"))
        uid = content.accounts[0].account_uid
        self.repo.apply_update(book.id, "importer change", "i", replace(EMPTY, importers=[self.importer(uid)]))
        row = self.importer_row_id(book.id)
        self.repo.apply_update(book.id, "import", "imp", EMPTY, file=("card.csv", b"a,b\n1,2\n"), importer_row=row)
        self.repo.undo(book.id, 3)
        self.repo.undo(book.id, 2)
        first_entry = self.repo.load_rows(book.id).entries[0][0]
        self.repo.apply_update(book.id, "edit", "e", EMPTY, close=Closures(entries=[first_entry]))
        return book

    def test_export_contains_every_row(self):
        book = self.rich_book()
        data = self.repo.export_rows(book.id)
        self.assertEqual(data.book["id"], book.id)
        self.assertEqual(data.book["name"], "Rich")
        self.assertEqual([u["seq"] for u in data.tables["updates"]], [1, 2, 3, 4])
        self.assertEqual([u["undone_at"] is not None for u in data.tables["updates"]], [False, True, True, False])
        self.assertEqual(sum(e["valid_to"] == 4 for e in data.tables["entries"]), 1)
        self.assertEqual(data.files, {1: b"bytes", 3: b"a,b\n1,2\n"})
        self.assertNotIn("book_id", data.tables["accounts"][0])
        self.assertNotIn("file_bytes", data.tables["updates"][0])

    def test_restore_is_identical(self):
        book = self.rich_book()
        data = self.repo.export_rows(book.id)
        restored = self.repo.restore(data)
        self.assertNotEqual(restored.id, book.id)
        self.assertEqual((restored.name, restored.created_at), (book.name, book.created_at))
        self.assertEqual(self.repo.list_updates(restored.id), self.repo.list_updates(book.id))
        for seq in (1, 4):
            self.assertEqual(self.repo.load_content(restored.id, seq), self.repo.load_content(book.id, seq))
        for seq in (1, 3):
            self.assertEqual(self.repo.update_file(restored.id, seq), self.repo.update_file(book.id, seq))
        old, new = self.repo.load_rows(book.id), self.repo.load_rows(restored.id)
        for name in ("accounts", "entries", "tickers", "blocks", "importers"):
            strip = lambda rows: [r[1:] for r in rows]  # noqa: E731
            self.assertEqual(strip(getattr(new, name)), strip(getattr(old, name)), name)
        again = self.repo.export_rows(restored.id)
        expected = positional(data)
        expected["updates"][2]["importer_row"] = None  # dangling in the original
        self.assertEqual(positional(again), expected)
        self.assertEqual(again.files, data.files)

    def test_dangling_importer_row_restores_as_null(self):
        restored = self.repo.restore(self.repo.export_rows(self.rich_book().id))
        self.assertIsNone(self.importer_rows(restored.id)[3])

    def test_live_importer_row_is_mapped(self):
        content = content_from_workbook(investment_sheets()).content
        uid = content.accounts[0].account_uid
        book = self.repo.create_book("Live")
        self.repo.apply_update(book.id, "seed", "s", replace(content, importers=[self.importer(uid)]))
        self.repo.apply_update(book.id, "import", "imp", EMPTY, file=("x.csv", b"x"),
                               importer_row=self.importer_row_id(book.id))
        restored = self.repo.restore(self.repo.export_rows(book.id))
        self.assertEqual(self.importer_rows(restored.id)[2], self.importer_row_id(restored.id))
        self.assertNotEqual(self.importer_row_id(restored.id), self.importer_row_id(book.id))

    def test_restore_rolls_back(self):
        data = self.repo.export_rows(self.rich_book().id)
        data.tables["entries"][0]["account_uid"] = None
        before = self.book_count()
        with self.assertRaises(sa.exc.IntegrityError):
            self.repo.restore(data)
        self.assertEqual(self.book_count(), before)

    def test_restore_empty_book(self):
        empty = self.repo.create_book("Empty")
        restored = self.repo.restore(self.repo.export_rows(empty.id))
        self.assertIsNone(restored.latest_update)
        self.assertEqual(self.repo.list_updates(restored.id), [])

        undone = self.repo.create_book("Undone")
        self.repo.apply_update(undone.id, "seed", "s", content_from_workbook(investment_sheets()).content)
        self.repo.undo(undone.id, 1)
        restored = self.repo.restore(self.repo.export_rows(undone.id))
        self.assertIsNone(restored.latest_update)
        self.assertEqual(self.repo.list_updates(restored.id), self.repo.list_updates(undone.id))

    def test_export_unknown_book(self):
        with self.assertRaises(BookNotFound):
            self.repo.export_rows(uuid4())


if __name__ == "__main__":
    unittest.main()
