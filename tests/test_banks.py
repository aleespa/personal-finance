import unittest
from uuid import uuid4

from personal_finance.books.banks import (
    HOLDINGS_COLOR,
    banks_from_accounts,
    check_color,
    check_name,
    default_color,
)
from personal_finance.books.content import BankRecord
from personal_finance.figures.colors import CATEGORICAL


def bank(name, color=CATEGORICAL[0], holdings=False):
    return BankRecord(uuid4(), name, color, holdings)


class BankRuleTests(unittest.TestCase):
    def test_check_name(self):
        existing = bank("northbank")
        self.assertEqual(check_name(" Northbank ", [existing], None), "There is already a bank called northbank.")
        self.assertIsNone(check_name(" Northbank ", [existing], existing.bank_uid))
        self.assertEqual(check_name("  ", [], None), "Bank name is required.")
        self.assertEqual(check_name("holdings", [], None), "'holdings' is a reserved name.")
        self.assertEqual(check_name(" No Bank ", [], None), "'No Bank' is a reserved name.")
        self.assertIsNone(check_name("Westgate Bank", [existing], None))

    def test_check_color(self):
        self.assertIsNone(check_color("#1A2b3C"))
        for bad in ("red", "#12345", "#1234567", "123456"):
            self.assertEqual(check_color(bad), "Colour must look like #1a2b3c.", bad)

    def test_default_color(self):
        self.assertEqual(default_color([]), CATEGORICAL[0])
        self.assertEqual(default_color([bank("A", CATEGORICAL[0]), bank("B", CATEGORICAL[2].upper())]), CATEGORICAL[1])
        self.assertEqual(default_color([bank("Holdings", CATEGORICAL[0], holdings=True)]), CATEGORICAL[0])
        nine = [bank(f"B{i}", CATEGORICAL[i % 8]) for i in range(9)]
        self.assertEqual(default_color(nine), CATEGORICAL[9 % 8])


class BanksFromAccountsTests(unittest.TestCase):
    def rows(self):
        return [
            {"id": 1, "account_id": "Current", "bank": "Northbank", "position": 0, "valid_from": 1, "valid_to": None},
            {"id": 2, "account_id": "Saver", "bank": "Northbank ", "position": 1, "valid_from": 3, "valid_to": None},
            {"id": 3, "account_id": "Card", "bank": "Westgate Bank", "position": 2, "valid_from": 2, "valid_to": 5},
            {"id": 4, "account_id": "Cash", "bank": "", "position": 3, "valid_from": 1, "valid_to": None},
            {"id": 5, "account_id": "Pot", "bank": None, "position": 4, "valid_from": 1, "valid_to": None},
        ]

    def test_banks_from_accounts(self):
        banks, accounts = banks_from_accounts(self.rows(), [1, 2, 3, 5])
        by_name = {b["name"]: b for b in banks}
        self.assertEqual(list(by_name), ["Northbank", "Westgate Bank", "Holdings"])
        north, west, holdings = by_name["Northbank"], by_name["Westgate Bank"], by_name["Holdings"]
        self.assertEqual((north["valid_from"], north["valid_to"], north["color"], north["holdings"]),
                         (1, None, CATEGORICAL[0], False))
        self.assertEqual((west["valid_from"], west["valid_to"], west["color"]), (2, 5, CATEGORICAL[1]))
        self.assertEqual((holdings["valid_from"], holdings["valid_to"], holdings["color"], holdings["holdings"]),
                         (1, None, HOLDINGS_COLOR, True))
        uid = {a["account_id"]: a["bank_uid"] for a in accounts}
        self.assertEqual(uid["Current"], north["bank_uid"])
        self.assertEqual(uid["Saver"], north["bank_uid"])
        self.assertEqual(uid["Card"], west["bank_uid"])
        self.assertIsNone(uid["Cash"])
        self.assertIsNone(uid["Pot"])
        self.assertTrue(all("bank" not in a for a in accounts))
        self.assertEqual(accounts[0]["id"], 1)  # other keys kept

    def test_reserved_names_are_renamed(self):
        rows = [
            {"id": 1, "account_id": "A", "bank": " holdings ", "position": 0, "valid_from": 1, "valid_to": None},
            {"id": 2, "account_id": "B", "bank": "No Bank", "position": 1, "valid_from": 1, "valid_to": None},
            {"id": 3, "account_id": "C", "bank": "Holdings (bank)", "position": 2, "valid_from": 1, "valid_to": None},
        ]
        banks, accounts = banks_from_accounts(rows, [1])
        names = [b["name"] for b in banks if not b["holdings"]]
        self.assertEqual(names, ["holdings (bank) 2", "No Bank (bank)", "Holdings (bank)"])
        for name in names:
            self.assertIsNone(check_name(name, [], None), name)
        by_uid = {b["bank_uid"]: b["name"] for b in banks}
        self.assertEqual([by_uid[a["bank_uid"]] for a in accounts], names)

    def test_banks_from_accounts_without_updates(self):
        banks, _ = banks_from_accounts(self.rows(), [])
        self.assertNotIn("Holdings", [b["name"] for b in banks])


if __name__ == "__main__":
    unittest.main()
