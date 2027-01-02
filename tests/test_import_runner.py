import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

from personal_finance.imports import run
from personal_finance.imports.pf_import import ImportFile, clean, dates, money
from personal_finance.imports.run import ScriptFailed, run_script
from tests import import_fixtures as fx


class TestHelpers(unittest.TestCase):
    def test_money_parses_symbols_and_commas(self):
        out = money(pd.Series(["£1,234.56", "-12.30", ""]))
        self.assertEqual(list(out), [1234.56, -12.3, 0.0])

    def test_money_reads_negatives_however_they_are_written(self):
        for text in ("(12.30)", "(£12.30)", "\u221212.30", "12.30-", "-£12.30", "£-12.30", "GBP -12.30"):
            with self.subTest(text=ascii(text)):
                self.assertEqual(money(pd.Series([text]))[0], -12.3)

    def test_money_reads_grouping_currencies_and_numbers(self):
        for value, number in [
            ("1 234.50", 1234.5), ("1'234.50", 1234.5), ("1,23,456.00", 123456.0), ("12.30 GBP", 12.3),
            ("MX$5", 5.0), ("+5", 5.0), ("£.50", 0.5), (5, 5.0), (1e-05, 1e-05), (None, 0.0), (" ", 0.0),
        ]:
            with self.subTest(value=value):
                self.assertEqual(money(pd.Series([value], dtype=object))[0], number)

    def test_money_refuses_what_it_cannot_be_sure_of(self):
        for text in ("1.234,56", "12,30", "12.30 DR", "12.30 CR", "12.30D", "Rs.50", "(12.30", "N/A", "12 a 3"):
            with self.subTest(text=text), self.assertRaises(ValueError) as caught:
                money(pd.Series([text]))
            self.assertIn(f"money() can't read '{text}'", str(caught.exception))

    def test_dates_need_a_format(self):
        with self.assertRaises(TypeError):
            dates(pd.Series(["2026-08-16"]))
        out = dates(pd.Series(["2026-08-16 11:09:08"]), "ISO8601")
        self.assertEqual(out[0], pd.Timestamp("2026-08-16 11:09:08"))

    def test_clean_collapses_tabs(self):
        self.assertEqual(clean(pd.Series(["a\t\t b  c "]))[0], "a b c")

    def test_excel_header_row_skips_title_rows(self):
        (name, data), _ = fx.card_xlsx()
        table = ImportFile(name, data).excel(sheet="Transactions", header="Date")
        self.assertEqual(list(table.columns), ["Date", "Description", "Amount", "Reference"])
        self.assertEqual(len(table), 2)

    def test_html_table_from_header_row(self):
        (name, data), _ = fx.html_statement()
        table = ImportFile(name, data).html_table(header="Date", encoding="latin-1")
        self.assertEqual(list(table.columns)[:2], ["Date", "Description"])
        self.assertEqual(len(table), 2)


class TestRunner(unittest.TestCase):
    def check(self, builder, columns, rows):
        (name, data), source = builder()
        frame = run_script(source, name, data)
        self.assertIsInstance(frame, pd.DataFrame)
        self.assertEqual(list(frame.columns), columns)
        self.assertEqual(len(frame), rows)
        self.assertTrue(pd.api.types.is_datetime64_any_dtype(frame["Date"]))
        self.assertTrue(frame["Date"].is_monotonic_increasing)
        return frame

    def test_run_returns_dataframe(self):
        f = self.check(fx.html_statement, ["Date", "Description", "Amount", "Balance"], 2)
        self.assertEqual(f["Amount"].tolist(), [1234.56, -4.5])
        f = self.check(fx.card_xlsx, ["Date", "Description", "Amount", "Reference"], 2)
        self.assertEqual(f["Amount"].tolist(), [-40.0, -12.5])
        f = self.check(fx.multi_account_csv, ["Date", "Account", "Description", "Amount"], 3)
        self.assertEqual(f["Description"][0], "Rent July")
        self.assertEqual(f["Account"].tolist(), ["Current", "Savings", "Current"])
        self.check(fx.products_csv, ["Date", "Description", "Amount", "Balance"], 2)
        f = self.check(
            fx.broker_csv,
            ["Date", "Type", "ISIN", "Name", "Shares", "Price", "Amount", "Reference"],
            2,
        )
        self.assertEqual(f["Date"][0], pd.Timestamp("2026-08-16 11:09:08"))

    def test_run_reports_exception_with_line(self):
        source = "import pandas as pd\n\ndef parse(file):\n    raise ValueError('boom')\n"
        with self.assertRaises(ScriptFailed) as ctx:
            run_script(source, "a.csv", b"")
        self.assertEqual(ctx.exception.line, 4)
        self.assertIn("ValueError: boom", ctx.exception.message)

    def test_run_times_out(self):
        source = "def parse(file):\n    while True: pass\n"
        with self.assertRaises(ScriptFailed) as ctx:
            run_script(source, "a.csv", b"", timeout=2)
        self.assertEqual(ctx.exception.message, "The importer took longer than 2 seconds.")

    def test_run_rejects_non_dataframe(self):
        with self.assertRaises(ScriptFailed) as ctx:
            run_script("def parse(file):\n    return 1\n", "a.csv", b"")
        self.assertEqual(ctx.exception.message, "parse must return a pandas DataFrame (got int).")

    def test_run_survives_sys_exit(self):
        source = "import sys\n\ndef parse(file):\n    sys.exit(3)\n"
        with self.assertRaises(ScriptFailed) as ctx:
            run_script(source, "a.csv", b"")
        self.assertIn("SystemExit: 3", ctx.exception.message)
        self.assertEqual(ctx.exception.line, 4)

    def test_reference_text_and_index_survive(self):
        source = (
            "import pandas as pd\n\ndef parse(file):\n"
            "    f = pd.DataFrame({'Date': pd.to_datetime(['2026-01-01', '2026-01-02']),"
            " 'Reference': ['007', '008'], 'Amount': [1.1, 2.2]})\n"
            "    return f.iloc[::-1]\n"
        )
        f = run_script(source, "a.csv", b"")
        self.assertEqual(f["Reference"].tolist(), ["008", "007"])
        self.assertEqual(list(f.index), [0, 1])
        self.assertEqual(f["Amount"].tolist(), [2.2, 1.1])

    def test_syntax_error_has_line(self):
        with self.assertRaises(ScriptFailed) as ctx:
            run_script("def parse(file):\n    return (\n", "a.csv", b"")
        self.assertIsNotNone(ctx.exception.line)
        self.assertIn("SyntaxError", ctx.exception.message)

    def test_missing_header_is_value_error(self):
        with self.assertRaises(ValueError) as ctx:
            ImportFile("a.html", b"<table><tr><td>x</td></tr></table>").html_table("Date")
        self.assertEqual(str(ctx.exception), "No row contains the header 'Date'.")

    def test_child_dying_is_script_failed(self):
        with self.assertRaises(ScriptFailed):
            run_script("import os\n\ndef parse(file):\n    os._exit(1)\n", "a.csv", b"")

    def test_missing_parse(self):
        with self.assertRaises(ScriptFailed) as ctx:
            run_script("x = 1\n", "a.csv", b"")
        self.assertIn("The importer must define parse(file).", ctx.exception.message)

    def test_tz_aware_dates_survive(self):
        source = (
            "import pandas as pd\n\ndef parse(file):\n"
            "    return pd.DataFrame({'Date': pd.to_datetime(['2026-01-01T10:00:00Z'])})\n"
        )
        f = run_script(source, "a.csv", b"")
        self.assertIsNotNone(f["Date"].dt.tz)

    def test_temporary_folder_removed(self):
        seen = []
        real = tempfile.TemporaryDirectory

        def spy(*args, **kwargs):
            d = real(*args, **kwargs)
            seen.append(d.name)
            return d

        with mock.patch.object(run.tempfile, "TemporaryDirectory", spy):
            with self.assertRaises(ScriptFailed):
                run_script("def parse(file):\n    raise ValueError('x')\n", "a.csv", b"")
        self.assertEqual(len(seen), 1)
        self.assertFalse(Path(seen[0]).exists())

    def test_script_does_not_inherit_the_environment(self):
        source = (
            "import os\nimport pandas as pd\nfrom pf_import import dates\ndef parse(file):\n"
            "    return pd.DataFrame({'Date': [pd.Timestamp('2026-01-01')], 'Seen': [os.environ.get('DATABASE_URL', 'no')]})\n"
        )
        with mock.patch.dict(os.environ, {"DATABASE_URL": "secret"}):
            self.assertEqual(run_script(source, "a.csv", b"")["Seen"][0], "no")


if __name__ == "__main__":
    unittest.main()
