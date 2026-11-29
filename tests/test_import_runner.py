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
        self.check(fx.card_xlsx, ["Date", "Description", "Amount", "Reference"], 2)
        f = self.check(fx.multi_account_csv, ["Date", "Account", "Description", "Amount"], 3)
        self.assertEqual(f["Description"][0], "Rent July")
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


if __name__ == "__main__":
    unittest.main()
