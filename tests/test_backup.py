from dataclasses import replace
import hashlib
import io
import json
import math
import unittest
import zipfile
from datetime import date, datetime, timezone
from uuid import UUID, uuid4

from personal_finance.books.backup import (
    TABLES,
    BackupData,
    BackupInvalid,
    backup_file_name,
    read_backup,
    write_backup,
)
from personal_finance.books.backup import columns
from personal_finance.db.migrate import head_revision, revision_history

NOW = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)
NOT_BACKUP = "This file is not a Book backup."
NEWER = "This backup was made by a newer version of the app."
OLDER = "This backup was made by an older version of the app and can't be restored."


def sample() -> BackupData:
    account = uuid4()
    importer = uuid4()
    bank = uuid4()
    return BackupData(
        book={"id": uuid4(), "name": "Household", "created_at": datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)},
        tables={
            "updates": [
                {"id": 10, "seq": 1, "kind": "seed", "summary": "Created", "created_at": NOW,
                 "as_of": date(2026, 3, 1), "undone_at": None, "file_name": "demo.xlsx", "importer_row": None},
                {"id": 11, "seq": 2, "kind": "import", "summary": "Import", "created_at": NOW,
                 "as_of": date(2026, 3, 2), "undone_at": NOW, "file_name": None, "importer_row": 30},
            ],
            "accounts": [
                {"id": 20, "account_uid": account, "account_id": "Current", "bank_uid": bank,
                 "account_number": None, "type": "Current", "currency": "GBP", "status": None,
                 "closed_date": None, "position": 0, "valid_from": 1, "valid_to": None},
            ],
            "banks": [
                {"id": 70, "bank_uid": bank, "name": "Demo Bank", "color": "#2a78d6",
                 "valid_from": 1, "valid_to": None},
            ],
            "entries": [
                {"id": 40, "account_uid": account, "date": datetime(2026, 3, 1, 14, 5, 7, 123456),
                 "balance": 0.1 + 0.2, "transaction_number": 1.0, "description": "Pay", "amount": 0.3,
                 "external_id": None, "raw": {"a": [1, {"b": None}]}, "trade_isin": None, "trade_name": None,
                 "trade_type": None, "trade_shares": None, "trade_price": None, "trade_amount": None,
                 "valid_from": 1, "valid_to": None},
                {"id": 41, "account_uid": account, "date": datetime(2026, 3, 2),
                 "balance": float("nan"), "transaction_number": None, "description": None, "amount": None,
                 "external_id": None, "raw": {}, "trade_isin": None, "trade_name": None,
                 "trade_type": None, "trade_shares": None, "trade_price": None, "trade_amount": None,
                 "valid_from": 1, "valid_to": 2},
            ],
            "tickers": [
                {"id": 50, "isin": "XX0000000001", "yf_name": "DEMO.L", "valid_from": 1, "valid_to": None},
            ],
            "blocks": [
                {"id": 60, "account_uid": account, "start_date": date(2026, 3, 1), "end_date": date(2026, 3, 2),
                 "origin_update": 1, "valid_from": 1, "valid_to": None},
            ],
            "importers": [
                {"id": 30, "importer_uid": importer, "name": "Card", "source": "def parse(file):\n    pass\n",
                 "account_uid": None, "routes": {"Card": {"value": str(account)}},
                 "valid_from": 1, "valid_to": 2},
            ],
        },
        files={1: b"\x00xlsx-bytes"},
    )


def rewrite(blob: bytes, replace: dict[str, bytes | None] = None, manifest=None) -> bytes:
    """Copy a zip, replacing (or with None dropping) entries; manifest(m) may edit the manifest."""
    replace = replace or {}
    source = zipfile.ZipFile(io.BytesIO(blob))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as target:
        names = source.namelist() + [n for n in replace if n not in source.namelist()]
        for name in names:
            if name == "manifest.json":
                continue
            data = replace[name] if name in replace else source.read(name)
            if data is not None:
                target.writestr(name, data)
        m = json.loads(source.read("manifest.json"))
        if manifest:
            manifest(m)
        target.writestr("manifest.json", json.dumps(m))
    return out.getvalue()


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class BackupFormatTests(unittest.TestCase):
    def blob(self, data=None):
        return write_backup(data or sample(), NOW, "0003")

    def assertInvalid(self, blob, message):
        with self.assertRaises(BackupInvalid) as caught:
            read_backup(blob, ["0003"])
        self.assertEqual(str(caught.exception), message)

    def test_round_trip_is_exact(self):
        original = sample()
        restored = read_backup(self.blob(original), ["0003"])
        self.assertEqual(restored.book, original.book)
        self.assertEqual(restored.files, original.files)
        self.assertEqual(set(restored.tables), set(TABLES))
        for table in TABLES:
            self.assertEqual(len(restored.tables[table]), len(original.tables[table]), table)
            for got, want in zip(restored.tables[table], original.tables[table]):
                self.assertEqual(set(got), set(want), table)
                for key, value in want.items():
                    if isinstance(value, float) and math.isnan(value):
                        self.assertTrue(math.isnan(got[key]))
                    else:
                        self.assertEqual(got[key], value, f"{table}.{key}")
                        self.assertIs(type(got[key]), type(value), f"{table}.{key}")
        self.assertIsNone(restored.tables["entries"][0]["date"].tzinfo)
        self.assertIsInstance(restored.tables["entries"][0]["account_uid"], UUID)

    def test_zip_layout(self):
        data = sample()
        archive = zipfile.ZipFile(io.BytesIO(self.blob(data)))
        expected = {"manifest.json", "files/1"} | {f"{t}.json" for t in TABLES}
        self.assertEqual(set(archive.namelist()), expected)
        manifest = json.loads(archive.read("manifest.json"))
        self.assertEqual(manifest["format"], "personal-finance-book-backup")
        self.assertEqual(manifest["format_version"], 2)
        self.assertEqual(manifest["schema_revision"], "0003")
        self.assertEqual(manifest["exported_at"], NOW.isoformat())
        self.assertEqual(manifest["book"]["id"], str(data.book["id"]))
        self.assertEqual(manifest["book"]["name"], "Household")
        self.assertEqual(
            manifest["files"], {n: sha(archive.read(n)) for n in expected - {"manifest.json"}}
        )

    def test_not_a_zip(self):
        self.assertInvalid(b"hello", NOT_BACKUP)

    def test_workbook_is_not_a_backup(self):
        with open("data/demo_data.xlsx", "rb") as f:
            self.assertInvalid(f.read(), NOT_BACKUP)

    def test_no_manifest(self):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            z.writestr("updates.json", "[]")
        self.assertInvalid(out.getvalue(), NOT_BACKUP)

    def test_wrong_format(self):
        self.assertInvalid(rewrite(self.blob(), manifest=lambda m: m.update(format="other")), NOT_BACKUP)

    def test_newer_format_version(self):
        self.assertInvalid(rewrite(self.blob(), manifest=lambda m: m.update(format_version=3)), NEWER)

    def test_older_format_version(self):
        # Backups made before the schema was consolidated into one revision are format 1.
        self.assertInvalid(rewrite(self.blob(), manifest=lambda m: m.update(format_version=1)), OLDER)

    def test_newer_schema_revision(self):
        self.assertInvalid(rewrite(self.blob(), manifest=lambda m: m.update(schema_revision="0099")), NEWER)

    def test_checksum_mismatch(self):
        blob = self.blob()
        data = bytearray(zipfile.ZipFile(io.BytesIO(blob)).read("entries.json"))
        data[5] ^= 1
        self.assertInvalid(rewrite(blob, {"entries.json": bytes(data)}), "The backup is damaged: entries.json.")

    def test_missing_file(self):
        blob = rewrite(self.blob(), {"files/1": None}, manifest=lambda m: m["files"].pop("files/1"))
        self.assertInvalid(blob, "The backup is damaged: files/1.")

    def test_file_without_file_name(self):
        extra = b"stray"
        blob = rewrite(self.blob(), {"files/2": extra}, manifest=lambda m: m["files"].update({"files/2": sha(extra)}))
        self.assertInvalid(blob, "The backup is damaged: files/2.")

    def test_unlisted_entry(self):
        for name in ("../evil", "notes.txt"):
            with self.subTest(name=name):
                self.assertInvalid(rewrite(self.blob(), {name: b"x"}), f"The backup is damaged: {name}.")

    def test_dangling_references(self):
        cases = [
            ("accounts", lambda d: d.tables["accounts"][0].update(valid_to=9)),
            ("accounts", lambda d: d.tables["accounts"][0].update(valid_from=9)),
            ("blocks", lambda d: d.tables["blocks"][0].update(origin_update=9)),
            ("entries", lambda d: d.tables["entries"][1].update(valid_to=1)),
            ("updates", lambda d: d.tables["updates"][1].update(seq=1)),
            ("tickers", lambda d: d.tables["tickers"][0].pop("yf_name")),
            ("tickers", lambda d: d.tables["tickers"][0].update(extra=1)),
        ]
        for table, change in cases:
            with self.subTest(table=table):
                data = sample()
                change(data)
                self.assertInvalid(self.blob(data), f"The backup is damaged: {table}.json.")

    def test_dangling_importer_row_is_accepted(self):
        data = sample()
        data.tables["updates"][1]["importer_row"] = 999
        self.assertEqual(read_backup(self.blob(data), ["0003"]).tables["updates"][1]["importer_row"], 999)

    def test_file_name(self):
        self.assertEqual(
            backup_file_name('Caja/Ahorro "2026": ñ', date(2026, 12, 5)),
            "Caja_Ahorro _2026__ ñ 2026-12-05.pfbook.zip",
        )

    def test_corrupted_compressed_data(self):
        blob = bytearray(self.blob())
        archive = zipfile.ZipFile(io.BytesIO(bytes(blob)))
        info = archive.getinfo("entries.json")
        # Local header is 30 bytes plus name and extra; flip a byte inside the compressed data.
        start = info.header_offset + 30 + len(info.filename.encode()) + len(info.extra)
        blob[start + info.compress_size // 2] ^= 0xFF
        self.assertInvalid(bytes(blob), "The backup is damaged: entries.json.")

    def test_older_revision_upgrades_through_history(self):
        blob = write_backup(sample(), NOW, "0002")
        data = read_backup(blob, ["0001", "0002", "0003"])
        self.assertEqual(data.tables["tickers"][0]["yf_name"], "DEMO.L")

    def test_unknown_revision_is_newer(self):
        blob = write_backup(sample(), NOW, "0099")
        with self.assertRaises(BackupInvalid) as caught:
            read_backup(blob, ["0001", "0002", "0003"])
        self.assertEqual(str(caught.exception), NEWER)

    def test_backed_up_columns_are_pinned_to_head(self):
        # A new migration fails this test: check whether it changes a backed-up table, add an
        # UPGRADES step in backup.py if it does, then update the revision and columns here.
        self.assertEqual(revision_history(), ["0001", "0002", "0003"])
        self.assertEqual({t: sorted(columns(t)) for t in TABLES}, {
            "updates": ["as_of", "created_at", "file_name", "id", "importer_row", "kind", "seq", "summary",
                        "undone_at"],
            "accounts": ["account_id", "account_number", "account_uid", "bank_uid", "closed_date", "currency", "id",
                         "position", "status", "type", "valid_from", "valid_to"],
            "banks": ["bank_uid", "color", "id", "name", "valid_from", "valid_to"],
            "entries": ["account_uid", "amount", "balance", "date", "description", "external_id", "id", "raw",
                        "trade_amount", "trade_isin", "trade_name", "trade_price", "trade_shares", "trade_type",
                        "transaction_number", "valid_from", "valid_to"],
            "tickers": ["id", "isin", "valid_from", "valid_to", "yf_name"],
            "blocks": ["account_uid", "end_date", "id", "origin_update", "start_date", "valid_from",
                       "valid_to"],
            "importers": ["account_uid", "id", "importer_uid", "name", "routes", "source", "valid_from",
                          "valid_to"],
        })

    def test_head_revision(self):
        self.assertEqual(head_revision(), "0003")

    def test_restores_0001_backup_without_holdings_bank(self):
        data = sample()
        bank = data.tables["banks"][0]
        holdings = {**bank, "id": 71, "bank_uid": uuid4(), "name": "Holdings", "color": "#b8860b", "holdings": True}
        tables = {**data.tables, "banks": [{**bank, "holdings": False}, holdings]}
        blob = write_backup(replace(data, tables=tables), NOW, "0001")
        banks = read_backup(blob, ["0001", "0002"]).tables["banks"]
        self.assertEqual([b["name"] for b in banks], ["Demo Bank"])
        self.assertNotIn("holdings", banks[0])


if __name__ == "__main__":
    unittest.main()
