import json
import unittest

from personal_finance.api.main import create_app
from tests.auth_client import signed_in_client
from tests import import_fixtures as fx
from tests.db_support import reset_database, test_database_url
from tests.offline_prices import setUpModule, tearDownModule  # noqa: F401

CARD = {"account_id": "Demo Card", "account_number": None, "type": "Credit Card",
        "currency": "GBP", "closed": False, "closed_date": None}
BROKER = {**CARD, "account_id": "Broker Pot", "type": "Investment"}
BAD_SOURCE = "import requests\ndef parse(file):\n    return None\n"
RAISES = "def parse(file):\n    x = 1\n    raise ValueError('boom')\n"
ANY_BOOK = "00000000-0000-0000-0000-000000000000"


class ImportApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        reset_database().dispose()
        cls.app = create_app(frontend_dir=None, database_url=test_database_url())
        cls.client = signed_in_client(cls.app)
        cls.addClassCleanup(cls.app.state.books.engine.dispose)

    def book(self, *accounts):
        book = self.client.post("/api/books", json={"name": "B"}).json()["id"]
        base = None
        for account in accounts:
            r = self.client.post(f"/api/books/{book}/accounts", json={"base_update": base, "account": account})
            self.assertEqual(r.status_code, 201, r.text)
            base = r.json()["seq"]
        return book

    def uids(self, book):
        return {a["account_id"]: a["uid"] for a in self.client.get(f"/api/books/{book}/accounts").json()["accounts"]}

    def base(self, book):
        return self.client.get(f"/api/books/{book}/importers").json()["base_update"]

    def add_importer(self, book, name, source, account_uid=None, routes=None):
        r = self.client.post(f"/api/books/{book}/importers", json={
            "base_update": self.base(book), "name": name, "source": source,
            "account_uid": account_uid, "routes": routes,
        })
        self.assertEqual(r.status_code, 201, r.text)
        return r

    def first_importer(self, book):
        return self.client.get(f"/api/books/{book}/importers").json()["importers"][0]["importer_uid"]

    def card_book(self):
        book = self.book(CARD)
        uid = self.uids(book)["Demo Card"]
        upload, source = fx.card_xlsx()
        self.add_importer(book, "Card", source, uid)
        return book, uid, self.first_importer(book), upload

    def post_import(self, path, book, importer, upload, **fields):
        data = {"importer_uid": importer, "base_update": str(self.base(book)), **fields}
        return self.client.post(f"/api/books/{book}/{path}", data=data, files={"file": upload})

    def preview(self, book, importer, upload, **fields):
        return self.post_import("imports/preview", book, importer, upload, **fields)

    def confirm(self, book, importer, upload, **fields):
        return self.post_import("imports", book, importer, upload, **fields)

    def test_importer_crud_and_history(self):
        book = self.book(CARD)
        uid = self.uids(book)["Demo Card"]
        _, source = fx.card_xlsx()
        r = self.add_importer(book, "Zed", source, uid)
        self.assertEqual(r.json()["kind"], "importer change")
        self.add_importer(book, "Alpha", source, uid)
        listed = self.client.get(f"/api/books/{book}/importers").json()
        self.assertEqual([i["name"] for i in listed["importers"]], ["Alpha", "Zed"])
        self.assertEqual(listed["base_update"], 3)
        iid = listed["importers"][0]["importer_uid"]
        r = self.client.patch(f"/api/books/{book}/importers/{iid}", json={
            "base_update": 3, "name": "Beta", "source": source, "account_uid": uid, "routes": None})
        self.assertEqual(r.status_code, 201, r.text)
        r = self.client.delete(f"/api/books/{book}/importers/{iid}?base_update=4")
        self.assertEqual(r.status_code, 201, r.text)
        names = [i["name"] for i in self.client.get(f"/api/books/{book}/importers").json()["importers"]]
        self.assertEqual(names, ["Zed"])
        r = self.client.delete(f"/api/books/{book}/importers/{iid}?base_update=5")
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()["detail"][0]["loc"], ["path", "importer_uid"])
        kinds = [u["kind"] for u in self.client.get(f"/api/books/{book}/updates").json()]
        self.assertEqual(kinds.count("importer change"), 4)

    def test_importer_save_rejects_bad_import(self):
        book = self.book(CARD)
        uid = self.uids(book)["Demo Card"]
        r = self.client.post(f"/api/books/{book}/importers", json={
            "base_update": 1, "name": "X", "source": BAD_SOURCE, "account_uid": uid, "routes": None})
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()["detail"][0], {
            "loc": ["body", "source"],
            "msg": "Line 1: 'requests' can't be imported; importers can use the standard library, pandas and pf_import."})

    def test_try_returns_rows_and_error(self):
        (name, data), source = fx.card_xlsx()
        ANY = self.book(CARD)
        r = self.client.post(f"/api/books/{ANY}/importers/try", data={"source": source},
                             files={"file": (name, data)})
        self.assertEqual(r.status_code, 200, r.text)
        out = r.json()
        self.assertIsNone(out["error"])
        self.assertEqual(out["row_count"], 2)
        self.assertEqual(out["columns"], ["Date", "Description", "Amount", "Reference"])
        self.assertEqual(out["rows"][0]["Date"], "2026-08-19T00:00:00")
        r = self.client.post(f"/api/books/{ANY}/importers/try", data={"source": RAISES},
                             files={"file": (name, data)})
        out = r.json()
        self.assertEqual(out["error"]["line"], 3)
        self.assertIn("boom", out["error"]["message"])
        self.assertEqual(out["rows"], [])

    def test_try_unmapped_values(self):
        (name, data), source = fx.multi_account_csv()
        r = self.client.post(f"/api/books/{self.book(CARD)}/importers/try",
                             data={"source": source, "routes": json.dumps({"Current": ANY_BOOK})},
                             files={"file": (name, data)})
        self.assertEqual(r.json()["unmapped_values"], ["Savings"])

    def try_rows(self, book, columns, **data):
        source = ("import pandas as pd\nfrom pf_import import dates\ndef parse(file):\n"
                  f"    f = pd.DataFrame({columns!r})\n    f['Date'] = dates(f['Date'], '%Y-%m-%d')\n    return f\n")
        r = self.client.post(f"/api/books/{book}/importers/try", data={"source": source, **data},
                             files={"file": ("a.csv", b"x")})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIsNone(r.json()["error"])
        return r.json()

    def test_try_reports_what_an_import_would_refuse(self):
        book = self.book(CARD)
        uid = self.uids(book)["Demo Card"]
        days = ["2026-08-01", "2026-08-02"]
        good = {"Date": days, "Amount": [1, 2], "Balance": [1, 3]}
        self.assertEqual(self.try_rows(book, good, account_uid=uid)["problems"], [])
        self.assertEqual(
            self.try_rows(book, {**good, "Balance": [1, 9]}, account_uid=uid)["problems"],
            ["Demo Card: the balance in the account's row(s) 2 doesn't follow from the previous balance and the amount."])
        # Order and columns are checked before an account is chosen; the rows still come back.
        out = self.try_rows(book, {**good, "Date": days[::-1]})
        self.assertEqual(out["problems"], ["Rows must be oldest first; row 2 is earlier than row 1."])
        self.assertEqual(out["row_count"], 2)
        self.assertEqual(self.try_rows(book, {"Date": days})["problems"],
                         ["The output needs an 'Amount' or a 'Balance' column."])
        self.assertEqual(self.try_rows(book, {"Date": [], "Amount": []})["problems"],
                         ["The importer returned no rows."])

    def test_try_checks_the_investment_layout(self):
        book = self.book(BROKER)
        out = self.try_rows(book, {"Date": ["2026-08-01"], "Amount": [1]}, account_uid=self.uids(book)["Broker Pot"])
        self.assertTrue(any("ISIN" in p for p in out["problems"]), out["problems"])

    def test_try_checks_routed_rows_and_leaves_unmapped_ones_to_the_offer(self):
        book = self.book(CARD)
        rows = {"Date": ["2026-08-01"] * 3, "Account": ["A", "B", "A"], "Amount": [1, 5, 2], "Balance": [1, 5, 9]}
        out = self.try_rows(book, rows, routes=json.dumps({"A": self.uids(book)["Demo Card"]}))
        self.assertEqual(out["unmapped_values"], ["B"])
        self.assertEqual(len(out["problems"]), 1)
        self.assertIn("row(s) 2 doesn't follow", out["problems"][0])
        self.assertEqual(self.try_rows(book, rows, routes="{}")["problems"], [])

    def test_try_bad_routes_is_422(self):
        r = self.client.post(f"/api/books/{self.book(CARD)}/importers/try",
                             data={"source": RAISES, "routes": '{"A": "nope"}'}, files={"file": ("a.csv", b"x")})
        self.assertEqual(r.status_code, 422)

    def test_prompt(self):
        url = f"/api/books/{self.book(CARD)}/importers/prompt"
        self.assertIn("No column called Account", self.client.get(url).json()["prompt"])
        out = self.client.get(url, params={"content": "both", "routed": True}).json()["prompt"]
        self.assertIn("- Account (required)", out)
        self.assertNotIn("Demo Card", out)
        self.assertEqual(self.client.get(url, params={"content": "x"}).status_code, 422)

    def test_preview_then_confirm_card(self):
        book, uid, importer, upload = self.card_book()
        r = self.preview(book, importer, upload)
        self.assertEqual(r.status_code, 200, r.text)
        out = r.json()
        self.assertEqual((out["start"], out["end"]), ("2026-08-19", "2026-08-20"))
        self.assertTrue(out["accounts"][0]["needs_opening_balance"])
        self.assertEqual(len(out["errors"]), 1)
        r = self.confirm(book, importer, upload)
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()["detail"][0]["loc"], ["body"])
        r = self.confirm(book, importer, upload, opening_balances=json.dumps({uid: 0}))
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(r.json()["kind"], "import")
        entries = self.client.get(f"/api/books/{book}/accounts/{uid}/entries").json()
        self.assertEqual([e["balance"] for e in entries["entries"]], [-40.0, -52.5])
        self.assertEqual(entries["covered_through"], "2026-08-20")
        f = self.client.get(f"/api/books/{book}/updates/{r.json()['seq']}/file")
        self.assertEqual(f.status_code, 200)
        self.assertEqual(f.content, upload[1])

    def test_confirm_with_errors_is_422(self):
        book = self.book(CARD)
        uid = self.uids(book)["Demo Card"]
        self.add_importer(book, "Bad", RAISES, uid)
        importer = self.first_importer(book)
        r = self.confirm(book, importer, ("x.csv", b"a"))
        self.assertEqual(r.status_code, 422)
        detail = r.json()["detail"]
        self.assertEqual(detail[0]["loc"], ["body"])
        self.assertTrue(detail[0]["msg"].startswith("Line 3"))

    def test_overlap_needs_confirm(self):
        book, uid, importer, upload = self.card_book()
        r = self.confirm(book, importer, upload, opening_balances=json.dumps({uid: 0}))
        self.assertEqual(r.status_code, 201, r.text)
        opening = json.dumps({uid: 0})
        r = self.confirm(book, importer, upload, opening_balances=opening)
        self.assertEqual(r.status_code, 409, r.text)
        r = self.confirm(book, importer, upload, opening_balances=opening, confirm="true")
        self.assertEqual(r.status_code, 201, r.text)

    def test_confirm_stale_is_409(self):
        book, uid, importer, upload = self.card_book()
        r = self.client.post(f"/api/books/{book}/imports", data={
            "importer_uid": importer, "base_update": "1", "opening_balances": json.dumps({uid: 0})},
            files={"file": upload})
        self.assertEqual(r.status_code, 409)

    def test_preview_bad_date_is_422(self):
        book, uid, importer, upload = self.card_book()
        r = self.preview(book, importer, upload, start="nope")
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()["detail"][0]["loc"], ["body", "start"])

    def test_undo_import_restores_entries(self):
        book, uid, importer, upload = self.card_book()
        r = self.confirm(book, importer, upload, opening_balances=json.dumps({uid: 0}))
        seq = r.json()["seq"]
        self.assertEqual(self.client.post(f"/api/books/{book}/updates/{seq}/undo").status_code, 200)
        entries = self.client.get(f"/api/books/{book}/accounts/{uid}/entries").json()
        self.assertEqual(entries["entries"], [])
        self.assertIsNone(entries["covered_through"])

    def test_broker_import_adds_trades_and_tickers(self):
        book = self.book(BROKER)
        uid = self.uids(book)["Broker Pot"]
        upload, source = fx.broker_csv()
        self.add_importer(book, "Broker", source, uid)
        importer = self.first_importer(book)
        opening = json.dumps({uid: 0})
        out = self.preview(book, importer, upload, opening_balances=opening).json()
        self.assertEqual(out["missing_tickers"], ["XS0000000001"])
        trade = out["accounts"][0]["rows"][0]
        self.assertEqual(trade["trade"]["isin"], "XS0000000001")
        r = self.confirm(book, importer, upload, opening_balances=opening,
                         tickers=json.dumps({"XS0000000001": "DEMO.L"}))
        self.assertEqual(r.status_code, 201, r.text)
        entries = self.client.get(f"/api/books/{book}/accounts/{uid}/entries").json()
        self.assertEqual(entries["tickers"], {"XS0000000001": "DEMO.L"})
        self.assertEqual(len(entries["entries"]), 2)
        self.assertEqual(entries["entries"][1]["trade"]["shares"], 1.0)

    def test_try_unknown_book_is_404(self):
        (name, data), source = fx.card_xlsx()
        r = self.client.post(f"/api/books/{ANY_BOOK}/importers/try", data={"source": source},
                             files={"file": (name, data)})
        self.assertEqual(r.status_code, 404)

    def test_try_json_safe_cells(self):
        source = (
            "import pandas as pd\n"
            "def parse(file):\n"
            "    return pd.DataFrame({'A': [float('nan'), float('inf'), -float('inf')],\n"
            "        'B': [pd.Timestamp('2026-01-02'), pd.NaT, pd.Timestamp('2026-01-03')],\n"
            "        'C': [[1, 2], {'k': 1}, None]})\n"
        )
        r = self.client.post(f"/api/books/{self.book(CARD)}/importers/try", data={"source": source},
                             files={"file": ("x.csv", b"a")})
        self.assertEqual(r.status_code, 200, r.text)
        rows = r.json()["rows"]
        self.assertEqual([x["A"] for x in rows], [None, None, None])
        self.assertEqual([x["B"] and x["B"][:19] for x in rows], ["2026-01-02T00:00:00", None, "2026-01-03T00:00:00"])
        self.assertEqual(rows[0]["C"], "[1, 2]")

    def test_unknown_importer_is_422(self):
        book, uid, importer, upload = self.card_book()
        for call in (self.preview, self.confirm):
            r = call(book, ANY_BOOK, upload)
            self.assertEqual(r.status_code, 422, r.text)
            self.assertEqual(r.json()["detail"][0]["loc"], ["path", "importer_uid"])

    def test_preview_script_error(self):
        book = self.book(CARD)
        self.add_importer(book, "Bad", RAISES, self.uids(book)["Demo Card"])
        r = self.preview(book, self.first_importer(book), ("x.csv", b"a"))
        self.assertEqual(r.status_code, 200)
        out = r.json()
        self.assertEqual(out["accounts"], [])
        self.assertTrue(out["errors"][0].startswith("Line 3: "))

    def test_bad_opening_balances_is_422(self):
        book, uid, importer, upload = self.card_book()
        for call in (self.preview, self.confirm):
            r = call(book, importer, upload, opening_balances="{nope")
            self.assertEqual(r.status_code, 422)
            self.assertEqual(r.json()["detail"][0]["loc"], ["body", "opening_balances"])

    # --- final review fixes -------------------------------------------------
    TIMED_CASH = (
        "import pandas as pd\nfrom pf_import import ImportFile, dates\n"
        "def parse(file):\n    t = file.csv()\n"
        "    return pd.DataFrame({'Date': dates(t['Time'], 'ISO8601'), 'Amount': t['Amount'], 'Balance': t['Balance']})\n"
    )
    TIMED_DATA = (b"Time,Amount,Balance\n2026-08-01T10:30:00,100,100\n"
                  b"2026-08-02T09:00:00,-20,80\n2026-08-03T12:00:00,5,85\n")
    CURRENT = {**CARD, "type": "Current"}

    def version_url(self, book):
        return f"/api/books/{book}/versions/{self.base(book)}"

    def test_timestamped_cash_import_builds_the_dashboard(self):
        book = self.book(self.CURRENT)
        uid = self.uids(book)["Demo Card"]
        self.add_importer(book, "T", self.TIMED_CASH, uid)
        r = self.confirm(book, self.first_importer(book), ("a.csv", self.TIMED_DATA))
        self.assertEqual(r.status_code, 201, r.text)
        v = self.version_url(book)
        for path in ("summary", "accounts", "balances", "charts/balances-by-bank"):
            self.assertEqual(self.client.get(f"{v}/{path}").status_code, 200, path)
        self.assertEqual(self.client.get(f"{v}/summary").json()["total_balance"], 85.0)
        self.assertEqual(self.client.get(f"{v}/accounts").json()["accounts"][0]["balance"], 85.0)
        rows = self.client.get(f"{v}/balances").json()["rows"]
        self.assertEqual(rows[0]["Demo Card"], 85.0)

    def test_timestamped_broker_import_builds_holdings(self):
        book = self.book(BROKER)
        uid = self.uids(book)["Broker Pot"]
        upload, source = fx.broker_csv()
        self.add_importer(book, "Broker", source, uid)
        r = self.confirm(book, self.first_importer(book), upload, opening_balances=json.dumps({uid: 0}),
                         tickers=json.dumps({"XS0000000001": "DEMO.L"}))
        self.assertEqual(r.status_code, 201, r.text)
        v = self.version_url(book)
        for path in ("summary", "accounts", "balances", "charts/portfolio-value", "investments"):
            self.assertEqual(self.client.get(f"{v}/{path}").status_code, 200, path)
        # 2 bought at 10.50, 1 sold: one share (10.50 cost) is still held.
        totals = self.client.get(f"{v}/investments").json()["totals"]
        self.assertEqual((totals["market_value"], totals["cost_basis"]), (11.0, 10.5))

    def test_string_dates_are_not_guessed(self):
        src = "import pandas as pd\ndef parse(file):\n    return pd.DataFrame({'Date': ['01/02/2026'], 'Amount': [1.0]})\n"
        book = self.book(self.CURRENT)
        uid = self.uids(book)["Demo Card"]
        self.add_importer(book, "S", src, uid)
        r = self.preview(book, self.first_importer(book), ("a.csv", b"x"))
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["accounts"], [])
        self.assertIn("'Date' must be datetime values; use dates(...).", r.json()["errors"][0])

    def test_text_in_numeric_columns_is_reported(self):
        src = ("import pandas as pd\nfrom pf_import import dates\ndef parse(file):\n"
               "    return pd.DataFrame({'Date': dates(['2026-01-01','2026-01-02'], '%Y-%m-%d'), 'Amount': ['1.00', '£1.00']})\n")
        book = self.book(self.CURRENT)
        uid = self.uids(book)["Demo Card"]
        self.add_importer(book, "N", src, uid)
        r = self.preview(book, self.first_importer(book), ("a.csv", b"x"))
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["accounts"], [])
        self.assertTrue(any("Amount" in e and "2" in e for e in r.json()["errors"]), r.json()["errors"])

    def test_non_string_column_names_are_handled(self):
        src = ("import pandas as pd\nfrom pf_import import dates\ndef parse(file):\n"
               "    f = pd.DataFrame({'Date': dates(['2026-01-01'], '%Y-%m-%d'), 'Amount': [1.0]})\n"
               "    f[5] = 1\n    return f\n")
        book = self.book(self.CURRENT)
        uid = self.uids(book)["Demo Card"]
        self.add_importer(book, "C", src, uid)
        r = self.preview(book, self.first_importer(book), ("a.csv", b"x"))
        self.assertEqual(r.status_code, 200, r.text)

    def test_empty_output_needs_an_explicit_range(self):
        src = "import pandas as pd\ndef parse(file):\n    return pd.DataFrame({'Date': pd.to_datetime([]), 'Amount': [], 'Balance': []})\n"
        book = self.book(self.CURRENT)
        uid = self.uids(book)["Demo Card"]
        self.add_importer(book, "E", src, uid)
        imp = self.first_importer(book)
        r = self.confirm(book, imp, ("a.csv", b"x"))
        self.assertEqual(r.status_code, 422, r.text)
        self.assertIn("The importer returned no rows.", r.text)
        p = self.preview(book, imp, ("a.csv", b"x"))
        self.assertIn("The importer returned no rows.", p.json()["errors"])
        r = self.confirm(book, imp, ("a.csv", b"x"), start="2026-01-01", end="2026-01-31",
                         opening_balances=json.dumps({uid: 0}))
        self.assertEqual(r.status_code, 201, r.text)

    def test_balance_only_import_first_amount_is_the_real_change(self):
        src = ("import pandas as pd\nfrom pf_import import dates\ndef parse(file):\n"
               "    return pd.DataFrame({'Date': dates(['2026-01-02','2026-01-03'], '%Y-%m-%d'), 'Balance': [110.0, 100.0]})\n")
        book = self.book(self.CURRENT)
        uid = self.uids(book)["Demo Card"]
        self.add_importer(book, "B", src, uid)
        r = self.preview(book, self.first_importer(book), ("a.csv", b"x"), opening_balances=json.dumps({uid: 100}))
        rows = r.json()["accounts"][0]["rows"]
        self.assertEqual([e["amount"] for e in rows], [10.0, -10.0])

    def test_range_and_opening_balance_validation(self):
        book, uid, importer, upload = self.card_book()
        for call in (self.preview, self.confirm):
            r = call(book, importer, upload, start="2026-08-20", end="2026-08-01")
            self.assertEqual(r.status_code, 422, r.text)
            self.assertIn("End must be on or after start.", r.text)
            r = call(book, importer, upload, opening_balances='{"%s": NaN}' % uid)
            self.assertEqual(r.status_code, 422, r.text)
            self.assertEqual(r.json()["detail"][0]["loc"], ["body", "opening_balances"])

    def test_history_lists_the_import_file_name(self):
        book, uid, importer, upload = self.card_book()
        self.confirm(book, importer, upload, opening_balances=json.dumps({uid: 0}))
        updates = self.client.get(f"/api/books/{book}/updates").json()
        self.assertEqual([u["file_name"] for u in updates if u["kind"] == "import"], ["card.xlsx"])


if __name__ == "__main__":
    unittest.main()
