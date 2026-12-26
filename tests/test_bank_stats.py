import unittest
from dataclasses import replace
from datetime import date
from uuid import uuid4

import pandas as pd

from personal_finance.api.main import create_app
from personal_finance.bank_stats import bank_rows
from personal_finance.books.content import AccountRecord, BankRecord
from personal_finance.books.seed import content_from_workbook
from personal_finance.books.version import build_version
from tests.auth_client import signed_in_client
from tests.book_fixtures import investment_sheets
from tests.db_support import reset_database, test_database_url
from tests.offline_prices import setUpModule, tearDownModule  # noqa: F401


def sheets():
    def account(account_id, bank, start, end, status=None, closed=None):
        return {"Account id": account_id, "Bank": bank, "Type": "Current", "Currency": "GBP",
                "Covered from": start, "Covered to": end, "Status": status, "Closed date": closed}

    def balances(*rows):
        return pd.DataFrame({"Date": [d for d, _ in rows], "Balance": [b for _, b in rows],
                             "Transaction number": [1] * len(rows)})

    investment = investment_sheets()
    accounts = pd.DataFrame([
        account("Current", "Northbank", "01/01/2024", "01/06/2025"),
        account("Saver", "Northbank", "01/01/2024", "01/06/2024", "Closed", "01/06/2024"),
        account("Card", "Westgate Bank", "01/03/2025", "01/06/2025"),
        account("Cash", None, "01/01/2024", "01/06/2025"),
    ])
    return {
        "Accounts": pd.concat([accounts, investment["Accounts"]], ignore_index=True),
        "Current": balances(("01/01/2024", 100.0), ("01/06/2025", 300.0)),
        "Saver": balances(("01/01/2024", 50.0), ("01/06/2024", 0.0)),
        "Card": balances(("01/03/2025", -20.0)),
        "Cash": balances(("01/01/2024", 10.0)),
        "Broker": investment["Broker"],
        "Tickers": investment["Tickers"],
    }


class BankStatsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        content = content_from_workbook(sheets()).content
        north = next(b for b in content.banks if b.name == "Northbank")
        harbor = BankRecord(uuid4(), "Harbor", north.color)  # same colour as Northbank
        empty = AccountRecord(uuid4(), "Harbor Saver", harbor.bank_uid, None, "Savings", "GBP", "Active", None, 9)
        spare = AccountRecord(uuid4(), "North Spare", north.bank_uid, None, "Savings", "GBP", "Active", None, 10)
        content = replace(content, accounts=[*content.accounts, empty, spare], banks=[*content.banks, harbor])
        cls.version = build_version(content, date(2025, 6, 1), uuid4(), 1)
        cls.rows = {r["name"]: r for r in bank_rows(cls.version)}

    def test_rows_and_order(self):
        self.assertEqual(set(self.rows), {"Northbank", "Westgate Bank", "Demo Broker", "No bank", "Harbor"})
        self.assertEqual(list(self.rows)[-1], "Harbor")

    def test_northbank(self):
        north = self.rows["Northbank"]
        # Accounts without entries count too, as in Manage accounts.
        self.assertEqual((north["accounts"], north["closed_accounts"]), (3, 1))
        self.assertAlmostEqual(north["balance"], 300.0)
        self.assertAlmostEqual(north["delta_1y"], 200.0)
        self.assertEqual(north["first_entry"], date(2024, 1, 1))
        self.assertEqual(north["transactions"], 4)
        self.assertTrue(north["editable"])
        self.assertIsNotNone(north["bank_uid"])

    def test_account_list_in_manage_order(self):
        self.assertEqual(self.rows["Northbank"]["account_list"], [
            {"id": "Current", "balance": 300.0, "closed": False},
            {"id": "Saver", "balance": 0.0, "closed": True},
            # No entries yet: listed, without a balance.
            {"id": "North Spare", "balance": None, "closed": False},
        ])
        self.assertEqual(self.rows["Harbor"]["account_list"], [{"id": "Harbor Saver", "balance": None, "closed": False}])
        self.assertEqual([a["id"] for a in self.rows["No bank"]["account_list"]], ["Cash"])

    def test_share_of_the_positive_total(self):
        positive = sum(r["balance"] for r in self.rows.values() if r["balance"] > 0)
        self.assertAlmostEqual(self.rows["Northbank"]["share"], 300.0 / positive)
        self.assertAlmostEqual(sum(r["share"] or 0 for r in self.rows.values()), 1.0)
        self.assertIsNone(self.rows["Westgate Bank"]["share"])  # negative
        self.assertIsNone(self.rows["Harbor"]["share"])  # no balance

    def test_delta_null_without_history(self):
        self.assertIsNone(self.rows["Westgate Bank"]["delta_1y"])
        self.assertAlmostEqual(self.rows["Westgate Bank"]["balance"], -20.0)

    def test_broker_counts_its_shares(self):
        broker = self.cls_version_account("Broker")
        self.assertAlmostEqual(self.rows["Demo Broker"]["balance"], float(broker.balance["Broker"].iloc[-1]))
        invested = float(broker.investments["balance"].iloc[-1])
        cash = float(broker.transactions.sort_values("date")["balance"].iloc[-1])
        self.assertAlmostEqual(self.rows["Demo Broker"]["balance"], cash + invested)
        self.assertEqual(self.rows["Demo Broker"]["transactions"], len(broker.transactions))

    def cls_version_account(self, name):
        return self.version.accounts[name]

    def test_no_bank_row(self):
        row = self.rows["No bank"]
        self.assertEqual((row["bank_uid"], row["editable"], row["color"]), (None, False, "#898781"))
        self.assertAlmostEqual(row["balance"], 10.0)

    def test_bank_without_entries_listed_last_with_zeros(self):
        harbor = self.rows["Harbor"]
        self.assertEqual((harbor["accounts"], harbor["balance"], harbor["transactions"]), (1, 0.0, 0))
        self.assertIsNone(harbor["delta_1y"])
        self.assertIsNone(harbor["first_entry"])

    def test_duplicate_color_flag(self):
        self.assertTrue(self.rows["Northbank"]["duplicate_color"])
        self.assertTrue(self.rows["Harbor"]["duplicate_color"])
        self.assertFalse(self.rows["Westgate Bank"]["duplicate_color"])


class BanksEndpointTests(unittest.TestCase):
    def test_versions_banks(self):
        reset_database().dispose()
        app = create_app(frontend_dir=None, database_url=test_database_url())
        self.addCleanup(app.state.books.engine.dispose)
        client = signed_in_client(app)
        with open("data/demo_data.xlsx", "rb") as f:
            book = client.post("/api/books/from-workbook", files={"file": ("demo.xlsx", f.read())}).json()["id"]
        r = client.get(f"/api/books/{book}/versions/1/banks")
        self.assertEqual(r.status_code, 200, r.text)
        rows = r.json()["rows"]
        self.assertTrue(rows)
        self.assertEqual(set(rows[0]), {"bank_uid", "name", "color", "editable", "accounts", "closed_accounts",
                                        "balance", "delta_1y", "first_entry", "transactions", "duplicate_color",
                                    "share", "account_list"})


if __name__ == "__main__":
    unittest.main()
