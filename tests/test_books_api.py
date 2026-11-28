import unittest
import uuid
from datetime import date

from fastapi.testclient import TestClient

from personal_finance.api.main import create_app
from personal_finance.books.content import BookContent
from tests.book_fixtures import simple_sheets
from tests.db_support import reset_database, test_database_url
from tests.offline_prices import setUpModule, tearDownModule  # noqa: F401
from tests.test_api import workbook_bytes

MISSING = "00000000-0000-0000-0000-000000000000"


class BooksApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        reset_database().dispose()
        cls.app = create_app(frontend_dir=None, database_url=test_database_url())
        cls.client = TestClient(cls.app)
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
        self.assertEqual(self.client.get(f"/api/books/{book['id']}/updates/1/file").status_code, 404)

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
