import unittest
from dataclasses import replace
from datetime import date, datetime
from uuid import uuid4

from personal_finance.books.content import BookContent
from personal_finance.books.edit_accounts import (
    AccountInput, add_account, delete_account, edit_account, reorder_accounts,
)
from personal_finance.books.editing import Change, EditInvalid, NeedsConfirmation, preview
from personal_finance.books.repository import BookRows, Closures
from personal_finance.books.seed import content_from_workbook
from tests.book_fixtures import broker_sheets, simple_sheets


def rows_of(content: BookContent) -> BookRows:
    return BookRows(
        seq=1,
        accounts=list(enumerate(content.accounts, 1)),
        entries=list(enumerate(content.entries, 1)),
        tickers=[(n, isin, yf) for n, (isin, yf) in enumerate(content.tickers.items(), 1)],
    )


def account_input(account_id: str) -> AccountInput:
    return AccountInput(account_id, None, None, "Savings", "GBP", False, None)


class TestEditAccounts(unittest.TestCase):
    def setUp(self):
        self.content = content_from_workbook(simple_sheets()).content
        self.rows = rows_of(self.content)
        self.uid_a = self.content.accounts[0].account_uid
        self.input_a = AccountInput("Bank A", "Northbank", None, "Current", "GBP", False, None)

    def test_add_account_goes_last(self):
        change = add_account(self.rows, AccountInput("Harbor Saver", "Harbor", None, "Savings", "GBP", False, None))
        (acc,) = change.add.accounts
        self.assertEqual((acc.position, acc.status, change.summary, change.kind),
                         (1, "Active", "Added account Harbor Saver", "account change"))

    def test_add_first_account_is_position_zero(self):
        change = add_account(rows_of(BookContent([], [], {})), self.input_a)
        self.assertEqual(change.add.accounts[0].position, 0)

    def test_duplicate_reserved_and_invalid_fields(self):
        for bad_id in ["Bank A", "Holdings", "total", "  "]:
            with self.subTest(bad_id=bad_id):
                with self.assertRaises(EditInvalid) as ctx:
                    add_account(self.rows, AccountInput(bad_id, None, None, "Savings", "GBP", False, None))
                self.assertIn(("body", "account_id"), [loc for loc, _ in ctx.exception.problems])
        with self.assertRaises(EditInvalid) as ctx:
            add_account(self.rows, AccountInput("X", None, None, "Pension", "EUR", False, None))
        self.assertEqual({loc for loc, _ in ctx.exception.problems}, {("body", "type"), ("body", "currency")})

    def test_unknown_account(self):
        with self.assertRaises(EditInvalid) as ctx:
            edit_account(self.rows, uuid4(), self.input_a)
        self.assertEqual(ctx.exception.problems, [(("path", "account_uid"), "Unknown account.")])

    def test_rename_keeps_uid_and_entries(self):
        change = edit_account(self.rows, self.uid_a, replace(self.input_a, account_id="Bank A2"))
        self.assertEqual(change.add.accounts[0].account_uid, self.uid_a)
        self.assertEqual(change.close.entries, [])
        self.assertEqual(change.close.accounts, [1])
        self.assertEqual(change.summary, "Edited account Bank A2 (renamed from Bank A)")

    def test_edit_may_keep_own_id(self):
        change = edit_account(self.rows, self.uid_a, replace(self.input_a, bank="Other"))
        self.assertEqual(change.summary, "Edited account Bank A")

    def test_closed_date_before_last_entry_is_invalid(self):
        with self.assertRaises(EditInvalid) as ctx:
            edit_account(self.rows, self.uid_a, replace(self.input_a, closed=True, closed_date=date(2025, 2, 1)))
        self.assertEqual(ctx.exception.problems[0][0], ("body", "closed_date"))

    def test_closed_date_needs_closed(self):
        with self.assertRaises(EditInvalid) as ctx:
            edit_account(self.rows, self.uid_a, replace(self.input_a, closed_date=date(2025, 6, 1)))
        self.assertEqual(ctx.exception.problems[0][0], ("body", "closed_date"))

    def test_close_without_date_and_reopen(self):
        closed = edit_account(self.rows, self.uid_a, replace(self.input_a, closed=True))
        self.assertEqual((closed.add.accounts[0].status, closed.summary), ("Closed", "Closed account Bank A"))
        reopened = edit_account(rows_of(preview(self.rows, closed)), self.uid_a, self.input_a)
        self.assertEqual((reopened.add.accounts[0].status, reopened.summary), ("Active", "Reopened account Bank A"))

    def test_delete_needs_confirmation_with_entries(self):
        with self.assertRaises(NeedsConfirmation) as ctx:
            delete_account(self.rows, self.uid_a, with_entries=False)
        self.assertEqual(ctx.exception.message, "Account Bank A has 3 entries. Delete them too?")
        change = delete_account(self.rows, self.uid_a, with_entries=True)
        self.assertEqual(len(change.close.entries), 3)
        self.assertEqual(change.summary, "Deleted account Bank A and its 3 entries")

    def test_delete_account_without_entries(self):
        empty = rows_of(BookContent(self.content.accounts, [], {}))
        change = delete_account(empty, self.uid_a, with_entries=False)
        self.assertEqual((change.summary, change.close), ("Deleted account Bank A", Closures(accounts=[1])))

    def test_reorder_touches_only_moved_accounts(self):
        rows = self.rows
        for name in ("B", "C"):
            rows = rows_of(preview(rows, add_account(rows, account_input(name))))
        a, b, c = (x.account_uid for _, x in rows.accounts)
        change = reorder_accounts(rows, [a, c, b])
        self.assertEqual(change.summary, "Reordered accounts")
        self.assertEqual(change.close.accounts, [2, 3])
        self.assertEqual({r.account_uid: r.position for r in change.add.accounts}, {c: 1, b: 2})

    def test_noop_edit_and_reorder_are_invalid(self):
        for call in (
            lambda: edit_account(self.rows, self.uid_a, self.input_a),
            lambda: reorder_accounts(self.rows, [self.uid_a]),
        ):
            with self.assertRaises(EditInvalid) as ctx:
                call()
            self.assertEqual(ctx.exception.problems, [(("body",), "Nothing to save.")])

    def test_reorder_with_gapped_positions(self):
        rows = self.rows
        for name in ("B", "C"):
            rows = rows_of(preview(rows, add_account(rows, account_input(name))))
        a, b, c = (x.account_uid for _, x in rows.accounts)
        rows = rows_of(preview(rows, delete_account(rows, b, with_entries=False)))
        self.assertEqual([x.position for _, x in rows.accounts], [0, 2])
        with self.assertRaises(EditInvalid) as ctx:
            reorder_accounts(rows, [a, c])
        self.assertEqual(ctx.exception.problems, [(("body",), "Nothing to save.")])
        change = reorder_accounts(rows, [c, a])
        self.assertEqual(sorted(change.close.accounts), [1, 2])
        self.assertEqual({r.account_uid: r.position for r in change.add.accounts}, {c: 0, a: 1})

    def test_reorder_must_list_every_account(self):
        with self.assertRaises(EditInvalid):
            reorder_accounts(self.rows, [])

    def test_preview_applies_change(self):
        change = add_account(self.rows, account_input("Harbor Saver"))
        self.assertEqual([a.account_id for a in preview(self.rows, change).accounts], ["Bank A", "Harbor Saver"])

    def test_preview_removes_closed_rows(self):
        change = delete_account(self.rows, self.uid_a, with_entries=True)
        result = preview(self.rows, change)
        self.assertEqual((result.accounts, result.entries), ([], []))

    def test_preview_orders_added_entries_and_adds_tickers(self):
        extra = replace(self.content.entries[0], date=datetime(2025, 1, 15), balance=1.0)
        added = Change("k", "s", BookContent([], [extra], {"X": "Y"}), Closures())
        result = preview(self.rows, added)
        self.assertEqual([(e.date.month, e.date.day) for e in result.entries], [(1, 1), (1, 15), (2, 1), (3, 1)])
        self.assertEqual(result.tickers, {"X": "Y"})

    def test_preview_of_empty_change_equals_content(self):
        content = content_from_workbook(broker_sheets()).content
        noop = Change("k", "s", BookContent([], [], {}), Closures())
        self.assertEqual(preview(rows_of(content), noop), content)


if __name__ == "__main__":
    unittest.main()
