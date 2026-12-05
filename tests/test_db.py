import unittest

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

    def test_schema_matches_tables_and_version_is_head(self):
        engine = reset_database()
        self.addCleanup(engine.dispose)
        with engine.connect() as conn:
            diff = compare_metadata(MigrationContext.configure(conn), metadata)
            version = conn.execute(sa.text("SELECT version_num FROM alembic_version")).scalar()
        self.assertEqual([], diff)
        self.assertEqual("0001", version)

class ResetGuardTests(unittest.TestCase):
    def test_refuses_non_test_database(self):
        # A name that doesn't exist, so a broken guard can't touch real data.
        with self.assertRaisesRegex(
            RuntimeError, r"Refusing to reset database 'pf_guard_probe': its name must end with '_test'"
        ):
            reset_database("postgresql+psycopg://pf:pf@127.0.0.1:5432/pf_guard_probe")


if __name__ == "__main__":
    unittest.main()
