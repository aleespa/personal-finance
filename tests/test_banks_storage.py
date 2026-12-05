import unittest
from dataclasses import replace
from datetime import date
from uuid import uuid4

import pandas as pd
from fastapi.testclient import TestClient

from personal_finance.api.main import create_app
from personal_finance.books.banks import HOLDINGS_COLOR, finalize_banks
from personal_finance.books.content import AccountRecord, BankRecord, BookContent
from personal_finance.books.editing import Change
from personal_finance.books.repository import BookRepository, BookRows, Closures
from personal_finance.books.seed import content_from_workbook
from personal_finance.books.sheets import content_to_sheets
from personal_finance.schemas import WorkbookValidationError
from personal_finance.figures.colors import CATEGORICAL
from tests.book_fixtures import simple_sheets
from tests.db_support import reset_database, test_database_url
from tests.offline_prices import setUpModule, tearDownModule  # noqa: F401

EMPTY = BookContent(accounts=[], entries=[], tickers={})


def account(uid, bank_uid, position=0, name="Current"):
    return AccountRecord(uid, name, bank_uid, None, "Current", "GBP", "Active", None, position)


def holdings():
    return BankRecord(uuid4(), "Holdings", HOLDINGS_COLOR, True)


class FinalizeBanksTests(unittest.TestCase):
    def test_finalize_adds_holdings_once(self):
        rows = BookRows(seq=None, accounts=[], entries=[], tickers=[])
        change = Change("k", "s", replace(EMPTY, accounts=[account(uuid4(), None)]), Closures())
        added = finalize_banks(rows, change).add.banks
        self.assertEqual([(b.name, b.holdings, b.color) for b in added], [("Holdings", True, HOLDINGS_COLOR)])
        rows = BookRows(seq=1, accounts=[], entries=[], tickers=[], banks=[(3, holdings())])
        self.assertEqual(finalize_banks(rows, change).add.banks, [])

    def test_finalize_closes_unused_bank(self):
        b, uid = BankRecord(uuid4(), "Northbank", CATEGORICAL[0]), uuid4()
        rows = BookRows(seq=1, accounts=[(5, account(uid, b.bank_uid))], entries=[], tickers=[],
                        banks=[(7, b), (8, holdings())])
        change = Change("k", "s", replace(EMPTY, accounts=[account(uid, None)]), Closures(accounts=[5]))
        result = finalize_banks(rows, change)
        self.assertEqual(result.close.banks, [7])
        self.assertEqual(result.close.accounts, [5])
        self.assertEqual(result.summary, "s")

    def test_finalize_keeps_bank_readded_by_change(self):
        b, uid = BankRecord(uuid4(), "Northbank", CATEGORICAL[0]), uuid4()
        rows = BookRows(seq=1, accounts=[(5, account(uid, b.bank_uid))], entries=[], tickers=[],
                        banks=[(7, b), (8, holdings())])
        renamed = replace(b, name="North Bank")
        change = Change("k", "s", replace(EMPTY, accounts=[account(uid, None)], banks=[renamed]),
                        Closures(accounts=[5], banks=[7]))
        result = finalize_banks(rows, change)
        self.assertEqual(result.close.banks, [7])
        self.assertEqual(result.add.banks, [])

    def test_finalize_keeps_used_bank(self):
        b, uid = BankRecord(uuid4(), "Northbank", CATEGORICAL[0]), uuid4()
        rows = BookRows(seq=1, accounts=[(5, account(uid, b.bank_uid))], entries=[], tickers=[],
                        banks=[(7, b), (8, holdings())])
        change = Change("k", "s", EMPTY, Closures())
        self.assertEqual(finalize_banks(rows, change), change)


class BanksRepositoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.engine = reset_database()
        cls.repo = BookRepository(cls.engine)

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()

    def test_banks_round_trip_and_undo(self):
        content = content_from_workbook(simple_sheets()).content
        book = self.repo.create_book("Banks")
        self.repo.apply_update(book.id, "seed", "s", content, as_of=date(2026, 1, 2))
        rows = self.repo.load_rows(book.id)
        (row_id, north), = [(i, b) for i, b in rows.banks if not b.holdings]
        self.assertEqual(north.name, "Northbank")
        self.repo.apply_update(book.id, "bank change", "r", replace(EMPTY, banks=[replace(north, name="North Bank")]),
                               Closures(banks=[row_id]))
        self.assertEqual([b.name for b in self.repo.load_content(book.id, 1).banks if not b.holdings], ["Northbank"])
        self.assertEqual([b.name for b in self.repo.load_content(book.id, 2).banks if not b.holdings], ["North Bank"])
        self.assertEqual(content_to_sheets(self.repo.load_content(book.id, 2))["Accounts"]["Bank"].tolist(),
                         ["North Bank"])
        self.repo.undo(book.id, 2)
        self.assertEqual([b.name for _, b in self.repo.load_rows(book.id).banks if not b.holdings], ["Northbank"])

    def test_undo_first_update_removes_holdings(self):
        book = self.repo.create_book("H")
        content = content_from_workbook(simple_sheets()).content
        self.repo.apply_update(book.id, "seed", "s", content)
        self.assertEqual(sum(b.holdings for _, b in self.repo.load_rows(book.id).banks), 1)
        self.repo.undo(book.id, 1)
        self.assertEqual(self.repo.load_rows(book.id).banks, [])


class SeedBanksTests(unittest.TestCase):
    def sheets(self, banks):
        sheets = simple_sheets()
        base = sheets["Accounts"].iloc[0].to_dict()
        rows = []
        for n, bank in enumerate(banks):
            rows.append({**base, "Account id": f"Acc {n}", "Bank": bank})
            sheets[f"Acc {n}"] = sheets["Bank A"]
        del sheets["Bank A"]
        sheets["Accounts"] = pd.DataFrame(rows)
        return sheets

    def test_seed_merges_case_variants(self):
        content = content_from_workbook(self.sheets(["Northbank", "northbank ", "Westgate Bank"])).content
        banks = [(b.name, b.color, b.holdings) for b in content.banks]
        self.assertEqual(banks, [("Northbank", CATEGORICAL[0], False), ("Westgate Bank", CATEGORICAL[1], False),
                                 ("Holdings", HOLDINGS_COLOR, True)])
        uids = [a.bank_uid for a in content.accounts]
        self.assertEqual(uids[0], uids[1])
        self.assertEqual(content_to_sheets(content)["Accounts"]["Bank"].tolist(),
                         ["Northbank", "Northbank", "Westgate Bank"])

    def test_seed_rejects_reserved_bank(self):
        with self.assertRaises(WorkbookValidationError) as caught:
            content_from_workbook(self.sheets(["Northbank", "holdings"]))
        self.assertEqual(str(caught.exception), "Sheet 'Accounts' uses a reserved bank name in Excel row(s) 3.")


ACC = {"account_id": "Harbor Saver", "account_number": None, "type": "Savings", "currency": "GBP",
       "closed": False, "closed_date": None}


class SameNameNewBankTests(unittest.TestCase):
    def test_moving_only_account_to_new_bank_with_same_name(self):
        from personal_finance.books.edit_accounts import AccountInput, edit_account
        from tests.book_fixtures import rows_of
        content = content_from_workbook(simple_sheets()).content
        rows = rows_of(content)
        account = content.accounts[0]
        old = next(b for b in content.banks if b.bank_uid == account.bank_uid)
        data = AccountInput(account.account_id, None, account.account_number, account.type, account.currency,
                            False, None, new_bank=(old.name.lower(), "#123456"))
        change = finalize_banks(rows, edit_account(rows, account.account_uid, data))
        self.assertEqual([b.name for b in change.add.banks], [old.name.lower()])
        self.assertIn(next(i for i, b in rows.banks if b.bank_uid == old.bank_uid), change.close.banks)


class AccountBankApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        reset_database().dispose()
        cls.app = create_app(frontend_dir=None, database_url=test_database_url())
        cls.client = TestClient(cls.app)
        cls.addClassCleanup(cls.app.state.books.engine.dispose)

    def book(self):
        return self.client.post("/api/books", json={"name": "B"}).json()["id"]

    def post(self, book, account, base=None):
        return self.client.post(f"/api/books/{book}/accounts", json={"base_update": base, "account": account})

    def accounts(self, book):
        return self.client.get(f"/api/books/{book}/accounts").json()

    def banks(self, book):
        repo = self.app.state.books
        from uuid import UUID
        return [b for _, b in repo.load_rows(UUID(book)).banks]

    def test_add_account_with_new_bank(self):
        book = self.book()
        r = self.post(book, {**ACC, "new_bank": {"name": " Harbor ", "color": "#AABBCC"}})
        self.assertEqual(r.status_code, 201, r.text)
        listed = self.accounts(book)["accounts"][0]
        self.assertEqual(listed["bank"], "Harbor")
        bank = next(b for b in self.banks(book) if b.name == "Harbor")
        self.assertEqual((str(bank.bank_uid), bank.color), (listed["bank_uid"], "#aabbcc"))
        self.assertEqual(sum(b.holdings for b in self.banks(book)), 1)

    def test_existing_bank_and_duplicate_name(self):
        book = self.book()
        self.post(book, {**ACC, "new_bank": {"name": "Harbor", "color": "#aabbcc"}})
        uid = self.accounts(book)["accounts"][0]["bank_uid"]
        r = self.post(book, {**ACC, "account_id": "Second", "new_bank": {"name": "harbor", "color": "#aabbcc"}}, 1)
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()["detail"], [{"loc": ["body", "account", "new_bank", "name"],
                                               "msg": "There is already a bank called Harbor."}])
        r = self.post(book, {**ACC, "account_id": "Second", "bank_uid": uid}, 1)
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual([a["bank"] for a in self.accounts(book)["accounts"]], ["Harbor", "Harbor"])

    def test_bank_uid_and_new_bank_both(self):
        book = self.book()
        self.post(book, {**ACC, "new_bank": {"name": "Harbor", "color": "#aabbcc"}})
        uid = self.accounts(book)["accounts"][0]["bank_uid"]
        r = self.post(book, {**ACC, "account_id": "X", "bank_uid": uid,
                             "new_bank": {"name": "Other", "color": "#aabbcc"}}, 1)
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()["detail"][0]["msg"], "Give an existing bank or a new one, not both.")

    def test_bad_color_and_unknown_bank(self):
        book = self.book()
        r = self.post(book, {**ACC, "new_bank": {"name": "Harbor", "color": "blue"}})
        self.assertEqual(r.json()["detail"], [{"loc": ["body", "account", "new_bank", "color"],
                                               "msg": "Colour must look like #1a2b3c."}])
        r = self.post(book, {**ACC, "bank_uid": str(uuid4())})
        self.assertEqual(r.json()["detail"], [{"loc": ["body", "account", "bank_uid"], "msg": "Unknown bank."}])

    def test_holdings_uid_rejected(self):
        book = self.book()
        self.post(book, {**ACC, "new_bank": {"name": "Harbor", "color": "#aabbcc"}})
        holdings_uid = next(str(b.bank_uid) for b in self.banks(book) if b.holdings)
        r = self.post(book, {**ACC, "account_id": "X", "bank_uid": holdings_uid}, 1)
        self.assertEqual(r.json()["detail"], [{"loc": ["body", "account", "bank_uid"],
                                               "msg": "Accounts can't be added to Holdings."}])

    def test_moving_last_account_closes_bank_and_undo_restores(self):
        book = self.book()
        self.post(book, {**ACC, "new_bank": {"name": "Alpha", "color": "#112233"}})
        uid = self.accounts(book)["accounts"][0]["uid"]
        r = self.client.patch(f"/api/books/{book}/accounts/{uid}", json={
            "base_update": 1, "account": {**ACC, "new_bank": {"name": "Beta", "color": "#445566"}}})
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(sorted(b.name for b in self.banks(book)), ["Beta", "Holdings"])
        self.assertEqual(self.client.post(f"/api/books/{book}/updates/2/undo").status_code, 200)
        self.assertEqual(sorted(b.name for b in self.banks(book)), ["Alpha", "Holdings"])
        self.assertEqual(self.accounts(book)["accounts"][0]["bank"], "Alpha")

    def test_account_without_bank(self):
        book = self.book()
        r = self.post(book, ACC)
        self.assertEqual(r.status_code, 201, r.text)
        listed = self.accounts(book)["accounts"][0]
        self.assertEqual((listed["bank"], listed["bank_uid"]), (None, None))


if __name__ == "__main__":
    unittest.main()
