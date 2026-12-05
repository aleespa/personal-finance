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
    create_holdings,
    normalize_column_names,
    read_workbook,
)
from personal_finance.summary import active_tickers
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

    def test_version_matches_the_raw_workbook(self):
        """The version agrees with balances and trades read straight from the workbook."""
        workbook = {name: normalize_column_names(df) for name, df in read_workbook(DEMO).items()}
        ids = [str(i) for i in workbook["Accounts"]["account_id"]]
        version = build_version(
            content_from_workbook(read_workbook(DEMO)).content, date.today(), uuid4(), 1
        )
        merged = version.accounts.merged_balances
        self.assertEqual(ids, list(version.accounts))
        for account_id in ids:
            with self.subTest(account=account_id):
                sheet = workbook[account_id].dropna(how="all")
                sheet = sheet.assign(date=pd.to_datetime(sheet["date"], dayfirst=True))
                last = sheet.sort_values(["date", "transaction_number"]).iloc[-1]
                frame = version.accounts[account_id].investments
                invested = 0.0 if frame is None else float(
                    frame.set_index("date")["balance"].loc[:last["date"]].iloc[-1]
                )
                self.assertAlmostEqual(merged.loc[last["date"], account_id], last["balance"] + invested, places=6)

        # Average-cost basis of each account's trades left on the books, worked out by hand.
        def cost_basis(trades):
            cost, shares = {}, {}
            for _, t in trades[trades["type"].isin(["Buy", "Sell"])].sort_values("date").iterrows():
                held, basis = shares.get(t["isin"], 0.0), cost.get(t["isin"], 0.0)
                if t["type"] == "Buy":
                    shares[t["isin"]], cost[t["isin"]] = held + t["shares"], basis + t["shares"] * t["price"]
                else:
                    shares[t["isin"]], cost[t["isin"]] = held - t["shares"], basis * (1 - t["shares"] / held)
            return sum(cost.values())

        both = cost_basis(pd.concat([workbook["Demo Investments"], workbook["Example Broker ISA"]]))
        self.assertAlmostEqual(both, 981.107368 * 3.9751 + 300.0, places=6)
        self.assertNotIn("Holdings", merged.columns)
        for name in ("Demo Investments", "Example Broker ISA"):
            with self.subTest(investment=name):
                sheet = workbook[name].dropna(how="all")
                sheet = sheet.assign(date=pd.to_datetime(sheet["date"], dayfirst=True))
                cash = sheet.sort_values(["date", "transaction_number"]).iloc[-1]["balance"]
                # The account's balance is its cash plus the cost basis of its own shares.
                self.assertAlmostEqual(merged[name].iloc[-1], cash + cost_basis(sheet), places=6)

    def test_combined_investments_sum_the_accounts(self):
        version = build_version(
            content_from_workbook(read_workbook(DEMO)).content, date.today(), uuid4(), 1
        )
        names = ("Demo Investments", "Example Broker ISA")
        per_account = sum(version.accounts[n].investments["balance"].iloc[-1] for n in names)
        self.assertAlmostEqual(version.investments["balance"].iloc[-1], per_account, places=6)
        self.assertEqual(set(version.holdings["account"]), set(names))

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
