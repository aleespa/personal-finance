import unittest
from unittest import mock
from uuid import UUID

from personal_finance.api.main import create_app
from tests.auth_client import signed_in_client
from tests.db_support import reset_database, test_database_url
from tests.offline_prices import setUpModule, tearDownModule  # noqa: F401

ACC = {"account_id": "Harbor Saver", "account_number": "  ", "type": "Savings",
       "currency": "GBP", "closed": False, "closed_date": None}
ACC2 = {**ACC, "account_id": "Second"}
INV = {**ACC, "account_id": "Fund Pot", "type": "Investment"}
STALE = "This Book changed since you opened it. Reload to see the latest version."
MISSING = "00000000-0000-0000-0000-000000000000"


def entry(date, balance, **extra):
    return {"date": f"{date}T00:00:00", "balance": balance, **extra}


class EditApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        reset_database().dispose()
        cls.app = create_app(frontend_dir=None, database_url=test_database_url())
        cls.client = signed_in_client(cls.app)
        cls.addClassCleanup(cls.app.state.books.engine.dispose)

    def new_book(self) -> str:
        return self.client.post("/api/books", json={"name": "Empty"}).json()["id"]

    def add_account(self, book, account=ACC, base=None):
        r = self.client.post(f"/api/books/{book}/accounts", json={"base_update": base, "account": account})
        self.assertEqual(r.status_code, 201, r.text)
        return r

    def uid(self, book, n=0):
        return self.client.get(f"/api/books/{book}/accounts").json()["accounts"][n]["uid"]

    def put_entries(self, book, uid, base, entries, new_tickers=None):
        return self.client.put(
            f"/api/books/{book}/accounts/{uid}/entries",
            json={"base_update": base, "entries": entries, "new_tickers": new_tickers or {}},
        )

    def book_with_entries(self):
        book = self.new_book()
        self.add_account(book)
        uid = self.uid(book)
        r = self.put_entries(book, uid, 1, [entry("2025-01-31", 100.0), entry("2025-02-28", 130.0)])
        self.assertEqual(r.status_code, 201, r.text)
        return book, uid

    def test_add_account_to_empty_book_then_entries(self):
        client = self.client
        book = self.new_book()
        r = self.add_account(book)
        self.assertEqual((r.json()["seq"], r.json()["kind"], r.json()["can_undo"]), (1, "account change", True))
        self.assertEqual(client.get(f"/api/books/{book}/versions/1/meta").status_code, 409)
        listed = client.get(f"/api/books/{book}/accounts").json()
        self.assertEqual(listed["base_update"], 1)
        self.assertEqual(
            (listed["accounts"][0]["bank"], listed["accounts"][0]["account_number"], listed["accounts"][0]["entries"]),
            (None, None, 0),
        )
        r = self.put_entries(book, listed["accounts"][0]["uid"], 1, [entry("2025-01-31", 100.0)])
        self.assertEqual(r.json()["summary"], "Edited Harbor Saver: 1 added, covered to 31 Jan 2025 (+1 block)")
        self.assertEqual(client.get(f"/api/books/{book}/versions/2/meta").status_code, 200)

    def test_empty_book_lists_no_accounts(self):
        listed = self.client.get(f"/api/books/{self.new_book()}/accounts").json()
        self.assertEqual(listed, {"base_update": None, "accounts": []})

    def test_stale_base_update_is_409_and_writes_nothing(self):
        book = self.new_book()
        self.add_account(book)
        second = self.client.post(f"/api/books/{book}/accounts", json={"base_update": None, "account": ACC2})
        self.assertEqual((second.status_code, second.json()["detail"]), (409, STALE))
        self.add_account(book, ACC2, base=1)
        third = self.client.post(f"/api/books/{book}/accounts", json={"base_update": 1, "account": INV})
        self.assertEqual((third.status_code, third.json()["detail"]), (409, STALE))
        self.assertEqual(len(self.client.get(f"/api/books/{book}/updates").json()), 2)

    def test_stale_request_is_409_even_if_also_invalid(self):
        book = self.new_book()
        self.add_account(book)
        self.add_account(book, ACC2, base=1)
        r = self.client.post(f"/api/books/{book}/accounts", json={"base_update": 1, "account": ACC2})
        self.assertEqual((r.status_code, r.json()["detail"]), (409, STALE))
        uid = self.uid(book)
        r = self.client.delete(f"/api/books/{book}/accounts/{uid}", params={"base_update": 1})
        self.assertEqual((r.status_code, r.json()["detail"]), (409, STALE))
        self.assertEqual(len(self.client.get(f"/api/books/{book}/updates").json()), 2)

    def test_aware_entry_date_is_422(self):
        book, uid = self.book_with_entries()
        r = self.put_entries(book, uid, 2, [{"date": "2025-03-31T00:00:00Z", "balance": 1.0}])
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()["detail"][0]["loc"], ["body", "entries", 0, "date"])
        self.assertIn("without a time zone", r.json()["detail"][0]["msg"])

    def test_missing_base_update_is_422(self):
        book = self.new_book()
        r = self.client.post(f"/api/books/{book}/accounts", json={"account": ACC})
        self.assertEqual(r.status_code, 422)

    def test_edit_and_reorder_accounts(self):
        book = self.new_book()
        self.add_account(book)
        self.add_account(book, ACC2, base=1)
        uid = self.uid(book)
        r = self.client.patch(
            f"/api/books/{book}/accounts/{uid}",
            json={"base_update": 2, "account": {**ACC, "account_id": "Renamed"}},
        )
        self.assertEqual((r.status_code, r.json()["seq"]), (201, 3))
        uids = [a["uid"] for a in self.client.get(f"/api/books/{book}/accounts").json()["accounts"]]
        r = self.client.put(
            f"/api/books/{book}/accounts/order", json={"base_update": 3, "account_uids": uids[::-1]},
        )
        self.assertEqual((r.status_code, r.json()["summary"]), (201, "Reordered accounts"))
        names = [a["account_id"] for a in self.client.get(f"/api/books/{book}/accounts").json()["accounts"]]
        self.assertEqual(names, ["Second", "Renamed"])

    def test_invalid_account_is_422_with_location(self):
        book = self.new_book()
        r = self.client.post(
            f"/api/books/{book}/accounts", json={"base_update": None, "account": {**ACC, "account_id": "total"}},
        )
        self.assertEqual(r.status_code, 422)
        self.assertIn(["body", "account", "account_id"], [p["loc"] for p in r.json()["detail"]])

    def test_invalid_entries_are_422_with_locations(self):
        book, uid = self.book_with_entries()
        r = self.put_entries(book, uid, 2, [
            entry("2025-03-31", 1.0), entry("2025-01-01", 2.0, id=99999),
        ])
        self.assertEqual(r.status_code, 422)
        locs = [p["loc"] for p in r.json()["detail"]]
        self.assertIn(["body", "entries", 1, "date"], locs)
        self.assertIn(["body", "entries", 1, "id"], locs)
        r = self.put_entries(book, uid, 2, [entry("2025-03-31", "abc")])
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()["detail"][0]["loc"], ["body", "entries", 0, "balance"])

    def test_unbuildable_result_is_422_on_body(self):
        book = self.new_book()
        self.add_account(book)
        uid = self.uid(book)
        with mock.patch("personal_finance.api.edit_routes.build_version", side_effect=ValueError("Cannot build.")) as build:
            r = self.put_entries(book, uid, 1, [entry("2025-01-31", 1.0)])
            self.assertEqual(r.status_code, 422)
            self.assertEqual(r.json()["detail"], [{"loc": ["body"], "msg": "Cannot build."}])
            self.assertEqual(len(self.client.get(f"/api/books/{book}/updates").json()), 1)
            # Content without entries isn't built at all.
            self.add_account(book, ACC2, base=1)
            build.assert_called_once()

    def test_the_saved_version_is_the_one_the_database_gives(self):
        """A save keeps the version it built; it must match one read back from the database."""
        versions, client = self.app.state.versions, self.client
        book = self.new_book()
        self.add_account(book, {**ACC, "new_bank": {"name": "Northbank", "color": "#2A78D6"}})
        self.add_account(book, INV, base=1)
        uid, fund = self.uid(book), self.uid(book, 1)
        trade = {"isin": "XS0000000001", "name": "Demo Fund", "type": "Buy", "shares": 2, "price": 5, "amount": 10}
        base = f"/api/books/{book}"
        steps = [
            lambda n: client.put(f"{base}/accounts/{uid}/entries", json={"base_update": n, "entries": [
                entry("2025-01-31", 100.0), entry("2025-01-31", 90.0), entry("2025-02-28", 130.0, description="Pay")]}),
            lambda n: client.put(f"{base}/accounts/{fund}/entries", json={
                "base_update": n, "entries": [entry("2025-02-01", 50.0), entry("2025-02-02", 40.0, trade=trade)],
                "new_tickers": {"XS0000000001": "DEMO1.L"}}),
            lambda n: client.post(f"{base}/accounts/{uid}/coverage", json={
                "base_update": n, "start": "2025-02-10", "end": "2025-02-12", "confirm": True}),
            lambda n: client.put(f"{base}/accounts/order", json={"base_update": n, "account_uids": [fund, uid]}),
            lambda n: client.patch(f"{base}/accounts/{fund}", json={"base_update": n, "account": {
                **INV, "account_id": "Renamed", "new_bank": {"name": "Eastbank", "color": "#eb6834"}}}),
            lambda n: client.put(f"{base}/tickers", json={"base_update": n, "tickers": {"XS0000000001": None}}),
        ]
        pages = ["meta", "summary", "accounts", "banks", "coverage", "balances", "investments",
                 "charts/balances-by-bank?view=account", "charts/balance-treemap"]
        for n, step in enumerate(steps, 2):
            r = step(n)
            self.assertEqual(r.status_code, 201, r.text)
            with self.subTest(r.json()["summary"]):
                version = f"{base}/versions/{n + 1}"
                with mock.patch("personal_finance.api.versions.build_version") as rebuilt:
                    kept = [client.get(f"{version}/{page}") for page in pages]
                rebuilt.assert_not_called()
                versions.forget(UUID(book))
                for page, response in zip(pages, kept):
                    if not (page == "investments" and n == 2):  # no trades yet
                        self.assertEqual(response.status_code, 200, page)
                    self.assertEqual(response.json(), client.get(f"{version}/{page}").json(), page)
                saved = versions.get(UUID(book), n + 1)
                self.assertEqual(set(saved.coverage), set(saved.coverage_uids))

    def test_delete_with_entries_needs_confirmation(self):
        book, uid = self.book_with_entries()
        url = f"/api/books/{book}/accounts/{uid}"
        r = self.client.delete(url, params={"base_update": 2})
        self.assertEqual(r.status_code, 409)
        self.assertIn("2 entries", r.json()["detail"])
        r = self.client.delete(url, params={"base_update": 2, "with_entries": "true"})
        self.assertEqual((r.status_code, r.json()["seq"]), (201, 3))
        self.assertEqual(self.client.get(f"/api/books/{book}/accounts").json()["accounts"], [])

    def test_delete_without_entries_and_stale(self):
        book = self.new_book()
        self.add_account(book)
        uid = self.uid(book)
        self.assertEqual(self.client.delete(f"/api/books/{book}/accounts/{uid}").status_code, 422)
        r = self.client.delete(f"/api/books/{book}/accounts/{uid}", params={"base_update": 5})
        self.assertEqual(r.status_code, 409)
        r = self.client.delete(f"/api/books/{book}/accounts/{uid}", params={"base_update": 1})
        self.assertEqual(r.status_code, 201)

    def test_edit_is_undoable(self):
        book, uid = self.book_with_entries()
        entries = self.client.get(f"/api/books/{book}/accounts/{uid}/entries").json()["entries"]
        edited = [{"id": entries[0]["id"], "date": entries[0]["date"], "balance": 555.0},
                  {"id": entries[1]["id"], "date": entries[1]["date"], "balance": entries[1]["balance"]}]
        r = self.put_entries(book, uid, 2, edited)
        self.assertEqual((r.status_code, r.json()["seq"]), (201, 3))
        self.assertEqual(
            self.client.get(f"/api/books/{book}/accounts/{uid}/entries").json()["entries"][0]["balance"], 555.0,
        )
        self.assertEqual(self.client.post(f"/api/books/{book}/updates/3/undo").status_code, 200)
        shown = self.client.get(f"/api/books/{book}/accounts/{uid}/entries").json()
        self.assertEqual((shown["base_update"], shown["entries"][0]["balance"]), (2, 100.0))

    def test_entries_get_shapes(self):
        book = self.new_book()
        self.add_account(book, INV)
        uid = self.uid(book)
        trade = {"isin": "xs0000000001", "name": "Fund Z", "type": "Sell", "shares": 2.0, "price": 5.0, "amount": 10.0}
        r = self.put_entries(
            book, uid, 1,
            [entry("2025-01-31", 100.0, description=" first "), entry("2025-02-28", 110.0, trade=trade)],
            {"xs0000000001": "FUNDZ.L"},
        )
        self.assertEqual(r.status_code, 201, r.text)
        shown = self.client.get(f"/api/books/{book}/accounts/{uid}/entries").json()
        first, second = shown["entries"]
        self.assertEqual((first["change"], first["description"], first["trade"]), (None, "first", None))
        self.assertEqual(second["change"], 10.0)
        self.assertEqual((second["trade"]["shares"], second["trade"]["type"], second["trade"]["isin"]),
                         (2.0, "Sell", "XS0000000001"))
        self.assertEqual(shown["tickers"], {"XS0000000001": "FUNDZ.L"})
        self.assertEqual(shown["account"]["uid"], uid)

    def test_tickers_get_and_put(self):
        book = self.new_book()
        self.add_account(book, INV)
        uid = self.uid(book)
        buy = {"isin": "XS0000000001", "name": "Fund Z", "type": "Buy", "shares": 3.0, "price": 5.0, "amount": 15.0}
        sell = {**buy, "type": "Sell"}
        self.put_entries(
            book, uid, 1,
            [entry("2025-01-31", 100.0, trade=buy), entry("2025-02-28", 115.0, trade=sell)],
        )
        got = self.client.get(f"/api/books/{book}/tickers").json()
        self.assertEqual(got["base_update"], 2)
        self.assertEqual(got["tickers"], [{"isin": "XS0000000001", "name": "Fund Z", "yf_name": None, "held": False}])
        r = self.client.put(f"/api/books/{book}/tickers", json={"base_update": 2, "tickers": {"xs0000000001": "FUNDZ.L"}})
        self.assertEqual((r.status_code, r.json()["kind"]), (201, "ticker change"))
        got = self.client.get(f"/api/books/{book}/tickers").json()
        self.assertEqual(got["tickers"][0]["yf_name"], "FUNDZ.L")
        r = self.client.put(f"/api/books/{book}/tickers", json={"base_update": 3, "tickers": {"XS0000000001": "FUNDZ.L"}})
        self.assertEqual((r.status_code, r.json()["detail"][0]["msg"]), (422, "Nothing to save."))

    def test_unknown_book_is_404_and_unknown_account_422(self):
        client = self.client
        for r in (
            client.get(f"/api/books/{MISSING}/accounts"),
            client.get(f"/api/books/{MISSING}/tickers"),
            client.post(f"/api/books/{MISSING}/accounts", json={"base_update": None, "account": ACC}),
        ):
            self.assertEqual(r.status_code, 404)
        book = self.new_book()
        self.add_account(book)
        self.assertEqual(client.get(f"/api/books/{book}/accounts/{MISSING}/entries").status_code, 422)
        r = self.put_entries(book, MISSING, 1, [entry("2025-01-31", 1.0)])
        self.assertEqual((r.status_code, r.json()["detail"][0]["loc"]), (422, ["path", "account_uid"]))

    def test_coverage_entries_get_and_extend(self):
        book, uid = self.book_with_entries()
        got = self.client.get(f"/api/books/{book}/accounts/{uid}/entries").json()
        self.assertEqual(got["covered_through"], "2025-02-28")
        (b,) = got["blocks"]
        self.assertEqual((b["start"], b["end"], b["update"]), ("2025-01-31", "2025-02-28", 2))
        self.assertIsNotNone(b["vintage"])
        entries = [entry("2025-01-31", 100.0), entry("2025-02-28", 130.0), entry("2025-03-10", 5.0)]
        entries[0]["id"], entries[1]["id"] = got["entries"][0]["id"], got["entries"][1]["id"]
        r = self.client.put(
            f"/api/books/{book}/accounts/{uid}/entries",
            json={"base_update": 2, "entries": entries, "covered_to": "2025-03-15"},
        )
        self.assertEqual(r.status_code, 201, r.text)
        got = self.client.get(f"/api/books/{book}/accounts/{uid}/entries").json()
        self.assertEqual(got["covered_through"], "2025-03-15")
        listed = self.client.get(f"/api/books/{book}/accounts").json()["accounts"][0]
        self.assertEqual((listed["covered_through"], listed["gaps"], listed["gap_days"]), ("2025-03-15", 0, 0))

    def test_coverage_declare_409_then_confirm_201_and_gaps(self):
        book, uid = self.book_with_entries()
        url = f"/api/books/{book}/accounts/{uid}/coverage"
        body = {"base_update": 2, "start": "2025-02-01", "end": "2025-02-10", "confirm": False}
        r = self.client.post(url, json=body)
        self.assertEqual(r.status_code, 409, r.text)
        self.assertIn("is already covered", r.json()["detail"])
        r = self.client.post(url, json={**body, "confirm": True})
        self.assertEqual((r.status_code, r.json()["kind"]), (201, "coverage"), r.text)
        r = self.client.post(url, json={"base_update": 3, "start": "2025-04-01", "end": "2025-04-05"})
        self.assertEqual(r.status_code, 201, r.text)
        listed = self.client.get(f"/api/books/{book}/accounts").json()["accounts"][0]
        self.assertEqual((listed["covered_through"], listed["gaps"], listed["gap_days"]), ("2025-04-05", 1, 31))

    def book_with_two_blocks(self):
        book, uid = self.book_with_entries()  # block 31/01 to 28/02/2025, update 2
        r = self.client.post(
            f"/api/books/{book}/accounts/{uid}/coverage",
            json={"base_update": 2, "start": "2025-03-01", "end": "2025-03-31"},
        )
        self.assertEqual(r.status_code, 201, r.text)
        return book, uid

    def test_remove_coverage_409_then_confirm_then_undo(self):
        book, uid = self.book_with_two_blocks()
        url = f"/api/books/{book}/accounts/{uid}/coverage/remove"
        blocks = self.client.get(f"/api/books/{book}/accounts/{uid}/entries").json()["blocks"]
        self.assertEqual([b["start"] for b in blocks], ["2025-01-31", "2025-03-01"])
        r = self.client.post(url, json={"base_update": 3, "start": "2025-03-01"})
        self.assertEqual(r.status_code, 409, r.text)
        self.assertIn("removing coverage from 01/03/2025", r.json()["detail"])
        r = self.client.post(url, json={"base_update": 3, "start": "2025-03-01", "confirm": True})
        self.assertEqual((r.status_code, r.json()["kind"]), (201, "coverage"), r.text)
        after = self.client.get(f"/api/books/{book}/accounts/{uid}/entries").json()
        self.assertEqual([b["start"] for b in after["blocks"]], ["2025-01-31"])
        self.assertTrue(self.client.post(f"/api/books/{book}/updates/4/undo").json()["undone"])
        restored = self.client.get(f"/api/books/{book}/accounts/{uid}/entries").json()
        self.assertEqual(restored["blocks"], blocks)

    def test_remove_coverage_bad_start_is_422_and_stale_is_409(self):
        book, uid = self.book_with_two_blocks()
        url = f"/api/books/{book}/accounts/{uid}/coverage/remove"
        r = self.client.post(url, json={"base_update": 3, "start": "2025-03-02", "confirm": True})
        self.assertEqual(r.status_code, 422, r.text)
        self.assertEqual(r.json()["detail"][0]["loc"], ["body", "start"])
        r = self.client.post(url, json={"base_update": 1, "start": "2025-03-01", "confirm": True})
        self.assertEqual((r.status_code, r.json()["detail"]), (409, STALE))

    def test_remove_all_coverage_of_the_only_account(self):
        book, uid = self.book_with_two_blocks()
        r = self.client.post(
            f"/api/books/{book}/accounts/{uid}/coverage/remove",
            json={"base_update": 3, "start": "2025-01-31", "confirm": True},
        )
        self.assertEqual(r.status_code, 201, r.text)
        self.assertIn("2 blocks, 2 entries removed", r.json()["summary"])
        self.assertEqual(self.client.get(f"/api/books/{book}/versions/4/meta").status_code, 409)

    def test_coverage_stale_is_409_first(self):
        book, uid = self.book_with_entries()
        r = self.client.post(
            f"/api/books/{book}/accounts/{uid}/coverage",
            json={"base_update": 1, "start": "2025-05-02", "end": "2025-05-01"},
        )
        self.assertEqual((r.status_code, r.json()["detail"]), (409, STALE))


if __name__ == "__main__":
    unittest.main()
