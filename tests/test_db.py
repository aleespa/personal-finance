import unittest
from datetime import date
from uuid import uuid4

import sqlalchemy as sa
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from personal_finance.db.migrate import upgrade
from personal_finance.db.tables import metadata
from tests.db_support import reset_database, test_database_url


class MigrationTests(unittest.TestCase):
    def test_upgrade_creates_tables(self):
        engine = reset_database()
        self.addCleanup(engine.dispose)
        names = set(sa.inspect(engine).get_table_names())
        self.assertLessEqual({"books", "updates", "accounts", "entries", "tickers", "blocks"}, names)

    def test_upgrade_is_idempotent(self):
        engine = reset_database()
        self.addCleanup(engine.dispose)
        upgrade(test_database_url())  # second run must not fail

    def test_schema_matches_tables_and_version_is_0002(self):
        engine = reset_database()
        self.addCleanup(engine.dispose)
        with engine.connect() as conn:
            diff = compare_metadata(MigrationContext.configure(conn), metadata)
            version = conn.execute(sa.text("SELECT version_num FROM alembic_version")).scalar()
        self.assertEqual([], diff)
        self.assertEqual("0002", version)

    def test_migration_adds_assumed_blocks(self):
        engine = reset_database(upgrade_to="0001")
        self.addCleanup(engine.dispose)
        book_id, with_entries, without = uuid4(), uuid4(), uuid4()
        with engine.begin() as conn:
            conn.execute(sa.text("INSERT INTO books (id, name, created_at) VALUES (:b, 'B', now())"), {"b": book_id})
            conn.execute(sa.text(
                "INSERT INTO updates (book_id, seq, kind, summary, created_at, as_of)"
                " VALUES (:b, 1, 'seed', 's', now(), '2026-01-02')"), {"b": book_id})
            for uid, name in ((with_entries, "A"), (without, "B")):
                conn.execute(sa.text(
                    "INSERT INTO accounts (book_id, account_uid, account_id, type, currency, position, valid_from)"
                    " VALUES (:b, :u, :n, 'Current', 'GBP', 0, 1)"), {"b": book_id, "u": uid, "n": name})
            for day, bal in (("2025-01-05 10:30", 1), ("2025-03-20", 2)):
                conn.execute(sa.text(
                    "INSERT INTO entries (book_id, account_uid, date, balance, valid_from)"
                    " VALUES (:b, :u, :d, :x, 1)"), {"b": book_id, "u": with_entries, "d": day, "x": bal})
        upgrade(test_database_url())
        with engine.connect() as conn:
            rows = conn.execute(sa.text(
                "SELECT account_uid, start_date, end_date, assumed, origin_update, valid_from, valid_to"
                " FROM blocks")).all()
        self.assertEqual(
            [(with_entries, date(2025, 1, 5), date(2025, 3, 20), True, 1, 1, None)],
            [tuple(r) for r in rows],
        )

    def test_migration_covers_closed_dates_and_each_account_row(self):
        engine = reset_database(upgrade_to="0001")
        self.addCleanup(engine.dispose)
        book_id, closed, edited, gone = uuid4(), uuid4(), uuid4(), uuid4()

        def account(conn, uid, name, valid_from, valid_to=None, closed_date=None):
            conn.execute(sa.text(
                "INSERT INTO accounts (book_id, account_uid, account_id, type, currency, status, closed_date,"
                " position, valid_from, valid_to)"
                " VALUES (:b, :u, :n, 'Current', 'GBP', :s, :c, 0, :f, :t)"),
                {"b": book_id, "u": uid, "n": name, "s": "Closed" if closed_date else "Active",
                 "c": closed_date, "f": valid_from, "t": valid_to})

        def entry(conn, uid, day, valid_from, valid_to=None):
            conn.execute(sa.text(
                "INSERT INTO entries (book_id, account_uid, date, balance, valid_from, valid_to)"
                " VALUES (:b, :u, :d, 1, :f, :t)"),
                {"b": book_id, "u": uid, "d": day, "f": valid_from, "t": valid_to})

        with engine.begin() as conn:
            conn.execute(sa.text("INSERT INTO books (id, name, created_at) VALUES (:b, 'B', now())"), {"b": book_id})
            for seq in (1, 2):
                conn.execute(sa.text(
                    "INSERT INTO updates (book_id, seq, kind, summary, created_at, as_of)"
                    " VALUES (:b, :s, 'edit', 's', now(), '2026-01-02')"), {"b": book_id, "s": seq})
            # Closed after its last entry: the block reaches the closed date.
            account(conn, closed, "Closed", 1, closed_date=date(2025, 6, 30))
            entry(conn, closed, "2025-01-05", 1)
            entry(conn, closed, "2025-03-20", 1)
            # Renamed in update 2, which also deleted one entry and added another.
            account(conn, edited, "Before", 1, valid_to=2)
            account(conn, edited, "After", 2)
            entry(conn, edited, "2025-01-10", 1)
            entry(conn, edited, "2025-05-01", 1, valid_to=2)
            entry(conn, edited, "2025-02-15", 2)
            # Its only entry was deleted by the update that added this row: no block.
            account(conn, gone, "Gone", 2)
            entry(conn, gone, "2025-04-01", 1, valid_to=2)
        upgrade(test_database_url())
        with engine.connect() as conn:
            rows = conn.execute(sa.text(
                "SELECT account_uid, start_date, end_date, origin_update, valid_from, valid_to FROM blocks"
                " ORDER BY valid_from, start_date")).all()
        self.assertEqual(sorted(
            [tuple(r) for r in rows], key=lambda r: (r[4], r[1], str(r[0]))
        ), sorted([
            (closed, date(2025, 1, 5), date(2025, 6, 30), 1, 1, None),
            (edited, date(2025, 1, 10), date(2025, 5, 1), 1, 1, 2),
            (edited, date(2025, 1, 10), date(2025, 2, 15), 2, 2, None),
        ], key=lambda r: (r[4], r[1], str(r[0]))))


class ResetGuardTests(unittest.TestCase):
    def test_refuses_non_test_database(self):
        # A name that doesn't exist, so a broken guard can't touch real data.
        with self.assertRaisesRegex(
            RuntimeError, r"Refusing to reset database 'pf_guard_probe': its name must end with '_test'"
        ):
            reset_database("postgresql+psycopg://pf:pf@127.0.0.1:5432/pf_guard_probe")


if __name__ == "__main__":
    unittest.main()
