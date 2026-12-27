import io
import unittest
from unittest import mock
import uuid
from datetime import date

from personal_finance.api.main import create_app
from personal_finance.books.content import AccountRecord, BlockRecord, BookContent
from personal_finance.books.repository import BookRepository, Closures
from personal_finance.books.seed import content_from_workbook
from personal_finance.books.version import build_version
from personal_finance.data import read_workbook
from personal_finance.figures.colors import OTHER
from tests.auth_client import signed_in_client
from tests.book_fixtures import bank_and_investment_sheets, simple_sheets
from tests.db_support import reset_database, test_database_url
from tests.offline_prices import setUpModule, tearDownModule  # noqa: F401
from tests.test_api import workbook_bytes

MISSING = "00000000-0000-0000-0000-000000000000"


class CoverageApiTests(unittest.TestCase):
    """Book with a gap, a trailing "behind" stretch and an account without entries."""

    @classmethod
    def setUpClass(cls):
        reset_database().dispose()
        cls.app = create_app(frontend_dir=None, database_url=test_database_url())
        cls.client = signed_in_client(cls.app)
        cls.addClassCleanup(cls.app.state.books.engine.dispose)
        book = cls.client.post("/api/books", json={"name": "Cov"}).json()["id"]
        repo = cls.app.state.books
        seed = content_from_workbook(simple_sheets()).content
        repo.apply_update(uuid.UUID(book), "seed", "s", seed, as_of=date(2025, 3, 31))
        cls.uid = seed.accounts[0].account_uid
        cls.empty_uid = uuid.uuid4()
        extra = BookContent(
            [AccountRecord(cls.empty_uid, "Empty", None, None, "Current", "GBP", None, None, 1)],
            [], {}, [BlockRecord(cls.uid, date(2025, 3, 11), date(2025, 3, 20))],
        )
        repo.apply_update(uuid.UUID(book), "manual", "x", extra, as_of=date(2025, 3, 31))
        cls.base = f"/api/books/{book}/versions/2"

    def test_coverage_endpoint_shape(self):
        data = self.client.get(f"{self.base}/coverage").json()
        self.assertEqual(data["end_date"], "2025-03-31")
        self.assertEqual([a["id"] for a in data["accounts"]], ["Bank A", "Empty"])
        bank, empty = data["accounts"]
        self.assertEqual(bank["uid"], str(self.uid))
        self.assertEqual((bank["covered_from"], bank["covered_through"]), ("2025-01-01", "2025-03-20"))
        self.assertEqual([(b["start"], b["end"]) for b in bank["blocks"]],
                         [("2025-01-01", "2025-03-01"), ("2025-03-11", "2025-03-20")])
        self.assertEqual(set(bank["blocks"][0]), {"start", "end", "update", "vintage"})
        self.assertEqual(bank["blocks"][1]["update"], 2)
        self.assertEqual(bank["gaps"], [{"start": "2025-03-02", "end": "2025-03-10", "days": 9}])
        self.assertEqual(empty["uid"], str(self.empty_uid))
        self.assertEqual((empty["blocks"], empty["gaps"], empty["covered_through"]), ([], [], None))
        self.assertEqual((bank["behind"], empty["behind"]), (True, False))

    def test_coverage_carries_each_accounts_shade(self):
        accounts = self.client.get(f"{self.base}/coverage").json()["accounts"]
        bank, empty = accounts
        book = self.base.split("/")[3]
        banks = {b["name"]: b["color"] for b in self.client.get(f"/api/books/{book}/banks").json()["banks"]}
        # [bank colour, index in the bank, accounts in the bank], as on the charts' traces
        self.assertEqual(bank["shade"], [banks["Northbank"].lower(), 0, 1])
        # An account the version leaves out (no entries) gets the neutral colour.
        self.assertEqual(empty["shade"], [OTHER, 0, 1])

    def test_summary_coverage_counts(self):
        summary = self.client.get(f"{self.base}/summary").json()
        self.assertEqual((summary["accounts_with_gaps"], summary["accounts_behind"]), (1, 1))
        row = self.client.get(f"{self.base}/accounts").json()["accounts"][0]
        self.assertEqual((row["flag"], row["gaps"], row["gap_days"]), ("gaps_behind", 1, 9))

    def test_account_line_shades_uncovered(self):
        for account in ["Bank A", "total"]:
            with self.subTest(account=account):
                fig = self.client.get(
                    f"{self.base}/charts/account-line", params={"account": account}
                ).json()
                shapes = fig["layout"]["shapes"]
                self.assertEqual(
                    [(s["x0"][:10], s["x1"][:10]) for s in shapes],
                    [("2025-03-02", "2025-03-11"), ("2025-03-21", "2025-04-01")],
                )
                self.assertTrue(all(s["type"] == "rect" and s["opacity"] == 0.18 for s in shapes))
                self.assertTrue(all(s["yref"] == "paper" for s in shapes))

    def test_balances_by_bank_shades_uncovered(self):
        for view in ["bank", "account"]:
            with self.subTest(view=view):
                fig = self.client.get(f"{self.base}/charts/balances-by-bank", params={"view": view}).json()
                shapes = fig["layout"]["shapes"]
                self.assertEqual(
                    [(s["x0"][:10], s["x1"][:10]) for s in shapes],
                    [("2025-03-02", "2025-03-11"), ("2025-03-21", "2025-04-01")],
                )
                line = self.client.get(f"{self.base}/charts/account-line").json()["layout"]["shapes"][0]
                for key in ("type", "yref", "fillcolor", "opacity", "layer"):
                    self.assertEqual(shapes[0][key], line[key], key)

    def test_total_shading_includes_closed_accounts_gaps_before_closing(self):
        repo = self.app.state.books
        book = uuid.UUID(self.client.post("/api/books", json={"name": "Closed gap"}).json()["id"])
        sheets = simple_sheets()
        sheets["Accounts"]["Closed date"] = "01/03/2025"
        seed = content_from_workbook(sheets).content
        repo.apply_update(book, "seed", "s", seed, as_of=date(2025, 3, 31))
        ((block_id, _),) = repo.load_rows(book).blocks
        uid = seed.accounts[0].account_uid
        split = BookContent([], [], {}, [
            BlockRecord(uid, date(2025, 1, 1), date(2025, 1, 15)),
            BlockRecord(uid, date(2025, 2, 1), date(2025, 3, 1)),
        ])
        repo.apply_update(book, "edit", "gap", split, Closures(blocks=[block_id]), as_of=date(2025, 3, 31))
        base = f"/api/books/{book}/versions/2"
        for path in ("charts/account-line", "charts/balances-by-bank"):
            with self.subTest(path=path):
                fig = self.client.get(f"{base}/{path}").json()
                self.assertEqual(
                    [(s["x0"][:10], s["x1"][:10]) for s in fig["layout"].get("shapes", [])],
                    [("2025-01-16", "2025-02-01")],  # the gap, but nothing after the account closed
                )

    def test_closed_account_is_not_behind_and_shading_stops_at_closing(self):
        repo = self.app.state.books
        book = self.client.post("/api/books", json={"name": "Closed"}).json()["id"]
        sheets = simple_sheets()
        sheets["Accounts"]["Closed date"] = "01/03/2025"
        seed = content_from_workbook(sheets).content
        repo.apply_update(uuid.UUID(book), "seed", "s", seed, as_of=date(2025, 3, 31))
        base = f"/api/books/{book}/versions/1"
        self.assertFalse(self.client.get(f"{base}/coverage").json()["accounts"][0]["behind"])
        line = self.client.get(f"{base}/charts/account-line", params={"account": "Bank A"}).json()
        self.assertEqual(
            [(s["x0"][:10], s["x1"][:10]) for s in line["layout"].get("shapes", [])],
            [],  # without the closed date this would shade 2 to 31 March
        )

    def test_coverage_charts_are_gone(self):
        # The frontend draws coverage itself from GET coverage.
        self.assertEqual(self.client.get(f"{self.base}/charts/coverage").status_code, 404)
        self.assertEqual(
            self.client.get(f"{self.base}/charts/account-coverage", params={"account": "Bank A"}).status_code,
            404,
        )


class BooksApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        reset_database().dispose()
        cls.app = create_app(frontend_dir=None, database_url=test_database_url())
        cls.client = signed_in_client(cls.app)
        cls.addClassCleanup(cls.app.state.books.engine.dispose)

    def post_workbook(self, sheets, name=None, filename="book.xlsx"):
        data = {} if name is None else {"name": name}
        return self.client.post(
            "/api/books/from-workbook",
            files={"file": (filename, workbook_bytes(sheets))},
            data=data,
        )

    def new_book(self) -> str:
        response = self.post_workbook(simple_sheets())
        self.assertEqual(response.status_code, 201, response.text)
        return response.json()["id"]

    def add_empty_update(self, book: str) -> None:
        self.app.state.books.apply_update(uuid.UUID(book), "manual", "x", BookContent([], [], {}))

    def test_create_list_rename_delete(self):
        client = self.client
        book = self.post_workbook(simple_sheets(), name="My book").json()
        self.assertEqual((book["name"], book["latest_update"], book["updates"]), ("My book", 1, 1))
        self.assertIn(book["id"], [b["id"] for b in client.get("/api/books").json()])
        renamed = client.patch(f"/api/books/{book['id']}", json={"name": "Renamed"})
        self.assertEqual(renamed.json()["name"], "Renamed")
        self.assertEqual(client.delete(f"/api/books/{book['id']}").status_code, 204)
        self.assertEqual(client.get(f"/api/books/{book['id']}/versions/1/summary").status_code, 404)

    def test_blank_name_is_rejected(self):
        self.assertEqual(self.client.post("/api/books", json={"name": "   "}).status_code, 422)

    def test_default_name_is_file_stem(self):
        book = self.post_workbook(simple_sheets(), filename="Finance 2026.10.09.xlsx").json()
        self.assertEqual(book["name"], "Finance 2026.10.09")

    def test_invalid_workbook_leaves_no_book(self):
        before = len(self.client.get("/api/books").json())
        sheets = simple_sheets()
        del sheets["Bank A"]
        response = self.post_workbook(sheets)
        self.assertEqual(response.status_code, 422)
        self.assertIn("has no sheet named 'Bank A'", response.json()["detail"])
        self.assertEqual(len(self.client.get("/api/books").json()), before)

    def assert_rejected(self, sheets, detail):
        before = len(self.client.get("/api/books").json())
        response = self.post_workbook(sheets)
        self.assertEqual(response.status_code, 422, response.text)
        self.assertEqual(response.json()["detail"], detail)
        self.assertEqual(len(self.client.get("/api/books").json()), before)

    def test_entries_after_closed_date_are_422(self):
        sheets = simple_sheets()
        sheets["Accounts"]["Closed date"] = ["01/02/2025"]
        self.assert_rejected(
            sheets,
            "Sheet 'Bank A' has balance entries after the account's closed date "
            "01/02/2025 in Excel row(s) 4.",
        )

    def test_entry_outside_coverage_is_rejected(self):
        sheets = simple_sheets()
        sheets["Accounts"]["Covered to"] = ["01/02/2025"]
        self.assert_rejected(
            sheets,
            "Sheet 'Bank A' has balance entries outside the account's coverage "
            "(01/01/2025 to 01/02/2025) in Excel row(s) 4.",
        )

    def test_account_sheet_without_rows_is_422(self):
        sheets = simple_sheets()
        sheets["Bank A"] = sheets["Bank A"].iloc[0:0]
        self.assert_rejected(sheets, "Sheet 'Bank A' has no balance entries.")

    def test_accounts_sheet_without_rows_is_422(self):
        sheets = simple_sheets()
        sheets["Accounts"] = sheets["Accounts"].iloc[0:0]
        self.assert_rejected(sheets, "The workbook has no 'Accounts' sheet.")

    def test_seed_version_is_built_once(self):
        with mock.patch("personal_finance.api.books_routes.build_version", wraps=build_version) as built:
            book = self.new_book()
        self.assertEqual(built.call_count, 1)
        with mock.patch("personal_finance.api.versions.build_version") as rebuilt:
            meta = self.client.get(f"/api/books/{book}/versions/1/meta")
        self.assertEqual(meta.status_code, 200, meta.text)
        rebuilt.assert_not_called()
        self.assertEqual(
            (meta.json()["book_id"], meta.json()["update"], meta.json()["as_of"]),
            (book, 1, date.today().isoformat()),
        )
        block = self.client.get(f"/api/books/{book}/versions/1/coverage").json()["accounts"][0]["blocks"][0]
        self.assertEqual((block["update"], block["vintage"]), (1, date.today().isoformat()))

    def test_version_that_cannot_be_built_is_409(self):
        book = self.client.post("/api/books", json={"name": "Broken"}).json()
        seed = content_from_workbook(read_workbook(io.BytesIO(workbook_bytes(simple_sheets()))))
        self.app.state.books.apply_update(
            uuid.UUID(book["id"]), "seed", "s", BookContent(seed.content.accounts, [], {})
        )
        response = self.client.get(f"/api/books/{book['id']}/versions/1/meta")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["detail"], "No account has entries yet.")

    def test_updates_and_file(self):
        content = workbook_bytes(simple_sheets())
        book = self.client.post(
            "/api/books/from-workbook", files={"file": ("seed.xlsx", content)}
        ).json()
        updates = self.client.get(f"/api/books/{book['id']}/updates").json()
        self.assertEqual(
            [(u["seq"], u["kind"], u["can_undo"], u["has_file"]) for u in updates],
            [(1, "seed", True, True)],
        )
        response = self.client.get(f"/api/books/{book['id']}/updates/1/file")
        self.assertEqual(response.content, content)
        self.assertIn('filename="seed.xlsx"', response.headers["content-disposition"])

    def test_update_without_file_is_404(self):
        book = self.client.post("/api/books", json={"name": "Empty"}).json()
        self.add_empty_update(book["id"])
        response = self.client.get(f"/api/books/{book['id']}/updates/1/file")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["detail"], "This update has no file.")

    def test_non_latin1_file_name_downloads(self):
        content = workbook_bytes(simple_sheets())
        book = self.client.post(
            "/api/books/from-workbook", files={"file": ("Finance – Ж 2026.xlsx", content)}
        )
        self.assertEqual(book.status_code, 201, book.text)
        response = self.client.get(f"/api/books/{book.json()['id']}/updates/1/file")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, content)
        self.assertIn(
            "filename*=UTF-8''Finance%20%E2%80%93%20%D0%96%202026.xlsx",
            response.headers["content-disposition"],
        )

    def test_failed_seed_leaves_no_book(self):
        before = len(self.client.get("/api/books").json())
        with mock.patch.object(BookRepository, "apply_update", side_effect=RuntimeError("boom")):
            response = signed_in_client(self.app, raise_server_exceptions=False).post(
                "/api/books/from-workbook",
                files={"file": ("book.xlsx", workbook_bytes(simple_sheets()))},
            )
        self.assertEqual(response.status_code, 500)
        self.assertEqual(len(self.client.get("/api/books").json()), before)

    def test_meta_as_of_is_the_update_date(self):
        book = self.client.post("/api/books", json={"name": "Past"}).json()
        seed = content_from_workbook(read_workbook(io.BytesIO(workbook_bytes(simple_sheets()))))
        self.app.state.books.apply_update(
            uuid.UUID(book["id"]), "seed", "s", seed.content, as_of=date(2025, 2, 1)
        )
        meta = self.client.get(f"/api/books/{book['id']}/versions/1/meta").json()
        self.assertEqual((meta["as_of"], meta["date_max"]), ("2025-02-01", "2025-03-01"))

    def test_meta_accounts_have_uids(self):
        book = self.client.post("/api/books", json={"name": "Uids"}).json()["id"]
        seed = content_from_workbook(bank_and_investment_sheets()).content
        self.app.state.books.apply_update(uuid.UUID(book), "seed", "s", seed)
        meta = self.client.get(f"/api/books/{book}/versions/1/meta").json()
        uids = {a.account_id: str(a.account_uid) for a in seed.accounts}
        by_id = {a["id"]: a for a in meta["accounts"]}
        self.assertNotIn("Holdings", by_id)
        for acc in meta["accounts"]:
            self.assertEqual(acc["uid"], uids[acc["id"]])
        self.assertEqual(by_id["Bank A"]["uid"], uids["Bank A"])
        self.assertEqual(by_id["Broker"]["uid"], uids["Broker"])

    def test_undo_then_version_is_409(self):
        client, book = self.client, self.new_book()
        client.get(f"/api/books/{book}/versions/1/summary")  # warm the cache
        self.assertTrue(client.post(f"/api/books/{book}/updates/1/undo").json()["undone"])
        self.assertEqual(client.get(f"/api/books/{book}/versions/1/summary").status_code, 409)
        self.assertIsNone(client.get(f"/api/books/{book}").json()["latest_update"])

    def test_undo_non_latest_is_409(self):
        book = self.new_book()
        self.add_empty_update(book)
        response = self.client.post(f"/api/books/{book}/updates/1/undo")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["detail"], "Only the latest update can be undone.")

    def test_version_meta_has_as_of(self):
        book = self.new_book()
        meta = self.client.get(f"/api/books/{book}/versions/1/meta").json()
        self.assertEqual((meta["update"], meta["as_of"]), (1, date.today().isoformat()))
        self.assertEqual(meta["book_id"], book)

    def test_empty_book_has_no_version(self):
        book = self.client.post("/api/books", json={"name": "Empty"}).json()
        self.assertIsNone(book["latest_update"])
        self.assertEqual(self.client.get(f"/api/books/{book['id']}/versions/1/meta").status_code, 409)

    def test_unknown_book_and_version(self):
        self.assertEqual(self.client.get(f"/api/books/{MISSING}").status_code, 404)
        self.assertEqual(self.client.get(f"/api/books/{MISSING}/updates").status_code, 404)
        self.assertEqual(self.client.patch(f"/api/books/{MISSING}", json={"name": "x"}).status_code, 404)
        self.assertEqual(self.client.delete(f"/api/books/{MISSING}").status_code, 404)
        book = self.new_book()
        response = self.client.get(f"/api/books/{book}/versions/9/summary")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["detail"], "This version doesn't exist or was undone.")


if __name__ == "__main__":
    unittest.main()
