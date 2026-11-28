import json
import unittest
from pathlib import Path
from unittest import mock

from personal_finance.books.seed import content_from_workbook
from personal_finance.data import read_workbook
from personal_finance.schemas import WorkbookValidationError
from tests.book_fixtures import (
    hand_kept_collision_sheets,
    hand_kept_sheets,
    money_in_out_sheets,
    quantity_sheets,
    sheets_with_extras,
    simple_sheets,
    broker_sheets,
)
from tests.offline_prices import setUpModule, tearDownModule  # noqa: F401

DEMO = Path("data/demo_data.xlsx")


class SeedTests(unittest.TestCase):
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

    def test_broker_holdings_attach_to_existing_entries(self):
        result = content_from_workbook(broker_sheets())
        content = result.content
        trades = [e.trade for e in content.entries if e.trade]
        self.assertEqual(len(trades), 2)
        for trade in trades:
            self.assertEqual((trade.isin, trade.shares, trade.amount), ("XS0000000002", 2.0, 20.0))
        self.assertEqual([a.account_id for a in content.accounts], ["Broker A cash"])
        self.assertEqual(len(content.entries), 2)
        self.assertTrue(result.summary.endswith(
            "2 Holdings rows attached to existing entries, 0 moved to new investment accounts"))

    def test_quantity_column_is_matched(self):
        content = content_from_workbook(quantity_sheets()).content
        self.assertEqual(sum(e.trade is not None for e in content.entries), 2)
        self.assertEqual(len(content.accounts), 1)

    def test_hand_kept_holdings_move_to_new_account(self):
        content = content_from_workbook(hand_kept_sheets()).content
        acc = next(a for a in content.accounts if a.account_id == "Broker B - Stocks")
        self.assertEqual((acc.type, acc.currency, acc.bank), ("Investment", "GBP", "Broker B"))
        entries = [e for e in content.entries if e.account_uid == acc.account_uid]
        self.assertTrue(all(e.balance == 0.0 and e.trade for e in entries))
        self.assertLess(entries[-1].trade.shares, 0)
        self.assertEqual([e.transaction_number for e in entries], [1, 2])

    def test_holdings_without_account_column_go_to_investments(self):
        content = content_from_workbook(read_workbook(DEMO)).content
        self.assertIn("Investments", [a.account_id for a in content.accounts])

    def test_new_account_name_collision(self):
        with self.assertRaisesRegex(WorkbookValidationError, "would create account 'Broker B - Stocks'"):
            content_from_workbook(hand_kept_collision_sheets())

    def test_first_yf_name_per_isin_wins(self):
        content = content_from_workbook(hand_kept_sheets()).content
        self.assertEqual(content.tickers["XS0000000001"], "FUNDA.L")

    def test_validation_messages_unchanged(self):
        sheets = simple_sheets()
        del sheets["Bank A"]
        with self.assertRaisesRegex(WorkbookValidationError, "has no sheet named 'Bank A'"):
            content_from_workbook(sheets)

    def test_no_accounts_or_holdings(self):
        with self.assertRaisesRegex(WorkbookValidationError, "no 'Accounts' or 'Holdings' sheet"):
            content_from_workbook({"Other": simple_sheets()["Bank A"]})

    def test_does_not_fetch_prices(self):
        with mock.patch("personal_finance.holdings.get_historical_holdings") as fetch, \
             mock.patch("personal_finance.data.get_historical_holdings") as fetch2:
            content_from_workbook(read_workbook(DEMO))
        fetch.assert_not_called()
        fetch2.assert_not_called()

    def test_summary(self):
        self.assertRegex(
            content_from_workbook(read_workbook(DEMO)).summary,
            r"^Created from \d+ accounts and \d+ entries; 0 Holdings rows attached",
        )
        self.assertEqual(
            content_from_workbook(simple_sheets()).summary,
            "Created from 1 accounts and 3 entries",
        )
        self.assertTrue(
            content_from_workbook(broker_sheets()).summary.endswith(
                "2 Holdings rows attached to existing entries, 0 moved to new investment accounts"
            )
        )


if __name__ == "__main__":
    unittest.main()
