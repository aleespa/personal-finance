# Books Phase 2: editing by hand — design

Date: 2026-11-28
Status: draft, for review
Parent design: `docs/specs/2026-11-28-books-design.md` (Phase 2 of "Suggested phases").
Builds on Phase 1 as merged in `main`.

## Intent

Phase 1 can create a Book from a workbook, but nothing can change it afterwards. To
keep a Book current today the user has to edit the workbook in Excel and create a new
Book, which loses the history the Books were built for.

Phase 2 lets the user change a Book in the app: add, edit and delete accounts and
their entries (including investment trades), and edit the ticker list. Each save is an
update in the Book's history, so every earlier state stays viewable and the latest
save can be undone. It is also the first way to grow a Book created empty.

Some accounts only ever get data this way, such as a manually tracked foreign-currency
account or a hand-kept investment account with no export. For the rest, it is how
mistakes get corrected until bank imports arrive in Phase 3.

## Goals

1. Create an empty Book from the UI (the API already exists).
2. Accounts: add, edit (id, bank, type, currency, account number, status and closed
   date), close, reopen and delete.
3. Entries of any account: add, edit and delete balance entries, several at once in a
   single save.
4. Trades on investment accounts: add, edit and delete entries with trade details. The
   form suggests the cash balance, and an unknown ISIN asks for its Yahoo ticker.
5. Ticker list: view and edit ISIN → Yahoo ticker.
6. Every save is one update with a readable summary. It appears in History, can be
   viewed as a past version, and can be undone while it's the latest update.

## Non-goals

- Bank imports and recipes (Phase 3) and broker trade imports (Phase 4).
- Uploading a newer workbook to an existing Book as an update.
- Pasting many rows from Excel into the entry editor.
- Editing a past version. Past versions stay read-only, and edits always apply to the
  latest update.
- Undoing anything but the latest update, and redo (as in Phase 1).
- Editing several Books at once, or several users editing (single user, local).
- FX conversion (unchanged: everything is treated as GBP).

## Anti-goals (a failure even if it works)

- A save that changes entries the user didn't touch. In particular, editing or adding
  an entry in the past never silently rewrites the balances after it.
- A save that lands on a different state than the one the user was looking at. If the
  Book changed in between, the save is refused rather than merged blindly.
- Losing typed edits without warning, for example by navigating away from an unsaved
  editor.
- Saving something the dashboard can't build, such as entries after an account's
  closed date or a duplicate account id. Invalid input is rejected with the same kind
  of messages the workbook upload gives, and nothing is saved.
- Real bank, account or holding names anywhere in the repo, including tests and
  fixtures (the app is generic).

## Constraints

- Everything in the parent design's Constraints and Decisions still holds: local,
  single user, Postgres, FastAPI, the existing Angular app, and generic code.
- Status codes are unchanged:
  - 404 = unknown Book;
  - 409 = not applicable here (undone or missing version, undo of a non-latest update,
    and now also a stale edit);
  - 422 = invalid input, with messages that name the field and the problem.
- Every write goes through `BookRepository.apply_update` (one transaction, one update,
  undoable). No other write path may change versioned rows.
- **No compatibility with past workbook layouts is required** (user decision). The
  workbook format may change in any phase: for example, dropping the `Holdings` sheet
  in favour of trade columns on the investment accounts' own sheets. Migrating the
  user's own workbook to a new format happens outside the app and outside the repo;
  the app doesn't need to read old layouts. Phase 2 itself doesn't need a format change
  and keeps the Phase 1 format. *(Claude's call: changing the format isn't needed to
  edit Books, so it would only add work here.)*
- A version still ends on its update's date. Today's edit creates today's update, so
  the latest version moves forward to today when the user saves.

## Decisions

| Topic | Decision |
|---|---|
| Granularity | One save = one update. An editor can hold several changes (e.g. three new monthly balances) and saves them together. *(Claude's call: fewer, more meaningful history entries; undo removes the whole save.)* |
| Where edits apply | Only on the latest version. Edit controls are hidden on past versions (the read-only banner already explains why). |
| Concurrency | Every write sends `base_update`, the update the user was looking at. If it isn't the Book's latest non-undone update, the write is refused with 409 "This Book changed since you opened it. Reload to see the latest version." and nothing is saved. *(Claude's call: the only way to guarantee "lands on the state the user saw", including across two browser tabs.)* |
| Balance is the truth | The user types the balance after the entry, as the workbook did. The form shows the change from the previous entry and offers "balance from amount" (previous balance ± an amount) as a typing aid only. Saving never recomputes other entries. *(Claude's call, from the anti-goal.)* |
| Order within a day | A new entry goes after the other entries of its date. Editing an entry's date moves it to the end of its new date. Same-day order can be changed with "move up / move down", which renumbers only that day. *(Claude's call.)* |
| Trades | Only accounts of type `Investment` show trade fields. A trade entry's balance is the account's cash after the trade. The form suggests previous balance − amount for a buy and + amount for a sell, and the user can change it. Shares are entered positive and stored negative for a sell, as in Holdings today. |
| Unknown ISIN | Saving a trade whose ISIN has no ticker requires a Yahoo ticker in the same form, and it is saved in the same update. A blank ticker is allowed but warned about ("prices will fall back to the cost basis"). *(Claude's call.)* |
| Deleting an account | Allowed when it has no entries. With entries it needs an explicit "Delete with its N entries" confirmation. Either way it's one undoable update. |
| Closing an account | Closing sets a closed date, which must not be before the account's last entry. Reopening clears it. Status follows the closed date, as in the workbook rules. |
| Renaming an account | Allowed; the id must stay unique in the Book. Entries follow because they reference the account's stable `account_uid`, not its id. |
| Validation | The same rules as the workbook: account type and currency allowed values, unique ids, dates required, balances numeric, no entries after a closed date. All problems in one save are reported together, field by field. |
| Update kinds and summaries | `account change`, `manual edit` and `ticker change`, with summaries such as "Edited Northbank Current: 3 entries added, 1 changed" or "Added account Harbor Saver". |

## Concepts and data

No schema change is expected; the Phase 1 tables already version accounts, entries and
tickers.

- **Entry identity.** A versioned row id changes whenever the row is edited (the old row
  closes and a new one opens). Editors read the latest version together with row ids,
  and writes refer to those ids. The `base_update` check guarantees the ids are still
  current.
- **Edit = close + add.** Editing an entry closes its row and adds a new one carrying the
  new values (same account, recomputed `transaction_number` where order changed).
  Deleting closes it. Renumbering a day closes and re-adds the moved entries of that day
  only.
- **Raw rows.** An edited entry keeps its `raw` bank columns unless the user changes a
  field that came from them, such as the description. A new manual entry has
  `raw = {}`. *(Claude's call: Phase 3 matching relies on raw columns, so edits keep
  them.)*
- **Stale flag.** An account whose entries are all trades (a hand-kept investment
  account) is not flagged stale by the 60-day rule. This was deferred from Phase 1:
  such accounts change only when the user trades.

## Flows

### Create an empty Book
On the Books page, "New empty Book" asks for a name and opens the Book's History,
which shows an empty state with "Add your first account".

### Manage accounts
- A **Manage accounts** page per Book (latest version only) lists accounts in their
  order. It offers Add, Edit, Close/Reopen and Delete.
- Add and Edit use one form: id, bank, type, currency, account number, and closed date
  (optional).
- New accounts go to the end of the order, and the order can be changed with move
  up/down. Order is cosmetic, but it's what the dashboard lists.
- Each save is one update.

### Edit an account's entries
- Opened from the account's detail panel on the Accounts tab ("Edit entries"), and from
  Manage accounts.
- A table of the account's entries, newest first:
  - columns: date, balance, change from the previous entry, description;
  - for investment accounts, also: buy/sell, ISIN, name, shares, price, amount.
- The user can add rows, edit cells and delete rows. Changed rows are highlighted.
- Save applies everything as one update. Cancel drops the edits.
- Navigating away with unsaved edits asks for confirmation.
- The form shows each row's change from the previous entry live, so a typo in a
  balance stands out before saving.
- Validation errors come back per row and per field, and nothing is saved until all are
  fixed.

### Edit tickers
A **Tickers** page lists ISIN, fund name (from the Book's trades) and Yahoo ticker,
editable, with a warning for held ISINs without a ticker. Save = one update.

### After saving
- The page shows the new latest version (as after undo in Phase 1: `BookService` loads
  the new latest version, since the URL may not change).
- History lists the new update with its summary, and Undo is available on it.

## API (shape)

All writes take `base_update` and return the new `UpdateInfo`. The 409 for a stale
`base_update` is checked inside the same transaction that writes.

- `POST /api/books` (exists) creates an empty Book.
- `POST /api/books/{book}/accounts` adds an account.
- `PATCH /api/books/{book}/accounts/{account_uid}` edits, closes or reopens an account.
- `DELETE /api/books/{book}/accounts/{account_uid}?with_entries=true&base_update=N`
  deletes an account.
- `PUT /api/books/{book}/accounts/order` sets the account order.
- `GET /api/books/{book}/accounts/{account_uid}/entries` returns the latest version's
  entries with row ids, for the editor.
- `POST /api/books/{book}/accounts/{account_uid}/entries` applies a batch:
  `{base_update, add: [...], edit: [{id, ...}], delete: [id], reorder: [...]}`.
- `GET /api/books/{book}/tickers` and `PUT /api/books/{book}/tickers` read and replace
  the ticker list.

`BookInfo`/`VersionMeta` expose `account_uid` per account, so the UI can address
accounts across renames.

## UI (shape)

- **Books list:** a "New empty Book" button next to "New Book from workbook".
- **Book toolbar:** a **Manage** menu (Accounts, Tickers), shown only on the latest
  version.
- **Accounts tab:** the account detail panel gets "Edit entries" (latest version only).
- **Editors:** Material 3 forms and tables, light and dark, following the existing
  pages. AG Grid is already used for Transactions and may be reused for the entries
  table. *(Left to the builder.)*

## Carry-over fixes from Phase 1 (parked findings)

- After an undo, if the new latest version can't be loaded, clear the version and show
  the reason instead of keeping the undone version's banner.
- "Go to latest" failures on a dashboard tab are shown, not silent.
- The hand-kept investment account stale badge (see "Stale flag" above).

## Suggested phases

1. API: account writes, entry batches, tickers, `base_update` checks, validation and
   summaries, plus the stale-flag rule.
2. UI: empty Book, Manage accounts, Tickers.
3. UI: the entries editor (balances, then trades, then same-day reordering).
4. Carry-over fixes, docs (README, CLAUDE.md), and a manual check in the browser.

## Left to the builder

- Request and response models, field names, and how row ids are carried in the UI.
- Whether the entries editor uses AG Grid or a Material table.
- How "change from previous" is computed for the first entry, and whether it's shown
  for trades.
- Exact wording of summaries and validation messages (they must name the account, row
  and field).
