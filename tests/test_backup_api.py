import io
import json
import unittest
import zipfile
from datetime import date
from uuid import UUID

from fastapi.testclient import TestClient

from personal_finance.api.main import create_app
from personal_finance.books.backup import TABLES, read_backup
from personal_finance.db.migrate import revision_history
from tests import import_fixtures as fx
from tests.db_support import reset_database, test_database_url
from tests.offline_prices import setUpModule, tearDownModule  # noqa: F401

CARD = {"account_id": "Demo Card", "bank": "Demo", "account_number": None, "type": "Credit Card",
        "currency": "GBP", "closed": False, "closed_date": None}


def positional(data):
    importer_pos = {row["id"]: n for n, row in enumerate(data.tables["importers"])}
    out = {}
    for table in TABLES:
        out[table] = [
            {**row, "id": n, **({"importer_row": importer_pos.get(row["importer_row"])} if table == "updates" else {})}
            for n, row in enumerate(data.tables[table])
        ]
    return out


class BackupApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        reset_database().dispose()
        cls.app = create_app(frontend_dir=None, database_url=test_database_url())
        cls.client = TestClient(cls.app)
        cls.addClassCleanup(cls.app.state.books.engine.dispose)
        cls.book = cls.rich_book()

    @classmethod
    def ok(cls, response, status=201):
        assert response.status_code == status, response.text
        return response.json()

    @classmethod
    def base(cls, book):
        return cls.client.get(f"/api/books/{book}/importers").json()["base_update"]

    @classmethod
    def rich_book(cls):
        c = cls.client
        with open("data/demo_data.xlsx", "rb") as f:
            book = cls.ok(c.post("/api/books/from-workbook", files={"file": ("demo_data.xlsx", f.read())}))["id"]
        url = f"/api/books/{book}"
        cls.ok(c.post(f"{url}/accounts", json={"base_update": cls.base(book), "account": CARD}))
        uid = {a["account_id"]: a["uid"] for a in c.get(f"{url}/accounts").json()["accounts"]}["Demo Card"]
        upload, source = fx.card_xlsx()

        def add_importer(name):
            cls.ok(c.post(f"{url}/importers", json={
                "base_update": cls.base(book), "name": name, "source": source, "account_uid": uid, "routes": None}))
            return next(i["importer_uid"] for i in c.get(f"{url}/importers").json()["importers"] if i["name"] == name)

        def run_import(importer, **fields):
            data = {"importer_uid": importer, "base_update": str(cls.base(book)), **fields}
            return cls.ok(c.post(f"{url}/imports", data=data, files={"file": upload}))["seq"]

        importer = add_importer("Card")
        run_import(importer, opening_balances=json.dumps({uid: 0}))
        cls.ok(c.patch(f"{url}/importers/{importer}", json={
            "base_update": cls.base(book), "name": "Card statement", "source": source, "account_uid": uid,
            "routes": None}))
        tickers = c.get(f"{url}/tickers").json()
        cls.ok(c.put(f"{url}/tickers", json={
            "base_update": tickers["base_update"],
            "tickers": {**{t["isin"]: t["yf_name"] for t in tickers["tickers"]}, "XS0000000009": "DEMOZ.L"}}))
        cls.ok(c.post(f"{url}/accounts/{uid}/coverage",
                      json={"base_update": cls.base(book), "start": "2026-08-21", "end": "2026-08-31"}))
        cls.ok(c.post(f"{url}/accounts/{uid}/coverage/remove",
                      json={"base_update": cls.base(book), "start": "2026-08-21", "confirm": True}))

        def edit_entries(description):
            current = c.get(f"{url}/accounts/{uid}/entries").json()["entries"]
            entries = [{"id": e["id"], "date": e["date"], "balance": e["balance"], "description": e["description"]}
                       for e in current]
            entries.append({"date": "2026-08-20T18:30:15.250000", "balance": 0.1 + 0.2, "description": description})
            return cls.ok(c.put(f"{url}/accounts/{uid}/entries",
                                json={"base_update": cls.base(book), "entries": entries}))["seq"]

        seq = edit_entries("Refund")
        cls.ok(c.post(f"{url}/updates/{seq}/undo"), 200)
        edit_entries("Refund ñ")
        second = add_importer("Card again")
        seq = run_import(second, confirm="true", opening_balances=json.dumps({uid: 0}))
        cls.ok(c.post(f"{url}/updates/{seq}/undo"), 200)
        cls.ok(c.post(f"{url}/updates/{seq - 1}/undo"), 200)
        return book

    def backup(self, book):
        r = self.client.get(f"/api/books/{book}/backup")
        self.assertEqual(r.status_code, 200, r.text)
        return r

    def restore(self, blob):
        r = self.client.post("/api/books/restore", files={"file": ("b.pfbook.zip", blob, "application/zip")})
        self.assertEqual(r.status_code, 201, r.text)
        return r.json()

    def snapshot(self, book):
        """Everything the app shows for a Book, keyed by request."""
        c, url = self.client, f"/api/books/{self.book if book is None else book}"
        updates = c.get(f"{url}/updates").json()
        out = {"updates": updates}
        for u in updates:
            if u["has_file"]:
                out[f"file {u['seq']}"] = c.get(f"{url}/updates/{u['seq']}/file").content
            if not u["undone"]:
                for path in ("accounts", "coverage"):
                    out[f"{path} {u['seq']}"] = c.get(f"{url}/versions/{u['seq']}/{path}").json()
        accounts = c.get(f"{url}/accounts").json()
        out["edit accounts"] = accounts
        for a in accounts["accounts"]:
            entries = c.get(f"{url}/accounts/{a['uid']}/entries").json()
            # Entry ids are row ids, which a restore renumbers; compare them by position.
            entries["entries"] = [{**e, "id": n} for n, e in enumerate(entries["entries"])]
            out[f"entries {a['uid']}"] = entries
        for path in ("importers", "tickers"):
            out[path] = c.get(f"{url}/{path}").json()
        return out

    def test_round_trip(self):
        r = self.backup(self.book)
        self.assertEqual(r.headers["content-type"], "application/zip")
        restored = self.restore(r.content)
        self.assertNotEqual(restored["id"], self.book)
        original = self.client.get(f"/api/books/{self.book}").json()
        self.assertEqual({**restored, "id": None}, {**original, "id": None})
        self.assertEqual(self.snapshot(restored["id"]), self.snapshot(self.book))

    def test_backup_of_restored_matches(self):
        first = read_backup(self.backup(self.book).content, revision_history())
        restored = self.restore(self.backup(self.book).content)
        second = read_backup(self.backup(restored["id"]).content, revision_history())
        self.assertEqual({**second.book, "id": None}, {**first.book, "id": None})
        expected = positional(first)
        dangling = [u for u in expected["updates"] if u["importer_row"] is None and u["kind"] == "import"]
        self.assertEqual(len(dangling), 1)  # the undone import whose importer was undone too
        self.assertEqual(positional(second), expected)
        self.assertEqual(second.files, first.files)

    def test_restored_is_independent(self):
        blob = self.backup(self.book).content
        one, two = self.restore(blob), self.restore(blob)
        self.assertNotEqual(one["id"], two["id"])
        before = self.client.get(f"/api/books/{self.book}/updates").json()
        latest = one["latest_update"]
        self.assertEqual(self.client.post(f"/api/books/{one['id']}/updates/{latest}/undo").status_code, 200)
        self.assertEqual(self.client.get(f"/api/books/{self.book}/updates").json(), before)
        tickers = self.client.get(f"/api/books/{two['id']}/tickers").json()
        r = self.client.put(f"/api/books/{two['id']}/tickers", json={
            "base_update": tickers["base_update"],
            "tickers": {**{t["isin"]: t["yf_name"] for t in tickers["tickers"]}, "XS0000000008": "OTHER.L"}})
        self.assertEqual(r.status_code, 201, r.text)

    def test_file_name_header(self):
        book = self.client.post("/api/books", json={"name": 'Caja/Ahorro "2026" ñ'}).json()["id"]
        disposition = self.backup(book).headers["content-disposition"]
        today = date.today().isoformat()
        self.assertIn(f'filename="Caja_Ahorro _2026_ _ {today}.pfbook.zip"', disposition)
        self.assertIn("filename*=UTF-8''Caja_Ahorro%20_2026_%20%C3%B1%20", disposition)

    def test_restore_rejects(self):
        count = len(self.client.get("/api/books").json())
        with open("data/demo_data.xlsx", "rb") as f:
            r = self.client.post("/api/books/restore", files={"file": ("demo.xlsx", f.read())})
        self.assertEqual((r.status_code, r.json()), (422, {"detail": "This file is not a Book backup."}))
        blob = self.backup(self.book).content
        source = zipfile.ZipFile(io.BytesIO(blob))
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as target:
            for name in source.namelist():
                data = source.read(name)
                if name == "entries.json":
                    data = data.replace(b"Refund", b"Refunx", 1)
                target.writestr(name, data)
        r = self.client.post("/api/books/restore", files={"file": ("b.zip", out.getvalue())})
        self.assertEqual((r.status_code, r.json()), (422, {"detail": "The backup is damaged: entries.json."}))
        self.assertEqual(len(self.client.get("/api/books").json()), count)

    def test_backup_unknown_book(self):
        r = self.client.get(f"/api/books/{UUID(int=0)}/backup")
        self.assertEqual(r.status_code, 404)


if __name__ == "__main__":
    unittest.main()
