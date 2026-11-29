import unittest
from datetime import date
from unittest import mock
from uuid import uuid4

import pandas as pd
from pandas.testing import assert_frame_equal

from personal_finance import data
from personal_finance.books.content import BookContent
from personal_finance.books.seed import content_from_workbook
from personal_finance.books.sheets import content_to_sheets, workbook_to_sheets
from personal_finance.books.version import build_version
from personal_finance.data import (
    create_accounts,
    create_holdings,
    normalize_column_names,
    read_workbook,
)
from personal_finance.summary import active_tickers, compute_summary
from tests.book_fixtures import simple_sheets
from tests.offline_prices import setUpModule, tearDownModule  # noqa: F401

DEMO = "data/demo_data.xlsx"


def _sorted(df):
    return df.sort_values(list(df.columns)).reset_index(drop=True)


class TestBookSheets(unittest.TestCase):
    def test_workbook_to_sheets(self):
        sheets = workbook_to_sheets(DEMO)
        self.assertEqual(8, len(sheets["Accounts"]["Account id"]))
        holdings = sheets["Holdings"]
        self.assertEqual(3, len(holdings))
        self.assertEqual({"DEMO1.L", "DEMO2.L"}, set(holdings["YF name"]))

    def test_parity_with_workbook_pipeline(self):
        direct = create_accounts(workbook_to_sheets(DEMO))
        direct.calculate_balances()
        version = build_version(
            content_from_workbook(read_workbook(DEMO)).content, date.today(), uuid4(), 1
        )
        direct_summary, version_summary = compute_summary(direct), compute_summary(version.accounts)
        for key in ["total_balance", "delta_1y", "total_credit", "unrealized_gains",
                    "debit_accounts", "credit_accounts", "active_accounts", "closed_accounts"]:
            self.assertAlmostEqual(direct_summary[key], version_summary[key], places=6, msg=key)
        assert_frame_equal(direct.merged_balances, version.accounts.merged_balances)

    def test_holdings_frame_matches_the_investment_sheets(self):
        workbook = read_workbook(DEMO)
        tickers = dict(zip(workbook["Tickers"]["ISIN"], workbook["Tickers"]["YF name"]))
        trades = pd.concat(
            [workbook[name] for name in ("Demo Investments", "Example Broker ISA")]
        ).pipe(normalize_column_names)
        trades = trades[trades["type"].isin(["Buy", "Sell"])]
        expected = pd.DataFrame({
            "date": trades["date"],
            "full_name": trades["name"],
            "isin": trades["isin"],
            "yf_name": trades["isin"].map(tickers),
            "shares": trades["shares"].where(trades["type"] == "Buy", -trades["shares"]),
            "price": trades["price"],
        })
        rebuilt = create_holdings(workbook_to_sheets(workbook))
        cols = list(expected.columns)
        assert_frame_equal(_sorted(expected), _sorted(rebuilt[cols]), check_dtype=False)

    def test_missing_ticker_stays_blank(self):
        sheets = read_workbook(DEMO)
        tickers = sheets["Tickers"].copy()
        tickers.loc[tickers["ISIN"] == "XS0000000002", "YF name"] = float("nan")
        sheets["Tickers"] = tickers
        rebuilt = create_holdings(workbook_to_sheets(sheets))
        self.assertTrue(rebuilt["yf_name"].isna().any())
        self.assertNotIn("", rebuilt["yf_name"].tolist())
        # The bond fund has no ticker, so only the world fund is listed ("" would be too).
        self.assertEqual(["DEMO1.L"], active_tickers(rebuilt)[0])

    def test_version_ends_on_as_of(self):
        content = content_from_workbook(simple_sheets()).content
        v = build_version(content, date(2025, 6, 30), uuid4(), 1)
        self.assertEqual(v.accounts.merged_balances.index.max().date(), date(2025, 6, 30))
        self.assertEqual(v.end_date, date(2025, 6, 30))

    def test_entries_after_as_of_are_kept(self):
        content = content_from_workbook(simple_sheets()).content
        v = build_version(content, date(2025, 2, 1), uuid4(), 1)
        self.assertEqual(v.accounts.merged_balances.index.max().date(), date(2025, 3, 1))

    def test_holdings_priced_up_to_as_of(self):
        content = content_from_workbook(read_workbook(DEMO)).content
        with mock.patch(
            "personal_finance.data.get_historical_holdings", wraps=data.get_historical_holdings
        ) as fetch:
            build_version(content, date(2099, 6, 30), uuid4(), 1)
        self.assertEqual(pd.Timestamp(fetch.call_args.kwargs["end_date"]).date(), date(2099, 6, 30))

    def test_empty_content_raises(self):
        with self.assertRaisesRegex(ValueError, "no accounts"):
            build_version(BookContent([], [], {}), date(2025, 1, 1), uuid4(), 1)


if __name__ == "__main__":
    unittest.main()


def _with_empty_account():
    from dataclasses import replace
    content = content_from_workbook(simple_sheets()).content
    first = content.accounts[0]
    empty = replace(first, account_uid=uuid4(), account_id="Empty", position=1)
    return BookContent([*content.accounts, empty], content.entries, content.tickers)


class TestAccountsWithoutEntries(unittest.TestCase):
    def test_account_without_entries_is_skipped(self):
        content = _with_empty_account()
        sheets = content_to_sheets(content)
        self.assertNotIn("Empty", sheets)
        self.assertEqual(list(sheets["Accounts"]["Account id"]), ["Bank A"])
        version = build_version(content, date(2025, 3, 1), uuid4(), 1)
        self.assertEqual(list(version.accounts), ["Bank A"])
        self.assertEqual(list(version.account_uids), ["Bank A"])

    def test_no_entries_anywhere(self):
        content = _with_empty_account()
        content = BookContent(content.accounts, [], content.tickers)
        with self.assertRaises(ValueError) as caught:
            build_version(content, date(2025, 3, 1), uuid4(), 1)
        self.assertEqual(str(caught.exception), "No account has entries yet.")
