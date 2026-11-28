import unittest

import sqlalchemy as sa

from personal_finance.db.migrate import upgrade
from tests.db_support import reset_database, test_database_url


class MigrationTests(unittest.TestCase):
    def test_upgrade_creates_tables(self):
        engine = reset_database()
        names = set(sa.inspect(engine).get_table_names())
        self.assertLessEqual({"books", "updates", "accounts", "entries", "tickers"}, names)

    def test_upgrade_is_idempotent(self):
        reset_database()
        upgrade(test_database_url())  # second run must not fail


if __name__ == "__main__":
    unittest.main()
