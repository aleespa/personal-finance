import datetime
import json
import unittest
from unittest import mock

import pandas as pd

from personal_finance.books.seed import content_from_workbook
from personal_finance.data import read_workbook
from personal_finance.schemas import WorkbookValidationError
from personal_finance.books.content import TradeDetails
from tests.book_fixtures import (
    investment_sheets,
    money_in_out_sheets,
    sheets_with_extras,
    simple_sheets,
)
from tests.offline_prices import setUpModule, tearDownModule  # noqa: F401

DEMO = "data/demo_data.xlsx"

class SeedTests(unittest.TestCase):
    def test_blocks_from_coverage_columns(self):
        content = content_from_workbook(simple_sheets()).content
        self.assertEqual(len(content.blocks), 1)
        block = content.blocks[0]
        self.assertEqual(block.account_uid, content.accounts[0].account_uid)
        self.assertEqual((block.start, block.end, block.assumed),
                         (datetime.date(2025, 1, 1), datetime.date(2025, 3, 1), False))

    def test_covered_from_after_covered_to(self):
        sheets = simple_sheets()
        sheets["Accounts"]["Covered from"] = ["02/03/2025"]
        with self.assertRaisesRegex(
            WorkbookValidationError,
            r"Sheet 'Accounts' has 'Covered from' after 'Covered to' in Excel row\(s\) 2\.",
        ):
            content_from_workbook(sheets)

    def test_closed_after_covered_to(self):
        sheets = simple_sheets()
        sheets["Accounts"]["Covered to"] = ["01/02/2025"]
        sheets["Bank A"] = sheets["Bank A"].iloc[:2]
        sheets["Accounts"]["Closed date"] = ["01/03/2025"]
        with self.assertRaisesRegex(
            WorkbookValidationError,
            r"Sheet 'Accounts' has a 'Closed date' after 'Covered to' in Excel row\(s\) 2\.",
        ):
            content_from_workbook(sheets)

    def test_missing_coverage_columns(self):
        sheets = simple_sheets()
        sheets["Accounts"] = sheets["Accounts"].drop(columns=["Covered from", "Covered to"])
        with self.assertRaisesRegex(
            WorkbookValidationError,
            r"Sheet 'Accounts' has problems:\n- missing required column\(s\) 'Covered from', 'Covered to'",
        ):
            content_from_workbook(sheets)
        sheets = simple_sheets()
        sheets["Accounts"] = sheets["Accounts"].drop(columns=["Covered to"])
        with self.assertRaisesRegex(WorkbookValidationError, r"column\(s\) 'Covered to'$"):
            content_from_workbook(sheets)

    def test_blank_coverage_cell(self):
        sheets = simple_sheets()
        sheets["Accounts"]["Covered to"] = [None]
        with self.assertRaisesRegex(
            WorkbookValidationError, r"'Covered to' is blank in Excel row\(s\) 2"
        ):
            content_from_workbook(sheets)

    def test_accounts_and_entries(self):
        result = content_from_workbook(simple_sheets())
        self.assertEqual([a.account_id for a in result.content.accounts], ["Bank A"])
        self.assertEqual([e.balance for e in result.content.entries], [100.0, 150.0, 120.0])
        self.assertEqual([e.amount for e in result.content.entries], [100.0, 50.0, -30.0])

    def test_raw_row_is_json_safe(self):
        entry = content_from_workbook(sheets_with_extras()).content.entries[0]
        json.dumps(entry.raw)
        self.assertEqual(entry.raw["time"], "09:30:00")
        self.assertIsNone(entry.raw["notes"])
        self.assertEqual(entry.external_id, "AT123")

    def test_money_in_out_amount(self):
        entries = content_from_workbook(money_in_out_sheets()).content.entries
        self.assertEqual([e.amount for e in entries], [924.0, -8.5])

    def test_validation_messages_unchanged(self):
        sheets = simple_sheets()
        del sheets["Bank A"]
        with self.assertRaisesRegex(WorkbookValidationError, "has no sheet named 'Bank A'"):
            content_from_workbook(sheets)


    def test_does_not_fetch_prices(self):
        with mock.patch("personal_finance.holdings.get_historical_holdings") as fetch, \
             mock.patch("personal_finance.data.get_historical_holdings") as fetch2:
            content = content_from_workbook(read_workbook(DEMO)).content
        fetch.assert_not_called()
        fetch2.assert_not_called()
        self.assertEqual(3, sum(e.trade is not None for e in content.entries))

    def test_no_accounts_sheet(self):
        with self.assertRaisesRegex(WorkbookValidationError, "The workbook has no 'Accounts' sheet."):
            content_from_workbook({"Tickers": investment_sheets()["Tickers"]})

    def test_holdings_sheet_rejected(self):
        sheets = simple_sheets()
        sheets["Holdings"] = pd.DataFrame({"Date": ["01/01/2025"]})
        with self.assertRaises(WorkbookValidationError) as ctx:
            content_from_workbook(sheets)
        self.assertEqual(
            str(ctx.exception),
            "The 'Holdings' sheet is no longer read. Put each trade in its investment "
            "account's sheet (Type Buy or Sell) and list its ISIN in a 'Tickers' sheet.",
        )

    def test_investment_entries(self):
        entries = content_from_workbook(investment_sheets()).content.entries
        self.assertEqual([e.amount for e in entries], [1000, -400, 5, 110, 1, -2, -50])
        self.assertEqual([e.date.day for e in entries], [2, 10, 20, 5, 10, 1, 15])
        self.assertEqual(
            [e.description for e in entries],
            ["Deposit", "Demo Fund 2", "Dividend", "Demo Fund 2", "Interest", "Fee", "Withdrawal"],
        )
        self.assertEqual(entries[0].raw["type"], "Deposit")
        self.assertEqual(entries[1].raw["type"], "Buy")

    def test_trades_only_on_buy_sell(self):
        entries = content_from_workbook(investment_sheets()).content.entries
        self.assertEqual(sum(e.trade is not None for e in entries), 2)
        self.assertEqual(entries[1].trade,
                         TradeDetails("XS0000000002", "Demo Fund 2", "Buy", 4.0, 100.0, 400.0))
        sell = entries[3].trade
        self.assertEqual((sell.type, sell.shares, sell.amount), ("Sell", -1.0, 110.0))

    def test_dividend_isin_kept_as_extra_data(self):
        dividend = content_from_workbook(investment_sheets()).content.entries[2]
        self.assertIsNone(dividend.trade)
        self.assertEqual(dividend.raw["isin"], "XS0000000002")

    def test_tickers_from_sheet(self):
        sheets = investment_sheets()
        self.assertEqual(content_from_workbook(sheets).content.tickers, {"XS0000000002": "DEMO2.L"})
        sheets["Tickers"] = pd.DataFrame(
            {"ISIN": ["XS0000000002", "XS0000000003"], "YF name": ["DEMO2.L", None]}
        )
        self.assertEqual(content_from_workbook(sheets).content.tickers, {"XS0000000002": "DEMO2.L"})

    def test_traded_isin_missing_from_tickers(self):
        sheets = investment_sheets()
        sheets["Tickers"] = pd.DataFrame({"ISIN": ["XS0000000009"], "YF name": ["OTHER.L"]})
        with self.assertRaises(WorkbookValidationError) as ctx:
            content_from_workbook(sheets)
        for part in ("Sheet 'Broker'", "XS0000000002", "'Tickers'"):
            self.assertIn(part, str(ctx.exception))

    def test_trades_without_tickers_sheet(self):
        sheets = investment_sheets()
        del sheets["Tickers"]
        with self.assertRaises(WorkbookValidationError) as ctx:
            content_from_workbook(sheets)
        for part in ("Sheet 'Broker'", "XS0000000002", "'Tickers'"):
            self.assertIn(part, str(ctx.exception))

    def test_isins_are_normalised(self):
        sheets = investment_sheets()
        sheets["Broker"].loc[1, "ISIN"] = " xs0000000002"
        content = content_from_workbook(sheets).content
        self.assertEqual(content.entries[1].trade.isin, "XS0000000002")

    def test_investment_block_from_coverage_columns(self):
        block = content_from_workbook(investment_sheets()).content.blocks[0]
        self.assertEqual((block.start, block.end),
                         (datetime.date(2025, 1, 1), datetime.date(2025, 3, 31)))

    def test_summary(self):
        self.assertEqual(content_from_workbook(investment_sheets()).summary,
                         "Created from 1 accounts and 7 entries, 2 trades")
        self.assertEqual(content_from_workbook(simple_sheets()).summary,
                         "Created from 1 accounts and 3 entries")


if __name__ == "__main__":
    unittest.main()
