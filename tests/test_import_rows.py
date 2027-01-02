import unittest
from uuid import uuid4

import pandas as pd

from personal_finance.books.content import AccountRecord, ImporterRecord
from personal_finance.books.import_rows import ImportProblems, split_output
from personal_finance.imports.run import run_script
from tests import import_fixtures as fx


def account(account_id, type_="Current"):
    return AccountRecord(uuid4(), account_id, "Demo Bank", None, type_, "GBP", None, None, 0)


def importer(account_uid=None, routes=None):
    return ImporterRecord(uuid4(), "Demo", "", account_uid, routes)


def day(text):
    return pd.Timestamp(text)


def run(fixture):
    (name, content), source = fixture()
    return run_script(source, name, content)


class SplitTestCase(unittest.TestCase):
    def single(self, frame, type_="Current"):
        acc = account("Main", type_)
        return split_output(frame, importer(account_uid=acc.account_uid), {acc.account_uid: acc}), acc

    def problems(self, frame, type_="Current", acc=None, imp=None):
        acc = acc or account("Main", type_)
        imp = imp or importer(account_uid=acc.account_uid)
        with self.assertRaises(ImportProblems) as caught:
            split_output(frame, imp, {acc.account_uid: acc})
        return "\n".join(caught.exception.lines)

    def cash(self, **extra):
        data = {"Date": [day("2026-08-01"), day("2026-08-02")], "Amount": [1.0, 2.0]}
        data.update(extra)
        return pd.DataFrame(data)


class TestSplitting(SplitTestCase):
    def test_single_account_cash_rows(self):
        result, acc = self.single(run(fx.html_statement))
        self.assertEqual(list(result), [acc.account_uid])
        (entries,) = result.values()
        self.assertEqual([e.amount for e in entries], [1234.56, -4.50])
        self.assertEqual([e.balance for e in entries], [1234.56, 1230.06])
        self.assertEqual([e.description for e in entries], ["Salary Example Ltd", "Corner Cafe"])

    def test_routed_rows(self):
        frame = run(fx.multi_account_csv)
        a, b = account("Current"), account("Savings")
        imp = importer(routes={"Current": a.account_uid, "Savings": b.account_uid})
        result = split_output(frame, imp, {a.account_uid: a, b.account_uid: b})
        self.assertEqual(len(result[a.account_uid]), 2)
        self.assertEqual(len(result[b.account_uid]), 1)
        self.assertNotIn("account", result[a.account_uid][0].raw)
        self.assertTrue(pd.isna(result[a.account_uid][0].balance))


class TestRejections(SplitTestCase):
    def test_unmapped_account_values(self):
        a = account("Current")
        imp = importer(routes={"1234": a.account_uid})
        text = self.problems(self.cash(Account=["1234", "9999"]), acc=a, imp=imp)
        self.assertIn("Account value(s) '9999' are not in the importer's routing table.", text)

    def test_routing_values_compared_as_text(self):
        a = account("Current")
        imp = importer(routes={"1234": a.account_uid})
        frame = self.cash(Account=[" 1234 ", 1234])
        result = split_output(frame, imp, {a.account_uid: a})
        self.assertEqual(len(result[a.account_uid]), 2)

    def test_account_column_without_routes(self):
        text = self.problems(self.cash(Account=["a", "b"]))
        self.assertIn(
            "The output has an 'Account' column, but the importer sends rows to one account.", text
        )

    def test_repeated_column(self):
        frame = self.cash()
        frame.columns = ["Date", "date"]
        self.assertEqual(self.problems(frame), "The output has more than one 'Date' column.")

    def test_missing_date_column(self):
        text = self.problems(pd.DataFrame({"Amount": [1.0]}))
        self.assertIn("The output has no 'Date' column.", text)

    def test_blank_date_rejected(self):
        frame = pd.DataFrame(
            {"Date": [day("2026-08-01"), day("2026-08-02"), pd.NaT], "Amount": [1.0, 2.0, 3.0]}
        )
        self.assertIn("'Date' is blank or not a date in row(s) 3", self.problems(frame))

    def test_time_zone_rejected(self):
        frame = self.cash()
        frame["Date"] = frame["Date"].dt.tz_localize("UTC")
        self.assertIn("'Date' has a time zone; use .dt.tz_localize(None).", self.problems(frame))

    def test_needs_amount_or_balance(self):
        frame = pd.DataFrame({"Date": [day("2026-08-01")]})
        self.assertIn("The output needs an 'Amount' or a 'Balance' column.", self.problems(frame))

    def test_not_oldest_first(self):
        dates = ["2026-08-01", "2026-08-02", "2026-08-03", "2026-08-04", "2026-08-05", "2026-08-02"]
        frame = pd.DataFrame({"Date": [day(d) for d in dates], "Amount": [1.0] * 6})
        self.assertIn("Rows must be oldest first; row 6 is earlier than row 5.", self.problems(frame))

    def test_mixed_offsets_reported_not_raised(self):
        frame = pd.DataFrame({
            "Date": ["2026-08-01T10:00:00+01:00", "2026-08-02T10:00:00+00:00"], "Amount": [1.0, 2.0]
        })
        text = self.problems(frame)
        self.assertTrue("time zone" in text or "'Date' is blank or not a date" in text)

    def test_blank_account_values(self):
        a = account("Current")
        imp = importer(routes={"c": a.account_uid})
        text = self.problems(self.cash(Account=["c", None]), acc=a, imp=imp)
        self.assertIn("Account is blank in row(s) 2", text)
        self.assertNotIn("''", text)

    def test_missing_account_reported_once(self):
        a = account("Current")
        imp = importer(routes={"c": a.account_uid, "d": a.account_uid})
        frame = self.cash(Account=["c", "d"])
        with self.assertRaises(ImportProblems) as caught:
            split_output(frame, imp, {})
        self.assertEqual(len([l for l in caught.exception.lines if "no longer exists" in l]), 1)

    def test_row_with_neither_amount_nor_balance(self):
        frame = pd.DataFrame({
            "Date": [day("2026-08-01"), day("2026-08-02")], "Amount": [1.0, None], "Balance": [1.0, None]
        })
        self.assertIn("Amount and Balance are both blank in row(s) 2", self.problems(frame))

    def test_subject_has_no_nested_quotes(self):
        text = self.problems(self.cash(Amount=["x", "y"]))
        self.assertIn("Output for account 'Main' has problems:", text)

    def test_problems_from_all_accounts_collected(self):
        a, b = account("Current"), account("Savings")
        imp = importer(routes={"c": a.account_uid, "s": b.account_uid})
        frame = self.cash(Account=["c", "s"])
        frame["Amount"] = ["x", "y"]
        with self.assertRaises(ImportProblems) as caught:
            split_output(frame, imp, {a.account_uid: a, b.account_uid: b})
        text = "\n".join(caught.exception.lines)
        self.assertIn("Output for account 'Current'", text)
        self.assertIn("Output for account 'Savings'", text)


class TestInvestment(SplitTestCase):
    def test_investment_rows_follow_layout(self):
        result, _ = self.single(run(fx.broker_csv), "Investment")
        (entries,) = result.values()
        buy, sell = entries
        self.assertEqual((buy.amount, buy.trade.shares), (-21.0, 2.0))
        self.assertEqual((sell.amount, sell.trade.shares), (11.0, -1.0))
        self.assertEqual(buy.external_id, "T1")
        self.assertEqual(buy.description, "Demo Fund")

    def test_unknown_type_reported_with_row(self):
        frame = run(fx.broker_csv)
        frame.loc[1, "Type"] = "Swap"
        text = self.problems(frame, "Investment")
        self.assertIn("row(s) 2", text)
        self.assertNotIn("Excel", text)

    def test_trade_checks_use_output_rows(self):
        frame = run(fx.broker_csv)
        frame.loc[0, "Shares"] = 0
        text = self.problems(frame, "Investment")
        self.assertIn("'Shares' must be more than 0 on Buy/Sell rows in row(s) 1", text)


class TestNumberingAndRaw(SplitTestCase):
    def test_numbering_per_date(self):
        frame = pd.DataFrame({
            "Date": [day("2026-08-01"), day("2026-08-01"), day("2026-08-02"), day("2026-08-02 10:00")],
            "Amount": [1.0, 2.0, 3.0, 4.0],
        })
        result, _ = self.single(frame)
        (entries,) = result.values()
        self.assertEqual([e.transaction_number for e in entries], [1, 2, 1, 2])

    def test_extra_columns_kept_in_raw(self):
        frame = self.cash(Memo=["a", "b"], Reference=["R1", "R2"])
        result, _ = self.single(frame)
        (entries,) = result.values()
        self.assertEqual(entries[0].raw["memo"], "a")
        self.assertEqual(entries[1].external_id, "R2")

    def test_balance_only_fills_amounts(self):
        frame = pd.DataFrame({"Date": [day("2026-08-01"), day("2026-08-02")], "Balance": [10.0, 7.0]})
        result, _ = self.single(frame)
        (entries,) = result.values()
        self.assertEqual([e.amount for e in entries], [10.0, -3.0])


if __name__ == "__main__":
    unittest.main()
