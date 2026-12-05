import unittest
from unittest import mock
from pathlib import Path
import pandas as pd

from personal_finance.books.sheets import workbook_to_sheets
from personal_finance.data import create_accounts, create_holdings, read_workbook
from personal_finance.account import AccountList
from tests.offline_prices import setUpModule, tearDownModule  # noqa: F401

class TestPersonalFinanceData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data_path = Path("data/demo_data.xlsx")
        # Ensure path exists so tests fail gracefully if missing
        if not cls.data_path.exists():
            raise FileNotFoundError(f"Test data not found at {cls.data_path}")
            
    def test_create_holdings(self):
        """Test reading the holdings tab from excel."""
        holdings = create_holdings(workbook_to_sheets(self.data_path))
        self.assertIsNotNone(holdings)
        self.assertIn('isin', holdings.columns)
        self.assertIn('shares', holdings.columns)
        self.assertGreater(len(holdings), 0)

    def test_create_accounts(self):
        """Test account initialization and historical holdings computation."""
        accounts = create_accounts(workbook_to_sheets(self.data_path))
        self.assertIsInstance(accounts, AccountList)
        self.assertGreater(len(accounts), 0)
        
        # No pooled Holdings account: each Investment account values its own trades.
        self.assertNotIn("Holdings", accounts.get_ids())
        investments = [a for a in accounts.values() if a.type == "Investment"]
        self.assertEqual(len(investments), 2)
        for account in investments:
            frame = account.investments
            self.assertIn("valuation", frame.columns)
            self.assertIn("balance", frame.columns)
            self.assertIn("date", frame.columns)
            self.assertFalse(frame["valuation"].isnull().all())
            self.assertFalse(frame["balance"].isnull().all())
        self.assertIsNone(next(a for a in accounts.values() if a.type != "Investment").investments)
        
    def test_read_workbook_once(self):
        """Parsed sheets give the same pipeline sheets as reading from the path."""
        from_sheets = workbook_to_sheets(read_workbook(self.data_path))
        from_path = workbook_to_sheets(self.data_path)
        self.assertEqual(list(from_sheets), list(from_path))
        for name in from_path:
            pd.testing.assert_frame_equal(from_sheets[name], from_path[name])

    def test_calculate_balances(self):
        """Test the merging process across all accounts."""
        accounts = create_accounts(workbook_to_sheets(self.data_path))
        accounts.calculate_balances()
        merged = accounts.merged_balances
        
        self.assertIsNotNone(merged)
        self.assertIn("total", merged.columns)
        self.assertNotIn("Holdings", merged.columns)
        
        # Ensure it creates a daily time series
        self.assertTrue(isinstance(merged.index, pd.DatetimeIndex))
        self.assertGreater(len(merged), 10) # Should have multiple days of data



class OfflinePricesTests(unittest.TestCase):
    def test_demo_workbook_makes_no_price_requests_and_leaves_the_cache_alone(self):
        real = Path("price_cache.csv")
        before = (real.stat().st_mtime_ns, real.stat().st_size) if real.exists() else "absent"
        with mock.patch("personal_finance.holdings.yf.download") as download, \
             mock.patch("personal_finance.holdings.yf.Ticker") as ticker:
            create_accounts(workbook_to_sheets(Path("data/demo_data.xlsx")))
        download.assert_not_called()
        ticker.assert_not_called()
        after = (real.stat().st_mtime_ns, real.stat().st_size) if real.exists() else "absent"
        self.assertEqual(before, after)


if __name__ == '__main__':
    unittest.main()
