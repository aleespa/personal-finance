import unittest
import uuid
from datetime import date
from pathlib import Path

import pandas as pd

from personal_finance.account_stats import account_stats
from personal_finance.books.content import BlockRecord
from personal_finance.books.sheets import workbook_to_sheets
from personal_finance.data import create_accounts, create_holdings
from tests.offline_prices import setUpModule, tearDownModule  # noqa: F401


def sheets():
    """Three accounts whose facts can be worked out by hand. Data ends 2025-07-01."""
    return {
        "Accounts": pd.DataFrame([
            {"Account id": "Main", "Bank": "Northbank", "Account number": 12345678,
             "Type": "Current", "Currency": "GBP", "Closed date": None},
            {"Account id": "Card", "Bank": "Cardco", "Account number": None,
             "Type": "Credit Card", "Currency": "GBP", "Closed date": None},
            {"Account id": "Old", "Bank": "Northbank", "Account number": "GB-0099",
             "Type": "Savings", "Currency": "GBP", "Closed date": "01/04/2025"},
        ]),
        # 15 Jan has two entries; the later transaction number is the day's close.
        "Main": pd.DataFrame({
            "Date": ["01/01/2025", "15/01/2025", "15/01/2025", "01/03/2025", "01/06/2025"],
            "Balance": [100.0, 300.0, 250.0, 50.0, 400.0],
            "Transaction number": [1, 2, 3, 4, 5],
        }),
        "Card": pd.DataFrame({
            "Date": ["01/01/2025", "01/02/2025", "01/07/2025"],
            "Balance": [0.0, -500.0, -100.0],
            "Transaction number": [1, 2, 3],
        }),
        "Old": pd.DataFrame({
            "Date": ["01/01/2025", "01/03/2025"],
            "Balance": [1000.0, 0.0],
            "Transaction number": [1, 2],
        }),
    }


UID = uuid.uuid4()


def blk(start, end):
    return BlockRecord(UID, date.fromisoformat(start), date.fromisoformat(end))


def coverage(**overrides):
    base = {
        "Main": [blk("2025-01-01", "2025-07-01")],
        "Card": [blk("2025-01-01", "2025-07-01")],
        "Old": [blk("2025-01-01", "2025-03-01")],
    }
    base.update(overrides)
    return base


def stats(end_date=date(2025, 7, 1), cov=None):
    accounts = create_accounts(sheets())
    accounts.calculate_balances()
    cov = coverage() if cov is None else cov
    return {row["id"]: row for row in account_stats(accounts, coverage=cov, end_date=end_date)}


class AccountStatsTests(unittest.TestCase):
    def test_entries_and_dates(self):
        main = stats()["Main"]
        self.assertEqual(main["entries"], 5)
        self.assertEqual(main["first_entry"], date(2025, 1, 1))
        self.assertEqual(main["last_entry"], date(2025, 6, 1))
        self.assertEqual(main["account_number"], "5678")

    def test_balance_range_and_steps(self):
        main = stats()["Main"]
        self.assertEqual(main["lowest"], {"value": 50.0, "date": date(2025, 3, 1)})
        self.assertEqual(main["highest"], {"value": 400.0, "date": date(2025, 6, 1)})
        # Steps: +200, -50 (same day), -200, +350.
        self.assertEqual(main["largest_increase"], {"value": 350.0, "date": date(2025, 6, 1)})
        self.assertEqual(main["largest_decrease"], {"value": -200.0, "date": date(2025, 3, 1)})

    def test_changes_use_the_daily_balance(self):
        main = stats()["Main"]
        self.assertEqual(main["balance"], 400.0)
        self.assertEqual(main["change_1m"], 0.0)  # unchanged since 1 June
        self.assertEqual(main["change_12m"], 400.0)  # didn't exist a year earlier
        self.assertEqual(main["change_ytd"], 400.0)
        # Weekly points over the last year, or over the history if shorter.
        self.assertEqual(len(main["trend"]), 27)
        self.assertEqual(main["trend"][-1], 400.0)

    def test_share_of_assets_skips_debts(self):
        rows = stats()
        self.assertEqual(rows["Main"]["share_of_assets"], 1.0)
        self.assertIsNone(rows["Card"]["share_of_assets"])
        self.assertIsNone(rows["Card"]["account_number"])
        self.assertEqual(rows["Old"]["account_number"], "0099")

    def test_stats_flags(self):
        rows = stats(cov=coverage(
            Main=[blk("2025-01-01", "2025-03-31"), blk("2025-05-01", "2025-07-01")],  # gap only
            Card=[blk("2025-01-01", "2025-06-30")],  # behind only
            Old=[blk("2025-01-01", "2025-03-01"), blk("2025-03-11", "2025-03-20")],
        ))
        main = rows["Main"]
        self.assertEqual((main["gaps"], main["gap_days"], main["flag"]), (1, 30, "gaps"))
        self.assertEqual(main["covered_through"], date(2025, 7, 1))
        card = rows["Card"]
        self.assertEqual((card["gaps"], card["flag"], card["covered_through"]), (0, "behind", date(2025, 6, 30)))
        # Closed accounts are never flagged, but still report their facts.
        old = rows["Old"]
        self.assertEqual((old["gaps"], old["gap_days"], old["flag"]), (1, 9, None))
        both = stats(cov=coverage(Main=[
            blk("2025-01-01", "2025-02-01"), blk("2025-03-01", "2025-06-01")]))["Main"]
        self.assertEqual(both["flag"], "gaps_behind")
        self.assertIsNone(stats()["Main"]["flag"])

    def test_account_without_blocks_has_no_coverage_facts(self):
        main = stats(cov=coverage(Main=[]))["Main"]
        self.assertIsNone(main["covered_through"])
        self.assertEqual((main["gaps"], main["gap_days"], main["flag"]), (0, 0, None))

    def test_closed_account_age_stops_at_closing(self):
        old = stats()["Old"]
        self.assertEqual(old["closed_date"], date(2025, 4, 1))
        self.assertAlmostEqual(old["age_years"], 90 / 365.25)
        self.assertEqual(old["balance"], 0.0)


class InvestmentAccountTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        workbook = workbook_to_sheets(Path("data/demo_data.xlsx"))
        cls.trades = create_holdings(workbook)
        cls.accounts = create_accounts(workbook)
        cls.accounts.calculate_balances()
        cls.rows = {r["id"]: r for r in account_stats(cls.accounts)}

    def test_no_holdings_row(self):
        self.assertNotIn("Holdings", self.rows)

    def test_balance_includes_the_accounts_shares(self):
        for name in ("Demo Investments", "Example Broker ISA"):
            with self.subTest(account=name):
                daily = self.accounts.merged_balances[name]
                self.assertAlmostEqual(self.rows[name]["balance"], float(daily.iloc[-1]))

    def test_a_buy_is_not_a_fall(self):
        # Buying moves cash into shares: the account's value doesn't drop on a buy day.
        for name in ("Demo Investments", "Example Broker ISA"):
            buys = set(self.trades.loc[(self.trades["account"] == name) & (self.trades["shares"] > 0), "date"]
                       .dt.normalize().dt.date)
            down = self.rows[name]["largest_decrease"]
            with self.subTest(account=name):
                self.assertTrue(down is None or down["date"] not in buys, down)


class SameDayInvestmentTests(unittest.TestCase):
    """A deposit and a buy on the same day (the usual broker pattern)."""

    @classmethod
    def setUpClass(cls):
        from datetime import date as day
        from uuid import uuid4

        from personal_finance.books.seed import content_from_workbook
        from personal_finance.books.version import build_version

        nan = float("nan")
        sheet = pd.DataFrame({
            "Date": ["02/01/2025", "03/01/2025", "03/01/2025"], "Transaction number": [1, 2, 3],
            "Type": ["Deposit", "Deposit", "Buy"], "ISIN": [nan, nan, "XS0000000002"],
            "Name": [nan, nan, "Demo Fund 2"], "Shares": [nan, nan, 10.0], "Price": [nan, nan, 100.0],
            "Amount": [500.0, 1000.0, 1000.0], "Balance": [500.0, 1500.0, 500.0],
        })
        accounts = pd.DataFrame([{"Account id": "Broker", "Bank": "Demo Broker", "Type": "Investment",
                                  "Currency": "GBP", "Covered from": "01/01/2025", "Covered to": "31/01/2025"}])
        sheets = {"Accounts": accounts, "Broker": sheet,
                  "Tickers": pd.DataFrame({"ISIN": ["XS0000000002"], "YF name": ["DEMO2.L"]})}
        content = content_from_workbook(sheets).content
        version = build_version(content, day(2025, 1, 31), uuid4(), 1)
        cls.row = account_stats(version.accounts)[0]

    def test_values_are_end_of_day_cash_plus_shares(self):
        self.assertEqual(self.row["entries"], 3)
        self.assertAlmostEqual(self.row["balance"], 1500.0)
        self.assertAlmostEqual(self.row["highest"]["value"], 1500.0)
        self.assertAlmostEqual(self.row["lowest"]["value"], 500.0)
        self.assertAlmostEqual(self.row["largest_increase"]["value"], 1000.0)
        # The buy is not a fall: the only day-to-day step is the +1000.
        self.assertGreaterEqual(self.row["largest_decrease"]["value"], 0.0)


if __name__ == "__main__":
    unittest.main()
