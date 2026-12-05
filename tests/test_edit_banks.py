import unittest
from uuid import uuid4

from fastapi.testclient import TestClient

from personal_finance.api.main import create_app
from tests.db_support import reset_database, test_database_url
from tests.offline_prices import setUpModule, tearDownModule  # noqa: F401

ACC = {"account_id": "Current", "account_number": None, "type": "Current", "currency": "GBP",
       "closed": False, "closed_date": None}
STALE = "This Book changed since you opened it. Reload to see the latest version."


class EditBankApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        reset_database().dispose()
        cls.app = create_app(frontend_dir=None, database_url=test_database_url())
        cls.client = TestClient(cls.app)
        cls.addClassCleanup(cls.app.state.books.engine.dispose)

    def book(self):
        """A Book with Northbank (one account) and Westgate Bank (one account); latest update 2."""
        book = self.client.post("/api/books", json={"name": "B"}).json()["id"]
        for n, (account_id, bank) in enumerate([("Current", "Northbank"), ("Card", "Westgate Bank")]):
            r = self.client.post(f"/api/books/{book}/accounts", json={
                "base_update": n or None,
                "account": {**ACC, "account_id": account_id, "new_bank": {"name": bank, "color": "#123456"}}})
            self.assertEqual(r.status_code, 201, r.text)
        return book

    def banks(self, book):
        r = self.client.get(f"/api/books/{book}/banks")
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def uid(self, book, name):
        return next(b["bank_uid"] for b in self.banks(book)["banks"] if b["name"] == name)

    def patch(self, book, uid, base=2, **fields):
        return self.client.patch(f"/api/books/{book}/banks/{uid}", json={"base_update": base, **fields})

    def test_get_banks_lists_counts(self):
        book = self.book()
        out = self.banks(book)
        self.assertEqual(out["base_update"], 2)
        self.assertEqual([(b["name"], b["holdings"], b["accounts"]) for b in out["banks"]],
                         [("Northbank", False, 1), ("Westgate Bank", False, 1), ("Holdings", True, 0)])

    def test_accounts_carry_bank_colour(self):
        book = self.book()
        accounts = self.client.get(f"/api/books/{book}/accounts").json()["accounts"]
        self.assertEqual([(a["bank"], a["bank_color"]) for a in accounts],
                         [("Northbank", "#123456"), ("Westgate Bank", "#123456")])

    def test_rename(self):
        book = self.book()
        r = self.patch(book, self.uid(book, "Northbank"), name=" North Bank ")
        self.assertEqual((r.status_code, r.json()["kind"], r.json()["summary"]),
                         (201, "bank change", "Renamed bank Northbank to North Bank"), r.text)
        accounts = self.client.get(f"/api/books/{book}/accounts").json()["accounts"]
        self.assertEqual(accounts[0]["bank"], "North Bank")

    def test_rename_case_only(self):
        book = self.book()
        r = self.patch(book, self.uid(book, "Northbank"), name="northbank")
        self.assertEqual(r.status_code, 201, r.text)

    def test_color(self):
        book = self.book()
        r = self.patch(book, self.uid(book, "Northbank"), color="#ABCDEF")
        self.assertEqual(r.json()["summary"], "Changed the colour of Northbank")
        self.assertEqual(next(b["color"] for b in self.banks(book)["banks"] if b["name"] == "Northbank"), "#abcdef")

    def test_both(self):
        book = self.book()
        r = self.patch(book, self.uid(book, "Northbank"), name="North Bank", color="#abcdef")
        self.assertEqual(r.json()["summary"], "Renamed bank Northbank to North Bank and changed its colour")

    def test_duplicate(self):
        book = self.book()
        r = self.patch(book, self.uid(book, "Northbank"), name="westgate bank")
        self.assertEqual((r.status_code, r.json()["detail"]), (422, [
            {"loc": ["body", "name"], "msg": "There is already a bank called Westgate Bank."}]))

    def test_reserved(self):
        book = self.book()
        r = self.patch(book, self.uid(book, "Northbank"), name="No bank")
        self.assertEqual(r.json()["detail"], [{"loc": ["body", "name"], "msg": "'No bank' is a reserved name."}])

    def test_holdings_color_ok_and_rename_refused(self):
        book = self.book()
        uid = self.uid(book, "Holdings")
        r = self.patch(book, uid, name="Shares")
        self.assertEqual(r.json()["detail"], [
            {"loc": ["body", "name"], "msg": "The Holdings colour can be changed, not its name."}])
        r = self.patch(book, uid, color="#010203")
        self.assertEqual(r.status_code, 201, r.text)

    def test_bad_color(self):
        book = self.book()
        r = self.patch(book, self.uid(book, "Northbank"), color="blue")
        self.assertEqual(r.json()["detail"], [{"loc": ["body", "color"], "msg": "Colour must look like #1a2b3c."}])

    def test_nothing_to_save(self):
        book = self.book()
        r = self.patch(book, self.uid(book, "Northbank"), name="Northbank", color="#123456")
        self.assertEqual(r.json()["detail"], [{"loc": ["body"], "msg": "Nothing to save."}])

    def test_unknown_bank(self):
        book = self.book()
        r = self.patch(book, str(uuid4()), color="#123456")
        self.assertEqual(r.json()["detail"], [{"loc": ["path", "bank_uid"], "msg": "Unknown bank."}])

    def test_stale_409(self):
        book = self.book()
        r = self.patch(book, self.uid(book, "Northbank"), base=1, color="#abcdef")
        self.assertEqual((r.status_code, r.json()["detail"]), (409, STALE))

    def test_undo_restores_name_and_color(self):
        book = self.book()
        uid = self.uid(book, "Northbank")
        self.patch(book, uid, name="North Bank", color="#abcdef")
        self.assertEqual(self.client.post(f"/api/books/{book}/updates/3/undo").status_code, 200)
        bank = next(b for b in self.banks(book)["banks"] if b["bank_uid"] == uid)
        self.assertEqual((bank["name"], bank["color"]), ("Northbank", "#123456"))


if __name__ == "__main__":
    unittest.main()
