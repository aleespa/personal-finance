import unittest
from uuid import uuid4

from personal_finance.books.banks import (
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


if __name__ == "__main__":
    unittest.main()
