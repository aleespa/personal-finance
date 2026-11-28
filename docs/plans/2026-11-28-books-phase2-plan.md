# Books Phase 2 (Editing by Hand) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let the user change a Book in the app (accounts, entries including trades, tickers) with each save stored as one undoable update, and create empty Books from the UI.

**Architecture:**
- **Pure editing modules.** New modules in `personal_finance/books/` turn an edit request plus the Book's latest rows (with row ids) into a `Change`. A `Change` is an update kind, a summary, rows to add and row ids to close. These modules validate field by field and never touch the database.
- **Repository.** It gains `load_rows` (latest rows with ids) and a `base_update` check inside `apply_update`'s transaction.
- **API.** New routes validate a request, compute the `Change` and preview the resulting content. If any account has entries, they build the version as a safety net. Then they apply the change.
- **Angular.** New Manage pages (accounts, entries editor, tickers) work only against the latest update.

**Tech Stack:** Python 3.13, FastAPI, SQLAlchemy Core, Postgres; Angular 22 + Material 3, AG Grid (already a dependency), Vitest.

**Spec:** `docs/specs/2026-11-28-books-phase2-design.md` (parent: `docs/specs/2026-11-28-books-design.md`).

## Global Constraints

- Every write goes through `BookRepository.apply_update`: one transaction, one update, undoable.
- One save = one update. Update kinds are `account change`, `manual edit` and `ticker change`.
- Edits apply only to the latest update. Every write carries `base_update`. If it isn't the Book's latest non-undone update (or `null` when the Book has none), the write fails with 409 `"This Book changed since you opened it. Reload to see the latest version."` and nothing is saved.
- Status codes:
  - 404 = unknown Book;
  - 409 = not applicable here: undone or missing version, undo of a non-latest update, stale `base_update`, or deleting an account with entries without confirmation;
  - 422 = invalid input.
- An edit 422 has the body `{"detail": [{"loc": [...], "msg": "..."}]}`. `loc` follows Pydantic's convention (e.g. `["body", "entries", 3, "balance"]`), and all problems in a save are reported together.
- The balance the user types is the truth. Saving never changes an entry the user didn't touch (same row id, same values).
- Status follows the closed date:
  - `closed_date` set → `"Closed"`;
  - closed without a date → `"Closed"`, closed at the last entry (workbook rule);
  - open → `"Active"` with no closed date.
- Shares are entered positive and stored negative for a sell. A trade entry's balance is the account's cash after the trade.
- Reserved account ids: `Holdings` and `total`.
- No compatibility with past workbook layouts is required. Phase 2 keeps the Phase 1 format.
- The app is generic: no real bank, account or holding names anywhere. Before each commit, `git grep -n -i -F -f .personal-terms -- . ':!uv.lock' ':!web/package-lock.json'` must print nothing. Never print that file.
- Tests are offline (`tests/offline_prices.py`) and use only the `personal_finance_test` database.
- On this machine run npm/ng as `fnm exec --using=24 -- npm.cmd ...` / `npx.cmd ng ...`.

**Plan ruling (not in the spec):** an account with no entries is left out of the dashboard version until its first entry; the Manage pages still list it. When no account has entries, `build_version` raises `ValueError("No account has entries yet.")`, which the version routes already turn into 409 and the UI shows on History. Without this, adding an account would make the latest version unbuildable, because Phase 1's final fixes reject empty account sheets.

## Review Focus

1. **Stale save from a second tab.** Tab A saves, then tab B saves with the old `base_update`. Expect 409 and no new update; nothing is partially written. Test in Task 5.
2. **Inserting an entry between existing entries** (an earlier date, or mid-day). Every other entry keeps its row id, balance and transaction number. Test in Task 3.
3. **Renaming an account to an existing id, `Holdings` or `total`.** Expect 422 on `account_id`, and the account unchanged. Test in Task 2.
4. **A closed date before the account's last entry, or an entry dated after the closed date.** Expect 422 on the offending field. Tests in Tasks 2 and 3.
5. **Leaving the entries editor with unsaved edits** (route change or tab close). Expect a confirmation; cancelling keeps the edits. Test in Task 8.

---

## File Structure

```
personal_finance/books/
  repository.py        + load_rows, StaleUpdate, apply_update(expected_latest=...)
  editing.py           Change, BookRows-based preview, EditInvalid, NeedsConfirmation (shared)
  edit_accounts.py     add / edit / delete / reorder accounts
  edit_entries.py      entry batch diff, transaction numbering, trades, tickers
  sheets.py, version.py  accounts without entries skipped; account_uids + trade-only accounts on LoadedVersion
personal_finance/account_stats.py   never_stale parameter
personal_finance/api/
  edit_models.py       request/response models for editing
  edit_routes.py       /books/{id}/accounts…, /entries, /tickers
  routes.py, models.py AccountInfo.uid; account_stats never_stale
  main.py              register router + exception handlers
tests/test_edit_accounts.py, test_edit_entries.py, test_edit_api.py (+ additions to test_repository.py, test_book_sheets.py)
web/src/app/core/      models.ts, api.service.ts, book.service.ts (afterSave), unsaved-changes.guard.ts
web/src/app/pages/manage-accounts/, entries-editor/, tickers/
web/src/app/pages/books/, history/, accounts/ (entry points), app.html/app.ts (Manage menu)
```

---

### Task 1: Repository — rows with ids and the stale-update check

**Files:**
- Modify: `personal_finance/books/repository.py`
- Test: `tests/test_repository.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class BookRows: seq: int | None; accounts: list[tuple[int, AccountRecord]]; entries: list[tuple[int, EntryRecord]]; tickers: list[tuple[int, str, str]]` (row id, isin, yf_name).
  - `BookRepository.load_rows(book_id: UUID) -> BookRows`: the latest non-undone update's open rows with their row ids, in `load_content`'s order. With no updates: `seq=None` and empty lists.
  - `class StaleUpdate(Exception)`.
  - `apply_update(..., expected_latest: int | None | object = ANY_LATEST)`: when given, compared inside the locked transaction with the latest non-undone seq (or `None`); a mismatch raises `StaleUpdate` before anything is written. Export the module-level sentinel `ANY_LATEST = object()`.

- [ ] **Step 1: Write the failing tests**

```python
def test_load_rows_matches_load_content(self):
    rows = repo.load_rows(book.id)
    self.assertEqual(rows.seq, 1)
    self.assertEqual([r for _, r in rows.entries], repo.load_content(book.id, 1).entries)
    self.assertEqual(len({i for i, _ in rows.entries}), len(rows.entries))

def test_load_rows_of_empty_book(self):
    rows = repo.load_rows(repo.create_book("Empty").id)
    self.assertEqual((rows.seq, rows.accounts, rows.entries, rows.tickers), (None, [], [], []))

def test_stale_expected_latest_writes_nothing(self):
    with self.assertRaises(StaleUpdate):
        repo.apply_update(book.id, "manual edit", "x", EMPTY, expected_latest=99)
    self.assertEqual(len(repo.list_updates(book.id)), 1)

def test_expected_latest_none_for_empty_book(self):
    empty = repo.create_book("Empty")
    self.assertEqual(repo.apply_update(empty.id, "account change", "x", EMPTY, expected_latest=None).seq, 1)
    with self.assertRaises(StaleUpdate):
        repo.apply_update(empty.id, "account change", "x", EMPTY, expected_latest=None)
```

- [ ] **Step 2: Run them to verify they fail.** Run `uv run python -m unittest tests.test_repository -v`. Expected: ImportError / AttributeError.
- [ ] **Step 3: Implement** `BookRows`, `load_rows`, `StaleUpdate`, `ANY_LATEST` and the check (it runs after `_lock_book` and before the seq insert).
- [ ] **Step 4: Run** `uv run python -m unittest tests.test_repository -v`, then the full suite. Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "Load a Book's latest rows with ids and refuse stale writes"`

---

### Task 2: Shared editing types and account edits (pure)

**Files:**
- Create: `personal_finance/books/editing.py`, `personal_finance/books/edit_accounts.py`
- Test: `tests/test_edit_accounts.py` (fixtures from `tests/book_fixtures.py`, content built with `content_from_workbook`, rows built by a test helper `rows_of(content) -> BookRows` that numbers rows 1..n)

**Interfaces:**
- Produces in `editing.py`:
  - `@dataclass(frozen=True) class Change: kind: str; summary: str; add: BookContent; close: Closures`
  - `class EditInvalid(ValueError)` holding `problems: list[tuple[tuple[str | int, ...], str]]` (loc, msg); its `str()` joins the messages.
  - `class NeedsConfirmation(Exception)` holding `message: str`.
  - `preview(rows: BookRows, change: Change) -> BookContent`: the open rows minus `change.close`, plus `change.add`, in `load_content` order.
- Produces in `edit_accounts.py`:
  - `@dataclass(frozen=True) class AccountInput: account_id: str; bank: str | None; account_number: str | None; type: str; currency: str; closed: bool; closed_date: date | None`
  - `add_account(rows: BookRows, data: AccountInput) -> Change`: new `uuid4()`, position = max + 1 (0 when none).
  - `edit_account(rows: BookRows, account_uid: UUID, data: AccountInput) -> Change`: same uid and position.
  - `delete_account(rows: BookRows, account_uid: UUID, with_entries: bool) -> Change`: raises `NeedsConfirmation(f"Account {id} has {n} entries. Delete them too?")` when n > 0 and not `with_entries`.
  - `reorder_accounts(rows: BookRows, account_uids: list[UUID]) -> Change`: only rows whose position changes are closed and re-added.
  - An unknown `account_uid` raises `EditInvalid([(("path", "account_uid"), "Unknown account.")])`.
- Validation, all reported together with `loc` under `("body", <field>)`:
  - `account_id` stripped and non-empty, unique among open accounts (excluding itself), not `Holdings` or `total`;
  - `type` in `ACCOUNT_TYPES`, `currency` in `CURRENCIES` (from `personal_finance/schemas.py`);
  - `closed_date` set while `closed` is false is invalid;
  - `closed_date` before the account's last entry date is invalid.
- Status: `"Closed"` when `closed`, else `"Active"`; `closed_date` is stored as given.
- Summaries, exact:
  - `"Added account {id}"`
  - `"Edited account {id}"`, plus `" (renamed from {old})"` when renamed; `"Closed account {id}"` / `"Reopened account {id}"` when only the closed state changed
  - `"Deleted account {id}"` / `"Deleted account {id} and its {n} entries"`
  - `"Reordered accounts"`
  - Kind is always `account change`.
- No-op: an edit identical to the stored record, or a reorder to the same order, raises `EditInvalid([(("body",), "Nothing to save.")])`.

- [ ] **Step 1: Write the failing tests**

```python
def test_add_account_goes_last(self):
    change = add_account(rows, AccountInput("Harbor Saver", "Harbor", None, "Savings", "GBP", False, None))
    (acc,) = change.add.accounts
    self.assertEqual((acc.position, acc.status, change.summary), (1, "Active", "Added account Harbor Saver"))

def test_duplicate_reserved_and_invalid_fields(self):                 # Review Focus 3
    for bad_id in ["Bank A", "Holdings", "total", "  "]:
        with self.subTest(bad_id=bad_id):
            with self.assertRaises(EditInvalid) as ctx:
                add_account(rows, AccountInput(bad_id, None, None, "Savings", "GBP", False, None))
            self.assertIn(("body", "account_id"), [loc for loc, _ in ctx.exception.problems])
    with self.assertRaises(EditInvalid) as ctx:
        add_account(rows, AccountInput("X", None, None, "Pension", "EUR", False, None))
    self.assertEqual({loc for loc, _ in ctx.exception.problems}, {("body", "type"), ("body", "currency")})

def test_rename_keeps_uid_and_entries(self):
    change = edit_account(rows, uid_a, replace(input_a, account_id="Bank A2"))
    self.assertEqual(change.add.accounts[0].account_uid, uid_a)
    self.assertEqual(change.close.entries, [])
    self.assertEqual(change.summary, "Edited account Bank A2 (renamed from Bank A)")

def test_closed_date_before_last_entry_is_invalid(self):              # Review Focus 4
    with self.assertRaises(EditInvalid) as ctx:
        edit_account(rows, uid_a, replace(input_a, closed=True, closed_date=date(2025, 2, 1)))
    self.assertEqual(ctx.exception.problems[0][0], ("body", "closed_date"))

def test_close_without_date_and_reopen(self):
    closed = edit_account(rows, uid_a, replace(input_a, closed=True))
    self.assertEqual((closed.add.accounts[0].status, closed.summary), ("Closed", "Closed account Bank A"))

def test_delete_needs_confirmation_with_entries(self):
    with self.assertRaises(NeedsConfirmation):
        delete_account(rows, uid_a, with_entries=False)
    change = delete_account(rows, uid_a, with_entries=True)
    self.assertEqual(len(change.close.entries), 3)
    self.assertEqual(change.summary, "Deleted account Bank A and its 3 entries")

def test_reorder_touches_only_moved_accounts(self): ...
def test_noop_edit_is_invalid(self): ...
def test_preview_applies_change(self):
    self.assertEqual([a.account_id for a in preview(rows, add_change).accounts], ["Bank A", "Harbor Saver"])
```

- [ ] **Step 2: Run them to verify they fail.** Run `uv run python -m unittest tests.test_edit_accounts -v`. Expected: ImportError.
- [ ] **Step 3: Implement** `editing.py` and `edit_accounts.py`.
- [ ] **Step 4: Run** `uv run python -m unittest tests.test_edit_accounts -v`, then the full suite. Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "Validate and compute account edits as Book changes"`

---

### Task 3: Entry batches, trades and tickers (pure)

**Files:**
- Create: `personal_finance/books/edit_entries.py`
- Test: `tests/test_edit_entries.py`

**Interfaces:**
- Consumes: `BookRows`, `Change`, `EditInvalid`, `preview` (Tasks 1–2).
- Produces:
  - `@dataclass(frozen=True) class TradeInput: isin: str; name: str; type: str; shares: float; price: float; amount: float`. `type` is `"Buy"` or `"Sell"`; `shares` is entered positive.
  - `@dataclass(frozen=True) class EntryInput: id: int | None; date: datetime; balance: float; description: str | None; trade: TradeInput | None`
  - `set_entries(rows: BookRows, account_uid: UUID, items: list[EntryInput], new_tickers: dict[str, str | None]) -> Change`. `items` is the account's complete desired list, oldest first, with same-day order as listed. Kind is `manual edit`.
  - `number_entries(existing: list[float | None]) -> list[float]` (algorithm below).
  - `set_tickers(rows: BookRows, tickers: dict[str, str | None]) -> Change`. Blank or `None` removes an ISIN's ticker. Kind is `ticker change`; the summary is `"Edited tickers: {n} changed"`.
- Rules for `set_entries`. Problems go under `("body", "entries", i, <field>)`:
  - Dates must be non-decreasing in the list. Otherwise every out-of-order item gets "Entries must be in date order."
  - An `id` that isn't an open row of this account gets "Unknown entry". A repeated `id` gets "Duplicate entry".
  - `balance` must be a finite number.
  - No entry may be dated after the account's `closed_date`.
  - A `trade` is only allowed on accounts of type `Investment`. Its fields: `isin` stripped and upper-cased, non-empty; `name` non-empty; `type` Buy or Sell; `shares` > 0; `price` ≥ 0; `amount` ≥ 0.
  - Stored `TradeDetails.shares = -shares` for a Sell.
  - Open rows of the account missing from `items` are deleted (closed).
  - An item whose `date`, `balance`, `description`, `trade` and assigned transaction number all equal its stored row is untouched. Any other item with an id is "changed": the old row is closed and a new row added.
  - New and changed rows get:
    - `amount` = balance − previous balance in the resulting list (the first entry's own balance);
    - `raw` and `external_id` kept from the old row (new rows: `{}` and `None`);
    - when `description` changed and `raw` has a `"description"` key, that key is updated too.
  - `new_tickers`: entries for ISINs that have no ticker row yet, added when the value isn't blank.
  - Summary: `"Edited {account_id}: {a} added, {c} changed, {d} deleted"`, omitting zero parts. A batch with no changes raises `EditInvalid([(("body",), "Nothing to save.")])`.
- `number_entries` keeps every existing number that can stay and numbers the rest between their neighbours:

```python
def number_entries(existing: list[float | None]) -> list[float]:
    # 1. keep = indices of a longest strictly increasing subsequence of the non-None
    #    numbers (ties: prefer earlier indices), so the fewest rows are renumbered.
    # 2. every other index is a gap item; for a run of k gap items between kept
    #    neighbours lo and hi (either may be missing):
    #      lo and hi missing -> 1, 2, ..., k
    #      hi missing        -> lo + 1, ..., lo + k
    #      lo missing        -> hi - k, ..., hi - 1
    #      both present      -> lo + (hi - lo) * j / (k + 1) for j = 1..k
```

- [ ] **Step 1: Write the failing tests**

```python
def test_number_entries(self):
    self.assertEqual(number_entries([1, 2, None, 3]), [1, 2, 2.5, 3])
    self.assertEqual(number_entries([1, 3, 2]), [1, 3, 4])            # 2 moved after 3
    self.assertEqual(number_entries([None, None]), [1, 2])
    self.assertEqual(number_entries([None, 5]), [4, 5])

def test_insert_between_leaves_others_untouched(self):               # Review Focus 2
    items = current_items(rows)                                       # ids, oldest first
    items.insert(1, EntryInput(None, datetime(2025, 1, 15), 130.0, "Typed", None))
    change = set_entries(rows, uid_a, items, {})
    self.assertEqual(change.close.entries, [])
    (new,) = change.add.entries
    self.assertEqual((new.transaction_number, new.amount), (1.5, 30.0))
    self.assertEqual(change.summary, "Edited Bank A: 1 added")

def test_edit_and_delete(self):
    items = current_items(rows)
    items[2] = replace(items[2], balance=125.0)
    del items[0]
    change = set_entries(rows, uid_a, items, {})
    self.assertEqual(len(change.close.entries), 2)
    self.assertEqual(change.summary, "Edited Bank A: 1 changed, 1 deleted")

def test_entry_after_closed_date_is_invalid(self):                    # Review Focus 4
    ...assert ("body", "entries", 3, "date") in locs

def test_out_of_order_unknown_and_duplicate_ids(self): ...
def test_trade_rules(self):
    # non-Investment account -> ("body","entries",i,"trade"); shares 0 -> (...,"trade","shares")
    # a Sell of 2.0 is stored with shares -2.0
def test_new_ticker_added_with_trade(self):
    change = set_entries(rows, inv_uid, items_with_new_isin, {"XS0000000009": "FUNDZ.L"})
    self.assertEqual(change.add.tickers, {"XS0000000009": "FUNDZ.L"})
def test_description_updates_raw(self): ...
def test_set_tickers(self): ...  # change + remove (None) -> summary "Edited tickers: 2 changed"
def test_noop_is_invalid(self): ...
```

- [ ] **Step 2: Run them to verify they fail.** Run `uv run python -m unittest tests.test_edit_entries -v`. Expected: ImportError.
- [ ] **Step 3: Implement** `edit_entries.py`.
- [ ] **Step 4: Run** `uv run python -m unittest tests.test_edit_entries -v`, then the full suite. Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "Compute entry batches, trades and ticker edits as Book changes"`

---

### Task 4: Versions with editable accounts

**Files:**
- Modify:
  - `personal_finance/books/sheets.py`: skip accounts with no entries.
  - `personal_finance/books/version.py`
  - `personal_finance/account_stats.py`
  - `personal_finance/api/models.py`, `personal_finance/api/routes.py`
- Test: `tests/test_book_sheets.py`, `tests/test_account_stats.py`, `tests/test_books_api.py`

**Interfaces:**
- Produces:
  - `content_to_sheets` leaves out of the `Accounts` sheet, and gives no sheet to, every account with no entries.
  - `build_version` raises `ValueError("No account has entries yet.")` when no account has entries (the "no accounts" case keeps its message).
  - `LoadedVersion` gains `account_uids: dict[str, UUID]` (account id → uid, for the accounts in the version) and `trade_only: frozenset[str]` (account ids whose entries all have trades).
  - `account_stats(accounts, holdings=None, today=None, never_stale: frozenset[str] = frozenset())`: accounts in `never_stale` always have `stale=False`.
  - `AccountInfo` gains `uid: Optional[UUID]`, which is `None` for the synthetic `Holdings` account. The `accounts` route passes `never_stale=version.trade_only`.

- [ ] **Step 1: Write the failing tests**
  - `test_account_without_entries_is_skipped` (the sheets and the version omit it, and the others still build).
  - `test_no_entries_anywhere` asserts `ValueError` with the message `"No account has entries yet."`.
  - `test_trade_only_account_never_stale` (`account_stats` with `never_stale`).
  - `test_meta_accounts_have_uids` (`GET .../meta`: each non-Holdings account has `uid` equal to the stored `account_uid`, and Holdings has `null`).
- [ ] **Step 2: Run them to verify they fail.** Run `uv run python -m unittest tests.test_book_sheets tests.test_account_stats tests.test_books_api -v`.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the full suite. Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "Skip empty accounts in versions, expose account uids, never flag trade-only accounts stale"`

---

### Task 5: Editing API

**Files:**
- Create: `personal_finance/api/edit_models.py`, `personal_finance/api/edit_routes.py`, `tests/test_edit_api.py`
- Modify: `personal_finance/api/main.py` (router, exception handlers)

**Interfaces:**
- Consumes: Tasks 1–4.
- Produces endpoints (every write returns 201 with `UpdateInfo` from `books_routes._update_info`, and refreshes the cache by calling `versions.forget(book_id)`):

| Method & path | Body / query | Notes |
|---|---|---|
| `GET /api/books/{id}/accounts` | — | `{base_update, accounts: [AccountOut + entries: int]}` (all open accounts, including ones with no entries) |
| `POST /api/books/{id}/accounts` | `{base_update, account: AccountIn}` | |
| `PATCH /api/books/{id}/accounts/{uid}` | `{base_update, account: AccountIn}` | |
| `DELETE /api/books/{id}/accounts/{uid}` | `?base_update=&with_entries=false` | `NeedsConfirmation` → 409 with its message |
| `PUT /api/books/{id}/accounts/order` | `{base_update, account_uids: [...]}` | |
| `GET /api/books/{id}/accounts/{uid}/entries` | — | `{base_update, account: AccountOut, entries: [EntryOut], tickers: {isin: yf}}`, entries oldest first |
| `PUT /api/books/{id}/accounts/{uid}/entries` | `{base_update, entries: [EntryIn], new_tickers: {isin: yf or null}}` | |
| `GET /api/books/{id}/tickers` | — | `{base_update, tickers: [{isin, name, yf_name, held}]}`; `name` = latest trade name, `held` = total shares > 0 |
| `PUT /api/books/{id}/tickers` | `{base_update, tickers: {isin: yf or null}}` | |

- Models (`edit_models.py`):
  - `AccountIn` = `AccountInput`'s fields.
  - `AccountOut{uid, account_id, bank, account_number, type, currency, closed, closed_date}`.
  - `EntryIn{id?, date: datetime, balance, description?, trade?: TradeIn}`; `TradeIn` = `TradeInput`'s fields.
  - `EntryOut{id, date, balance, description, change: float | None (None for the first entry), trade: TradeOut | None}`, where `TradeOut.shares` is shown positive.
  - `base_update: int | None` is required (explicit `null` for an empty Book).
- Flow for each write:
  1. `rows = repo.load_rows(id)`;
  2. compute the `Change`;
  3. `content = preview(rows, change)`;
  4. if any account in `content` has entries, `build_version(content, date.today(), id, 0)` (a `ValueError` becomes 422 `[{"loc": ["body"], "msg": str(error)}]`);
  5. `repo.apply_update(id, change.kind, change.summary, change.add, change.close, expected_latest=body.base_update)`.
- Exception mapping:
  - `StaleUpdate` → 409 with the global message;
  - `EditInvalid` → 422 `{"detail": [{"loc": list(loc), "msg": msg}]}`;
  - `NeedsConfirmation` → 409 `{"detail": message}`;
  - `BookNotFound` → 404 (existing handler).

- [ ] **Step 1: Write the failing tests** (each test class calls `reset_database()` and imports the offline fixture).

```python
def test_add_account_to_empty_book_then_entries(self):
    book = client.post("/api/books", json={"name": "Empty"}).json()
    r = client.post(f"/api/books/{book['id']}/accounts", json={"base_update": None, "account": ACC})
    self.assertEqual((r.status_code, r.json()["seq"], r.json()["kind"]), (201, 1, "account change"))
    self.assertEqual(client.get(f"/api/books/{book['id']}/versions/1/meta").status_code, 409)  # no entries yet
    uid = client.get(f"/api/books/{book['id']}/accounts").json()["accounts"][0]["uid"]
    r = client.put(f"/api/books/{book['id']}/accounts/{uid}/entries",
                   json={"base_update": 1, "entries": [{"date": "2025-01-31T00:00:00", "balance": 100.0}], "new_tickers": {}})
    self.assertEqual(r.json()["summary"], "Edited Harbor Saver: 1 added")
    self.assertEqual(client.get(f"/api/books/{book['id']}/versions/2/meta").status_code, 200)

def test_stale_base_update_is_409_and_writes_nothing(self):          # Review Focus 1
    first = client.post(f"/api/books/{id}/accounts", json={"base_update": 1, "account": ACC})
    second = client.post(f"/api/books/{id}/accounts", json={"base_update": 1, "account": ACC2})
    self.assertEqual(second.status_code, 409)
    self.assertEqual(second.json()["detail"], "This Book changed since you opened it. Reload to see the latest version.")
    self.assertEqual(len(client.get(f"/api/books/{id}/updates").json()), 2)

def test_invalid_entries_are_422_with_locations(self):
    r = put_entries(...balance="abc" at index 1, a date after closed date at index 2...)
    self.assertEqual(r.status_code, 422)
    self.assertIn(["body", "entries", 2, "date"], [p["loc"] for p in r.json()["detail"]])

def test_delete_with_entries_needs_confirmation(self): ...  # 409, then with_entries=true -> 201
def test_edit_is_undoable(self):
    # edit an entry's balance -> update 2; undo 2 -> GET entries shows the original balance
def test_entries_get_shapes(self):
    # change None for first entry; trades show positive shares; tickers dict present
def test_tickers_get_and_put(self): ...
def test_unknown_book_is_404_and_unknown_account_422(self): ...
```

- [ ] **Step 2: Run them to verify they fail.** Run `uv run python -m unittest tests.test_edit_api -v`. Expected: 404/405 or ImportError.
- [ ] **Step 3: Implement** the models, routes and exception handlers.
- [ ] **Step 4: Run** `uv run python -m unittest tests.test_edit_api -v`, then the full suite. Expected: PASS, and output clean.
- [ ] **Step 5: Commit** — `git commit -m "Add the editing API for accounts, entries and tickers"`

---

### Task 6: Frontend core, empty Books, Manage menu and carry-over fixes

**Files:**
- Modify:
  - `web/src/app/core/models.ts`, `api.service.ts`, `book.service.ts`
  - `web/src/app/app.html`, `app.ts`, `app.routes.ts`
  - `web/src/app/pages/books/books.page.*`, `web/src/app/pages/history/history.page.*`
- Create: `web/src/app/core/unsaved-changes.guard.ts` (+ spec)
- Test: the matching `*.spec.ts` files

**Interfaces:**
- Consumes: the Task 5 endpoints and models.
- Produces:
  - **TypeScript models** mirroring `edit_models.py`: `AccountOut`, `AccountIn`, `EntryOut`, `EntryIn`, `TradeIn`, `TradeOut`, `AccountsList`, `AccountEntries`, `TickerRow`, `TickersList`. `AccountInfo` gains `uid: string | null`.
  - **`ApiService` methods:**
    - `createBook(name)`, `listAccounts(id)`;
    - `addAccount(id, base, account)`, `editAccount(id, uid, base, account)`, `deleteAccount(id, uid, base, withEntries)`, `reorderAccounts(id, base, uids)`;
    - `getEntries(id, uid)`, `saveEntries(id, uid, base, entries, newTickers)`;
    - `getTickers(id)`, `saveTickers(id, base, tickers)`.
  - **`BookService.afterSave(id: string): Observable<void>`:** `showLatest(id)` plus `updates.reload()`.
  - **`showLatest` error path (carry-over):** on failure it sets `meta(null)` and `loadError` with the server's message, so a stale banner never stays.
  - **`unsavedChangesGuard: CanDeactivateFn<{ hasUnsavedChanges(): boolean }>`:** asks with `ConfirmDialog` ("You have unsaved changes. Leave without saving?"); the component also handles `beforeunload`.
  - **Routes** under `books/:bookId`:
    - `manage/accounts` (Task 7);
    - `manage/accounts/:uid/entries` (Task 8, `canDeactivate: [unsavedChangesGuard]`);
    - `manage/tickers` (Task 9).
    - None needs a loaded version. Entering one drops `?v=`.
    - Create placeholder components (heading only) for the three pages so routing compiles; Tasks 7–9 replace them.
  - **Toolbar:** a `Manage` menu (Accounts, Tickers), shown when `book()` is set and `isLatest()` is true or `meta()` is null.
  - **Books page:** a `New empty Book` button opens a name dialog, calls `createBook` and navigates to `/books/{id}/history`.
  - **History empty state:** `This Book has no data yet.` plus an `Add your first account` button linking to `manage/accounts`.
  - **"Go to latest" (carry-over):** errors show a snackbar with the reason.

- [ ] **Step 1: Write the failing specs:**
  - `api.service` URL and bodies for each new method;
  - `afterSave` reloads updates and meta;
  - `showLatest` failure clears meta and sets loadError;
  - the guard prompts only when `hasUnsavedChanges()`;
  - the Manage menu is hidden on a past version;
  - New empty Book posts `{name}` and navigates;
  - the History empty-state button links to `manage/accounts`.
- [ ] **Step 2: Run** `cd web && fnm exec --using=24 -- npx.cmd ng test --watch=false`. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the tests and `fnm exec --using=24 -- npm.cmd run build`. Expected: PASS and a successful build.
- [ ] **Step 5: Commit** — `git commit -m "Add editing services, empty Books and the Manage menu"`

---

### Task 7: Manage accounts page

**Files:**
- Create: `web/src/app/pages/manage-accounts/manage-accounts.page.{ts,html,scss,spec.ts}`, `account-form.dialog.ts`

**Interfaces:**
- Consumes: Task 6 services. It always works on the latest update; `base_update` comes from `listAccounts`.
- Produces:
  - **A table of accounts** in order: id, bank, type, currency, status (`Closed` + date, or `Closed (at last entry)`), and entry count. Actions:
    - Edit (dialog);
    - Close/Reopen (dialog with an optional closed date);
    - Move up/down (`reorderAccounts`);
    - Edit entries (link to `../accounts/{uid}/entries`);
    - Delete: `ConfirmDialog`. With entries, a 409 opens a second confirm, "Delete with its N entries", and then `withEntries=true`.
  - **An `Add account` button** opens the same dialog. The dialog fields are the `AccountIn` fields, with type and currency as selects from the allowed values.
  - **A 422 shows the server messages** next to the fields matching `loc[1]`.
  - **After each save:** `BookService.afterSave(id)`, then reload the list.
  - **A 409 stale error** shows the message and a `Reload` button.

- [ ] **Step 1: Write the failing specs:**
  - the list renders, and the closed-at-last-entry label shows;
  - adding posts the dialog values with `base_update`;
  - a 422 puts `msg` under the `account_id` field;
  - delete with entries: the 409 leads to a second confirm and then `with_entries=true`;
  - a stale 409 shows Reload.
- [ ] **Step 2: Run** the tests. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the tests and build. Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "Add the Manage accounts page"`

---

### Task 8: Entries editor

**Files:**
- Create: `web/src/app/pages/entries-editor/entries-editor.page.{ts,html,scss,spec.ts}`
- Modify: `web/src/app/pages/accounts/accounts.page.html` (an `Edit entries` link in the detail panel when `isLatest()` and the account has a `uid`)

**Interfaces:**
- Consumes: `getEntries` / `saveEntries`, `afterSave`, `unsavedChangesGuard` (Task 6).
- Produces:
  - **An AG Grid table, newest first,** with columns date, balance, change (computed live from the edited rows), and description. Investment accounts also show buy/sell, ISIN, name, shares, price and amount. *(Plan ruling: AG Grid, since it's already used and handles accounts with thousands of entries.)*
  - **Row actions:**
    - add row (date defaults to today; balance prefilled with the latest balance);
    - delete row;
    - move up/down, only among rows with the same date.
  - **A "balance from amount" helper** fills balance = previous balance + amount; for a trade, − amount for a Buy and + amount for a Sell.
  - **Edited rows are highlighted.** `hasUnsavedChanges()` is true when the rows differ from what was loaded.
  - **New ISINs:** a trade with an ISIN missing from `tickers` shows a ticker field. A blank ticker shows the warning `No ticker: prices will fall back to the cost basis.`
  - **Save** sends the full list oldest first (`id` for loaded rows) and `new_tickers`, then calls `afterSave`, reloads, and clears the edits.
  - **A 422 highlights cells** by `loc[2]` (row index in the sent list) and `loc[3]` (field), with the messages.
  - **A 409** shows its message (stale → `Reload`).
  - **Cancel** reloads from the server.

- [ ] **Step 1: Write the failing specs:**
  - load and render (newest first; change column; trade columns only for Investment);
  - adding a row and saving sends the oldest-first list with the new item having no `id`;
  - a 422 at `["body", "entries", 2, "date"]` marks the matching row's date;
  - leaving with edits triggers the guard, and cancelling keeps the edits (Review Focus 5);
  - a new ISIN shows the ticker field and sends `new_tickers`;
  - the `Edit entries` link appears on the Accounts tab only on the latest version.
- [ ] **Step 2: Run** the tests. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the tests and build. Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "Add the entries editor"`

---

### Task 9: Tickers page

**Files:**
- Create: `web/src/app/pages/tickers/tickers.page.{ts,html,scss,spec.ts}`

**Interfaces:**
- Consumes: `getTickers` / `saveTickers`, `afterSave`.
- Produces:
  - **A table** of ISIN, name, held (yes/no) and an editable Yahoo ticker. Held ISINs with no ticker show the warning icon and the text `Prices will fall back to the cost basis.`
  - **Save** sends only the changed ISINs (blank → `null`). It is disabled when nothing changed, and errors show as on the other pages.

- [ ] **Step 1: Write the failing specs:** render with a warning; edit and save sends only the changed ISINs; blank sends `null`.
- [ ] **Step 2: Run** the tests. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the tests and build. Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "Add the Tickers page"`

---

### Task 10: Docs and end-to-end check

**Files:**
- Modify: `README.md`, `CLAUDE.md`

- [ ] **Step 1: Update `README.md`** (using the app: empty Books, Manage accounts, editing entries and trades, Tickers, undo of edits).
- [ ] **Step 2: Update `CLAUDE.md`** (editing modules and `Change`, `load_rows` + `expected_latest`, the edit API and its 409/422 shapes, accounts without entries left out of versions, new pages).
- [ ] **Step 3: Full test run.** Run `uv run python -m unittest discover tests` and `cd web && fnm exec --using=24 -- npx.cmd ng test --watch=false`. Expected: all PASS.
- [ ] **Step 4: Manual check in the browser,** with fictional data only:
  1. Create an empty Book, add two accounts, and add entries to one.
  2. Insert an entry on an earlier date and confirm the other balances didn't change.
  3. Edit and delete an entry. Add a trade with a new ISIN and ticker on an Investment account.
  4. Close an account, then reorder the accounts.
  5. Open a past version and confirm the Manage menu is hidden.
  6. Undo the last edit.
  7. Make a stale save from a second tab and confirm it's refused.
  8. Check light and dark themes.
- [ ] **Step 5: Run the personal-terms grep** (expected: no output), then commit — `git commit -m "Document editing Books by hand"`
