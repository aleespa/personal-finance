import unittest
from dataclasses import replace
from datetime import date, datetime
from uuid import uuid4

from personal_finance.books.content import BookContent, ImporterRecord
from personal_finance.books.edit_accounts import (
    AccountInput, add_account, delete_account, edit_account, reorder_accounts,
)
from personal_finance.books.editing import Change, EditInvalid, NeedsConfirmation, preview
from personal_finance.books.repository import Closures
from personal_finance.books.seed import content_from_workbook
from tests.book_fixtures import investment_sheets, rows_of, simple_sheets


def account_input(account_id: str) -> AccountInput:
    return AccountInput(account_id, None, None, "Savings", "GBP", False, None)


class TestEditAccounts(unittest.TestCase):
    def setUp(self):
        self.content = content_from_workbook(simple_sheets()).content
        self.rows = rows_of(self.content)
        self.uid_a = self.content.accounts[0].account_uid
        self.input_a = AccountInput("Bank A", self.content.accounts[0].bank_uid, None, "Current", "GBP", False, None)

    def test_add_account_goes_last(self):
        change = add_account(self.rows, AccountInput("Harbor Saver", None, None, "Savings", "GBP", False, None))
        (acc,) = change.add.accounts
        self.assertEqual((acc.position, acc.status, change.summary, change.kind),
                         (1, "Active", "Added account Harbor Saver", "account change"))

    def test_add_first_account_is_position_zero(self):
        change = add_account(rows_of(BookContent([], [], {})), replace(self.input_a, bank_uid=None))
        self.assertEqual(change.add.accounts[0].position, 0)

    def test_duplicate_reserved_and_invalid_fields(self):
        for bad_id in ["Bank A", "Holdings", "total", "Accounts", "  "]:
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
        change = edit_account(self.rows, self.uid_a, replace(self.input_a, bank_uid=None))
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

    def test_delete_account_used_by_importer_refused(self):
        imp = ImporterRecord(uuid4(), "Northbank CSV", "def parse(file):\n    pass\n", self.uid_a, None)
        rows = replace(self.rows, importers=[(4, imp)])
        for with_entries in (False, True):
            with self.assertRaises(NeedsConfirmation) as ctx:
                delete_account(rows, self.uid_a, with_entries=with_entries)
            self.assertEqual(ctx.exception.message,
                             "Account Bank A is used by importer Northbank CSV. Delete the importer first.")
        routed = ImporterRecord(uuid4(), "Router", "", None, {"k": self.uid_a})
        with self.assertRaises(NeedsConfirmation):
            delete_account(replace(self.rows, importers=[(5, routed)]), self.uid_a, True)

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
        content = content_from_workbook(investment_sheets()).content
        noop = Change("k", "s", BookContent([], [], {}), Closures())
        self.assertEqual(preview(rows_of(content), noop), content)


class TestTypeChangeWithTrades(unittest.TestCase):
    def setUp(self):
        self.content = content_from_workbook(investment_sheets()).content
        self.rows = rows_of(self.content)
        account = self.content.accounts[0]
        self.uid = account.account_uid
        self.savings = AccountInput(account.account_id, account.bank_uid, account.account_number, "Savings",
                                    account.currency, False, None)

    def test_type_change_of_account_with_trades_rejected(self):
        with self.assertRaises(EditInvalid) as ctx:
            edit_account(self.rows, self.uid, self.savings)
        self.assertEqual(ctx.exception.problems, [
            (("body", "type"), "This account has trades; it must stay an Investment account."),
        ])

    def test_type_change_without_trades_allowed(self):
        entries = [replace(e, trade=None) for e in self.content.entries]
        rows = rows_of(BookContent(self.content.accounts, entries, self.content.tickers, banks=self.content.banks))
        change = edit_account(rows, self.uid, self.savings)
        self.assertEqual(change.add.accounts[0].type, "Savings")


class TestCoverageEdits(unittest.TestCase):
    def setUp(self):
        self.content = content_from_workbook(simple_sheets()).content  # covered 2025-01-01 to 2025-03-01
        self.rows = rows_of(self.content)
        self.uid_a = self.content.accounts[0].account_uid

    def test_declare_coverage_needs_confirmation_then_replaces(self):
        from personal_finance.books.edit_coverage import declare_coverage
        with self.assertRaises(NeedsConfirmation) as ctx:
            declare_coverage(self.rows, self.uid_a, date(2025, 2, 1), date(2025, 2, 28), False)
        self.assertEqual(
            ctx.exception.message,
            "Bank A: 01/02/2025 to 28/02/2025 is already covered (added unknown)."
            " Declaring 01/02/2025 to 28/02/2025 replaces that coverage and 1 entry.",
        )
        change = declare_coverage(self.rows, self.uid_a, date(2025, 2, 1), date(2025, 2, 28), True)
        self.assertEqual(change.kind, "coverage")
        self.assertEqual(len(change.close.entries), 1)
        self.assertEqual(len(change.close.blocks), 1)
        self.assertEqual(
            change.summary, "Declared coverage for Bank A: 01 Feb 2025 to 28 Feb 2025, 1 entry removed",
        )

    def test_declare_coverage_names_only_the_dates_already_covered(self):
        from personal_finance.books.content import BlockRecord
        from personal_finance.books.edit_coverage import declare_coverage
        blocks = [
            BlockRecord(self.uid_a, date(2025, 1, 1), date(2025, 1, 20), vintage=date(2026, 1, 2)),
            BlockRecord(self.uid_a, date(2025, 1, 21), date(2025, 1, 31), vintage=date(2026, 2, 1)),
            BlockRecord(self.uid_a, date(2025, 3, 1), date(2025, 3, 10), vintage=date(2026, 2, 1)),
        ]
        entries = [e for e in self.content.entries if e.date.month != 2]  # 01/01 and 01/03 remain
        rows = rows_of(replace(self.content, entries=entries, blocks=blocks))
        with self.assertRaises(NeedsConfirmation) as ctx:
            declare_coverage(rows, self.uid_a, date(2025, 1, 15), date(2025, 3, 5), False)
        self.assertEqual(
            ctx.exception.message,
            "Bank A: 15/01/2025 to 31/01/2025, 01/03/2025 to 05/03/2025 are already covered"
            " (added 02/01/2026, 01/02/2026). Declaring 15/01/2025 to 05/03/2025 replaces that coverage"
            " and 1 entry.",
        )
        with self.assertRaises(NeedsConfirmation) as ctx:
            declare_coverage(rows, self.uid_a, date(2025, 1, 25), date(2025, 1, 26), False)
        self.assertEqual(
            ctx.exception.message,
            "Bank A: 25/01/2025 to 26/01/2025 is already covered (added 01/02/2026)."
            " Declaring 25/01/2025 to 26/01/2025 replaces that coverage.",
        )

    def test_confirm_assumed_keeps_ranges_and_origin(self):
        from personal_finance.books.content import BlockRecord
        from personal_finance.books.edit_coverage import confirm_assumed
        blocks = [
            BlockRecord(self.uid_a, date(2025, 1, 1), date(2025, 1, 31), True, 1, date(2026, 1, 2), 1),
            BlockRecord(self.uid_a, date(2025, 2, 1), date(2025, 3, 1), False, 2, date(2026, 2, 1), 2),
            BlockRecord(uuid4(), date(2025, 1, 1), date(2025, 3, 1), True, 1, date(2026, 1, 2), 1),
        ]
        rows = rows_of(replace(self.content, blocks=blocks))
        change = confirm_assumed(rows, self.uid_a)
        self.assertEqual((change.kind, change.summary), ("coverage", "Confirmed coverage for Bank A"))
        self.assertEqual(change.close.blocks, [1])
        self.assertEqual(change.close.entries, [])
        self.assertEqual(change.add.entries, [])
        self.assertEqual(
            [(b.start, b.end, b.assumed, b.origin) for b in change.add.blocks],
            [(date(2025, 1, 1), date(2025, 1, 31), False, 1)],
        )
        confirmed = rows_of(preview(rows, change))
        with self.assertRaises(EditInvalid) as ctx:
            confirm_assumed(confirmed, self.uid_a)
        self.assertEqual(ctx.exception.problems, [(("body",), "Nothing to save.")])
        with self.assertRaises(EditInvalid):
            confirm_assumed(rows, uuid4())

    def test_declare_coverage_for_a_gap_needs_no_confirmation(self):
        from personal_finance.books.edit_coverage import declare_coverage
        change = declare_coverage(self.rows, self.uid_a, date(2025, 4, 1), date(2025, 4, 30), False)
        self.assertEqual(
            (change.close.entries, change.close.blocks, change.summary),
            ([], [], "Declared coverage for Bank A: 01 Apr 2025 to 30 Apr 2025"),
        )
        with self.assertRaises(EditInvalid) as ctx:
            declare_coverage(self.rows, self.uid_a, date(2025, 4, 30), date(2025, 4, 1), False)
        self.assertEqual(ctx.exception.problems, [(("body", "end"), "End must be on or after start.")])

    def _three_blocks(self, closed=None):
        """Bank A covered Jan, Feb and Mar 2025 as three blocks; entries 01/01, 01/02 09:30, 01/03."""
        from personal_finance.books.content import BlockRecord
        a = replace(self.content.accounts[0], closed_date=closed, status="Closed" if closed else "Active")
        uid = a.account_uid
        entries = [replace(e, date=e.date.replace(hour=9, minute=30)) if e.date.month == 2 else e
                   for e in self.content.entries]
        blocks = [BlockRecord(uid, date(2025, 1, 1), date(2025, 1, 31)),
                  BlockRecord(uid, date(2025, 2, 1), date(2025, 2, 28)),
                  BlockRecord(uid, date(2025, 3, 1), date(2025, 3, 31))]
        return rows_of(replace(self.content, accounts=[a], entries=entries, blocks=blocks))

    def test_remove_coverage_needs_confirmation_with_counts(self):
        from personal_finance.books.edit_coverage import remove_coverage
        with self.assertRaises(NeedsConfirmation) as ctx:
            remove_coverage(self._three_blocks(), self.uid_a, date(2025, 2, 1), False)
        self.assertEqual(
            ctx.exception.message,
            "Bank A: removing coverage from 01/02/2025 removes 2 blocks (01/02/2025 to 31/03/2025)"
            " and 2 entries.",
        )

    def test_remove_coverage_closes_later_blocks_and_entries_from_start(self):
        from personal_finance.books.edit_coverage import remove_coverage
        rows = self._three_blocks()
        change = remove_coverage(rows, self.uid_a, date(2025, 2, 1), True)
        self.assertEqual(change.kind, "coverage")
        self.assertEqual(
            change.summary, "Removed coverage for Bank A from 01 Feb 2025: 2 blocks, 2 entries removed",
        )
        self.assertEqual(change.close.accounts, [])
        kept = preview(rows, change)
        self.assertEqual([(b.start, b.end) for b in kept.blocks], [(date(2025, 1, 1), date(2025, 1, 31))])
        # The 01/02 entry at 09:30 goes too.
        self.assertEqual([e.date.date() for e in kept.entries], [date(2025, 1, 1)])

    def test_remove_coverage_from_a_block_after_a_gap_keeps_earlier_blocks(self):
        from personal_finance.books.content import BlockRecord
        from personal_finance.books.edit_coverage import remove_coverage
        blocks = [BlockRecord(self.uid_a, date(2025, 1, 1), date(2025, 1, 31)),
                  BlockRecord(self.uid_a, date(2025, 3, 1), date(2025, 3, 31))]
        entries = [e for e in self.content.entries if e.date.month != 2]
        rows = rows_of(replace(self.content, entries=entries, blocks=blocks))
        change = remove_coverage(rows, self.uid_a, date(2025, 3, 1), True)
        self.assertEqual(change.summary, "Removed coverage for Bank A from 01 Mar 2025: 1 block, 1 entry removed")
        kept = preview(rows, change)
        self.assertEqual([(b.start, b.end) for b in kept.blocks], [(date(2025, 1, 1), date(2025, 1, 31))])
        self.assertEqual([e.date.date() for e in kept.entries], [date(2025, 1, 1)])

    def test_remove_coverage_start_must_be_a_block_start(self):
        from personal_finance.books.edit_coverage import remove_coverage
        with self.assertRaises(EditInvalid) as ctx:
            remove_coverage(self._three_blocks(), self.uid_a, date(2025, 2, 2), True)
        self.assertEqual(
            ctx.exception.problems,
            [(("body", "start"), "No coverage block of Bank A starts on 02/02/2025.")],
        )
        with self.assertRaises(EditInvalid) as ctx:
            remove_coverage(self._three_blocks(), uuid4(), date(2025, 2, 1), True)
        self.assertEqual(ctx.exception.problems[0][0], ("path", "account_uid"))

    def test_remove_all_coverage_says_the_account_leaves_the_dashboard(self):
        from personal_finance.books.edit_coverage import remove_coverage
        rows = self._three_blocks()
        with self.assertRaises(NeedsConfirmation) as ctx:
            remove_coverage(rows, self.uid_a, date(2025, 1, 1), False)
        self.assertTrue(ctx.exception.message.endswith(
            " This removes all of Bank A's coverage, so it will no longer appear on the dashboard."
        ))
        kept = preview(rows, remove_coverage(rows, self.uid_a, date(2025, 1, 1), True))
        self.assertEqual((kept.blocks, kept.entries), ([], []))
        self.assertEqual([a.account_id for a in kept.accounts], ["Bank A"])

    def test_remove_coverage_reopens_a_closed_account(self):
        from personal_finance.books.edit_coverage import remove_coverage
        rows = self._three_blocks(closed=date(2025, 3, 20))
        with self.assertRaises(NeedsConfirmation) as ctx:
            remove_coverage(rows, self.uid_a, date(2025, 3, 1), False)
        self.assertTrue(ctx.exception.message.endswith(" It also reopens the account, closed on 20/03/2025."))
        change = remove_coverage(rows, self.uid_a, date(2025, 3, 1), True)
        self.assertTrue(change.summary.endswith(", account reopened"))
        (acc,) = preview(rows, change).accounts
        self.assertEqual(
            (acc.closed_date, acc.status, acc.position), (None, "Active", rows.accounts[0][1].position),
        )
        early = self._three_blocks(closed=date(2025, 1, 15))
        change = remove_coverage(early, self.uid_a, date(2025, 2, 1), True)
        self.assertEqual((change.close.accounts, change.add.accounts), ([], []))
        self.assertFalse(change.summary.endswith("reopened"))

    def test_remove_coverage_reopens_when_the_closed_date_falls_after_the_remaining_coverage(self):
        from personal_finance.books.content import BlockRecord
        from personal_finance.books.edit_coverage import remove_coverage
        a = replace(self.content.accounts[0], closed_date=date(2025, 2, 15), status="Closed")
        blocks = [BlockRecord(self.uid_a, date(2025, 1, 1), date(2025, 1, 31)),
                  BlockRecord(self.uid_a, date(2025, 3, 1), date(2025, 3, 31))]
        entries = [e for e in self.content.entries if e.date.month == 1]
        rows = rows_of(replace(self.content, accounts=[a], entries=entries, blocks=blocks))
        with self.assertRaises(NeedsConfirmation) as ctx:
            remove_coverage(rows, self.uid_a, date(2025, 3, 1), False)
        self.assertTrue(ctx.exception.message.endswith(" It also reopens the account, closed on 15/02/2025."))
        (acc,) = preview(rows, remove_coverage(rows, self.uid_a, date(2025, 3, 1), True)).accounts
        self.assertEqual((acc.closed_date, acc.status), (None, "Active"))

    def test_delete_account_closes_blocks(self):
        change = delete_account(self.rows, self.uid_a, True)
        self.assertEqual(change.close.blocks, [i for i, _ in self.rows.blocks])
        self.assertTrue(change.close.blocks)

    def test_closed_date_after_coverage(self):
        data = AccountInput("Bank A", self.content.accounts[0].bank_uid, None, "Current", "GBP", True, date(2025, 3, 2))
        with self.assertRaises(EditInvalid) as ctx:
            edit_account(self.rows, self.uid_a, data)
        self.assertEqual(
            ctx.exception.problems,
            [(("body", "closed_date"), "Closed date can't be after the account's coverage (01/03/2025).")],
        )
        edit_account(self.rows, self.uid_a, replace(data, closed_date=date(2025, 3, 1)))


    def test_renaming_a_closed_account_skips_the_unchanged_closed_date_check(self):
        # A migrated Book may hold a closed date after the coverage; editing other fields must still work.
        row_id, old = self.rows.accounts[0]
        closed = replace(old, status="Closed", closed_date=date(2025, 4, 1))
        rows = replace(self.rows, accounts=[(row_id, closed)])
        data = AccountInput("Bank A Renamed", self.content.accounts[0].bank_uid, None, "Current", "GBP", True, date(2025, 4, 1))
        change = edit_account(rows, self.uid_a, data)
        self.assertEqual(change.add.accounts[0].account_id, "Bank A Renamed")
        with self.assertRaises(EditInvalid):
            edit_account(rows, self.uid_a, replace(data, closed_date=date(2025, 4, 2)))


if __name__ == "__main__":
    unittest.main()
