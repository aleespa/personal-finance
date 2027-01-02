"""The assistant prompt: its examples run, and its facts match the code."""
import unittest
from pathlib import Path
from uuid import uuid4

from personal_finance.books.content import AccountRecord
from personal_finance.books.edit_importers import check_source
from personal_finance.books.imports import output_problems
from personal_finance.books.seed import _OUTFLOWS
from personal_finance.imports import pf_import
from personal_finance.imports.prompt import CASH_EXAMPLE, INVESTMENT_EXAMPLE, build_prompt
from personal_finance.imports.run import TIMEOUT_SECONDS, run_script
from personal_finance.schemas import INVESTMENT_TYPES

CASH_FILE = (
    "Demo Bank\nStatement\nAugust\nDate,Details,Paid in,Paid out,Balance\n"
    '03/08/2026,Corner  Cafe,,"£1,000.50",99.50\n'
    '02/08/2026,Salary,"1,000.00",,1100.00\n02/08/2026,Opening gift,100,,100.00\n'
)
INVESTMENT_FILE = (
    "Time,Action,ISIN,Investment,Quantity,Price per share,Total\n"
    "2026-08-01 09:00:00,Top-up,,,,,100.00\n"
    "2026-08-02 09:00:00,Purchase,XX0000000001,Demo Fund,2,10,-20.00\n"
    "2026-08-03 09:00:00,Sale,XX0000000001,Demo Fund,1,11,11.00\n"
)
VARIANTS = [(c, r) for c in ("cash", "investment", "both") for r in (False, True)]


class ImportPromptTests(unittest.TestCase):
    def run_example(self, source, text, type_):
        self.assertEqual(check_source(source), [])
        frame = run_script(source, "export.csv", text.encode())
        account = AccountRecord(uuid4(), "Main", None, None, type_, "GBP", None, None, 0)
        self.assertEqual(
            output_problems(frame, account.account_uid, None, {account.account_uid: account}), [])
        return frame

    def test_cash_example_runs(self):
        frame = self.run_example(CASH_EXAMPLE, CASH_FILE, "Current")
        self.assertEqual(frame["Amount"].tolist(), [100.0, 1000.0, -1000.5])
        self.assertEqual(frame["Description"].tolist(), ["Opening gift", "Salary", "Corner Cafe"])

    def test_investment_example_runs(self):
        frame = self.run_example(INVESTMENT_EXAMPLE, INVESTMENT_FILE, "Investment")
        self.assertEqual(frame["Type"].tolist(), ["Deposit", "Buy", "Sell"])
        self.assertEqual(frame["Amount"].tolist(), [100.0, 20.0, 11.0])

    def test_every_variant_has_the_helper_and_the_limits(self):
        helper = Path(pf_import.__file__).read_text(encoding="utf-8").strip()
        for content, routed in VARIANTS:
            with self.subTest(content=content, routed=routed):
                prompt = build_prompt(content, routed)
                self.assertIn(helper, prompt)
                self.assertIn(f"within {TIMEOUT_SECONDS} seconds", prompt)
                self.assertEqual("No column called Account" in prompt, not routed)
                self.assertEqual("- Account (required)" in prompt, routed)
                self.assertEqual("positive for money in" in prompt, content != "investment")
                self.assertEqual("These columns must all exist" in prompt, content != "cash")

    def test_investment_facts_match_the_code(self):
        prompt = build_prompt("investment", False)
        self.assertIn(f"Type is one of: {', '.join(INVESTMENT_TYPES)}.", prompt)
        self.assertEqual(_OUTFLOWS, {"Buy", "Withdrawal", "Fee"})
        self.assertIn("Buy, Withdrawal and Fee", prompt)


if __name__ == "__main__":
    unittest.main()
