import unittest
from dataclasses import replace
from uuid import uuid4

from personal_finance.books.edit_importers import (
    KIND, ImporterInput, add_importer, check_source, delete_importer, edit_importer,
)
from personal_finance.books.editing import EditInvalid
from personal_finance.books.repository import Closures
from personal_finance.books.seed import content_from_workbook
from tests.book_fixtures import rows_of, simple_sheets

GOOD = "import re\nimport pandas as pd\n\ndef parse(file):\n    return pd.DataFrame()\n"
SRC = ("body", "source")
BAD_IMPORT = "Line {}: '{}' can't be imported; importers can use the standard library, pandas and pf_import."


def msgs(source):
    return [m for _, m in check_source(source)]


class TestCheckSource(unittest.TestCase):
    def test_syntax_error_reported_with_line(self):
        problems = check_source("import re\n\ndef parse(file:\n")
        self.assertEqual(len(problems), 1)
        self.assertEqual(problems[0][0], SRC)
        self.assertTrue(problems[0][1].startswith("Line 3:"), problems[0][1])

    def test_parse_function_required(self):
        wanted = "The importer must define parse(file)."
        self.assertEqual(msgs("x = 1\n"), [wanted])
        self.assertEqual(msgs("def parse(a, b):\n    pass\n"), [wanted])

    def test_disallowed_import(self):
        self.assertEqual(msgs("import re\nimport requests\n\ndef parse(file):\n    pass\n"),
                         [BAD_IMPORT.format(2, "requests")])
        self.assertEqual(msgs("from numpy import x\ndef parse(file):\n    pass\n"),
                         [BAD_IMPORT.format(1, "numpy")])
        self.assertEqual(msgs("import pandas.io\ndef parse(file):\n    pass\n"), [])
        self.assertEqual(msgs("from . import x\ndef parse(file):\n    pass\n"), [BAD_IMPORT.format(1, ".")])

    def test_allowed_imports(self):
        src = "import re, datetime\nimport pandas as pd\nfrom pf_import import money\ndef parse(file):\n    pass\n"
        self.assertEqual(check_source(src), [])


class TestEditImporters(unittest.TestCase):
    def setUp(self):
        self.content = content_from_workbook(simple_sheets()).content
        self.rows = rows_of(self.content)
        self.uid = self.content.accounts[0].account_uid

    def data(self, **kw):
        base = dict(name="Northbank CSV", source=GOOD, account_uid=self.uid, routes=None)
        return ImporterInput(**{**base, **kw})

    def problems(self, rows=None, **kw):
        with self.assertRaises(EditInvalid) as ctx:
            add_importer(rows or self.rows, self.data(**kw))
        return ctx.exception.problems

    def test_routes_that_collide_after_stripping_are_rejected(self):
        self.assertEqual(
            self.problems(account_uid=None, routes={"1234": self.uid, " 1234": self.uid}),
            [(("body", "routes", "1234"), "Routing value '1234' is listed twice.")],
        )

    def stored(self):
        rec = add_importer(self.rows, self.data()).add.importers[0]
        return rec, replace(self.rows, importers=[(7, rec)])

    def test_add(self):
        change = add_importer(self.rows, self.data(name="  Northbank CSV "))
        (rec,) = change.add.importers
        self.assertEqual((rec.name, change.kind, change.summary, change.close),
                         ("Northbank CSV", KIND, "Added importer Northbank CSV", Closures()))
        self.assertEqual(KIND, "importer change")

    def test_target_exactly_one(self):
        both = "Choose one account or a routing table."
        self.assertEqual(self.problems(account_uid=None), [(("body", "account_uid"), both)])
        self.assertEqual(self.problems(account_uid=None, routes={}), [(("body", "account_uid"), both)])
        self.assertEqual(self.problems(routes={"x": self.uid}), [(("body", "account_uid"), both)])
        change = add_importer(self.rows, self.data(account_uid=None, routes={" 1234 ": self.uid}))
        self.assertEqual(change.add.importers[0].routes, {"1234": self.uid})

    def test_route_values_not_blank(self):
        self.assertEqual(self.problems(account_uid=None, routes={"  ": self.uid}),
                         [(("body", "routes"), "Routing values can't be blank.")])

    def test_target_account_must_exist(self):
        self.assertEqual(self.problems(account_uid=uuid4()), [(("body", "account_uid"), "Account not found.")])
        loc = self.problems(account_uid=None, routes={"a": uuid4()})[0][0]
        self.assertEqual(loc, ("body", "routes", "a"))
        closed = replace(self.content.accounts[0], status="Closed", closed_date=self.content.entries[-1].date.date())
        rows = rows_of(replace(self.content, accounts=[closed]))
        self.assertEqual(self.problems(rows=rows),
                         [(("body", "account_uid"), f"Account {closed.account_id} is closed.")])

    def test_name_required_and_unique(self):
        self.assertEqual(self.problems(name=" "), [(("body", "name"), "Name is required.")])
        _, rows = self.stored()
        self.assertEqual(self.problems(rows=rows, name="northbank csv"),
                         [(("body", "name"), "An importer named northbank csv already exists.")])

    def test_source_problems_reported_together(self):
        problems = self.problems(source="import requests\nx = 1\n")
        self.assertEqual([loc for loc, _ in problems], [SRC, SRC])

    def test_edit_closes_and_readds(self):
        rec, rows = self.stored()
        with self.assertRaises(EditInvalid) as ctx:
            edit_importer(rows, rec.importer_uid, self.data())
        self.assertEqual(ctx.exception.problems, [(("body",), "Nothing to save.")])
        change = edit_importer(rows, rec.importer_uid, self.data(name="Renamed"))
        self.assertEqual(change.add.importers[0].importer_uid, rec.importer_uid)
        self.assertEqual((change.close, change.summary), (Closures(importers=[7]), "Saved importer Renamed"))
        edit_importer(rows, rec.importer_uid, self.data(source=GOOD + "\n# more\n"))  # own name is no clash
        with self.assertRaises(EditInvalid):
            edit_importer(rows, uuid4(), self.data())

    def test_delete_importer(self):
        rec, rows = self.stored()
        change = delete_importer(rows, rec.importer_uid)
        self.assertEqual((change.summary, change.close, change.add.importers),
                         ("Deleted importer Northbank CSV", Closures(importers=[7]), []))
        with self.assertRaises(EditInvalid):
            delete_importer(rows, uuid4())
