# Books Phase 3: coverage blocks — design

Date: 2026-11-28
Status: draft, for review
Parent design: `docs/specs/2026-11-28-books-design.md`. Builds on Phases 1–2 as merged
in `main`. It comes before bank imports, which become Phase 4 and use these blocks.

## Intent

The app's purpose is to consolidate many accounts and show how their balances evolve.
With the old workbook, the user kept it complete by hand: adding rows carefully,
avoiding gaps and overlaps, and using the transaction number to keep track.

A Book should make that bookkeeping explicit. For every account it must know which
periods its data covers, when each period was added, how far the account is up to
date, and where the holes are. A good Book has no gaps.

Entries alone can't say this. A month with no entries may be a quiet month (covered)
or a missing statement (a gap). So coverage is recorded separately, as **blocks**: each
time an account's data is updated, the update adds a block saying "this account's data
is complete from date A to date B". A block can be empty of transactions and still
cover its period.

## Goals

1. **Blocks.** Every account's coverage is a set of blocks, each with a start date, an
   end date and the update that added it. A block's update date is its **vintage**.
2. **Versioned like the rest of the Book.** Viewing the Book as of an earlier update,
   or undoing recent updates, removes the recent blocks, restoring the coverage (and
   entries) the Book had then.
3. **Gaps.** For every account the Book knows its covered-through date (the end of its
   latest covered period) and its gaps: periods between its first covered date and its
   covered-through date that no block covers.
4. **Dashboard.** For each account:
   - its blocks shown as a timeline, coloured by vintage;
   - its gaps marked;
   - its covered-through date.
   Uncovered stretches are shown as such on the balance charts, not silently drawn
   through.
5. **Workbook coverage.** The `Accounts` sheet gets coverage columns. Creating a Book
   from a workbook makes one block per account from those columns.
6. **Hand edits declare coverage.** Editing entries by hand can extend an account's
   coverage, adding a block.
7. **Replace on overlap** (rule used by Phase 4 imports and defined here): new data for
   a period that already has a block replaces that period's entries, after a warning
   that names the affected dates and entry counts.

## Non-goals

- Bank imports and recipes themselves (Phase 4). This phase defines the blocks they
  will create and the replace rule they will follow.
- Balance-chain checks across blocks (a block's opening balance not following on from
  the previous block's closing balance). These need amounts from imported files and
  come with Phase 4.
- Coverage for the synthetic `Holdings` account. It is derived from trades and has no
  coverage of its own.
- Supporting old workbook layouts. The new coverage columns are required.
- Shortening or removing coverage other than by undo isn't supported yet (known
  limitation): declaring coverage only adds or replaces it. *(Removing whole blocks from
  one onwards was added later: `docs/specs/2026-12-02-coverage-editor-design.md`.)*

## Anti-goals

- A gap that the dashboard hides, for example a balance line drawn across an uncovered
  period without marking it.
- An entry outside every block of its account. Data is always inside declared coverage.
- Replacing data without warning.
- Losing blocks or entries on undo. Undo and as-of views restore earlier coverage
  exactly, through the existing update versioning.
- Real names in the repo (the app stays generic).

## Concepts

### Block

`(account_uid, start, end)`: whole dates, inclusive. A block is versioned like
accounts and entries, carrying `valid_from` and `valid_to` update numbers, plus
`origin_update`, the update that first added that coverage. Its vintage is the `as_of`
date of its `origin_update`: a block re-added by a trim or a confirmation keeps the
vintage of the coverage it came from.

- Blocks of one account never overlap among the open rows. When a new block overlaps
  older ones, the older blocks are trimmed: closed and re-added without the overlapped
  part, which splits a block in two if the new one sits in its middle. Versioning means
  undo restores the original blocks.
- An account's **first covered date** is the earliest block start; its
  **covered-through date** is the latest block end.
- **Gaps** are the periods between the first covered date and the covered-through date
  that are in no block. Two adjacent blocks (one ends on day D, the next starts on day
  D + 1) leave no gap.
- An account with no blocks has no coverage. Its entries (if any) are invalid; see the
  rule below.

### Entries and blocks

Every entry's date must fall inside one of its account's blocks. Saving anything that
would leave an entry outside every block is refused with a field error. This is the
same rule that keeps data inside declared coverage.

### Replace on overlap

When an update brings data for an account over dates `[A, B]`:

1. The account's existing entries dated within `[A, B]` are closed, and the update's
   entries for `[A, B]` are added.
2. The new block `[A, B]` is added, and overlapping older blocks are trimmed.
3. Before confirming, the user sees a warning listing:
   - which dates were already covered, with their vintages;
   - how many existing entries will be replaced, and how many are new.

Entries outside `[A, B]` are never touched.

*(Claude's call: hand edits in Phase 2 keep their own row-level rules, see below. This
range rule applies to updates that declare a range: workbook seeding now, imports in
Phase 4.)*

## Flows

### Create a Book from a workbook

- The `Accounts` sheet gets two required columns, `Covered from` and `Covered to`
  (day-first dates, like the other dates).
- Each account gets one block `[Covered from, Covered to]`.
- Validation (the same 422 style as today, naming the sheet, column and row):
  - both columns are required;
  - `Covered from` ≤ `Covered to`;
  - every entry of the account must lie within the block;
  - a `Closed date` must not be after `Covered to`.

*(Claude's call: a closed account is covered to its closed date or later.)*

### Hand edits (Phase 2 editor)

- The entries editor shows the account's blocks and its covered-through date.
- Saving entries dated after the covered-through date extends coverage. The save adds
  a block from the day after the covered-through date to a **Covered to** date that the
  user can set. It defaults to the latest new entry's date and can't be earlier.
- An account with no blocks yet (a new account) asks for **Covered from**, which
  defaults to the earliest entry.
- Edits inside existing coverage (corrections) add no block.
- The Manage accounts page lists each account's covered-through date and number of
  gaps.
- A **Declare coverage** action covers a quiet period without entries: "this account
  had no transactions from A to B". It adds a block `[A, B]` with no entries. It warns
  and replaces if `[A, B]` overlaps existing coverage, following the replace rule, so
  declaring a quiet period over existing entries removes them only after the warning.

*(Claude's call: this is how the user fills a gap that really had no transactions.)*

### Dashboard

- **Accounts tab table:**
  - a new **Covered to** column replaces "days since update" and the 60-day stale
    flag;
  - a **Gaps** column gives the count and total days;
  - an account is flagged when it has gaps, or when its covered-through date is
    before the version's date. The flag text says which.
- **Account detail:** a coverage timeline with one bar per block, coloured by vintage
  (newest most prominent, with a legend of update dates; ranks run from 0.35 for the
  oldest to 1 for the newest on the theme's one-hue scale, so old blocks still stand out), gaps marked in a warning colour, and
  hover showing a block's dates and vintage.
- **Coverage page** (see Navigation): a coverage strip with one row per account, showing blocks and
  gaps across the whole history. It shows the Book's completeness at a glance.
- **Balance charts:** uncovered periods, both gaps and the time after an account's
  covered-through date, are marked: the line is drawn dashed or greyed, with shading on
  the time axis. Totals include the last known balance through gaps, as today, but the
  marking makes the assumption visible. The total line and the month-end balances by
  bank shade every account's uncovered periods (a closed account's only until it
  closed). The shading uses one opacity (0.18) so it shows on both themes.

*(Claude's call: the exact visual is left to the builder, within the existing chart
system.)*

### History and versions

- Each update's summary mentions coverage changes, for example "Northbank Current:
  covered to 30 Nov 2026 (+1 block)".
- Viewing an earlier version shows that version's blocks and gaps.
- Undo removes the latest update's blocks and restores any it trimmed.

### Navigation: a hierarchical side menu (user request)

The top tabs and the "Manage" dropdown are replaced by a menu down the left-hand side,
organised as a hierarchy:

- **Books:** the list of Books.
- **The open Book**, shown under its name, when a Book is open:
  - **Dashboard:** Overview, Accounts, Investments (only when the version has
    holdings), Transactions;
  - **Coverage:** the coverage overview for all accounts (see below);
  - **History;**
  - **Manage**, only on the latest version: Accounts, Tickers.

Behaviour:

- The current page is highlighted, and its group is expanded.
- Links keep the chosen version (`?v=`), as the tabs did.
- The top toolbar keeps the app name, the version picker and the theme toggle. The
  read-only banner for past versions stays above the content.
- On narrow screens the menu collapses behind a menu button.

*(Claude's calls:)*

- **Layout:** Material's sidenav component, with nested lists and expandable groups.
- **A Coverage page:** the Overview coverage strip from "Dashboard" moves to its own
  page, which shows every account's blocks and gaps. The Overview keeps a one-line
  summary ("2 accounts have gaps"), linking to it.

## Existing Books

Books created in Phases 1–2 have no blocks. A migration gives each account one block
from its first entry to its last entry, or to its closed date when that is later, marked
as **assumed**. The dashboard shows assumed blocks with a distinct style, so the user
knows to confirm or correct them. An account with no entries gets no block.
**Confirm coverage** in Manage accounts marks an account's assumed blocks as confirmed:
same dates and vintage, entries untouched, one update.

*(Claude's call: the new rules can't leave existing Books invalid, and inferred
coverage must not look like declared coverage.)*

## Constraints

- Everything in the parent design and Phase 2 still holds: local, single user;
  Postgres; one save = one update, undoable; `base_update` stale checks; 404, 409 and
  422 conventions; generic code; the app is offline in tests.
- Blocks use the same versioning as accounts and entries: `valid_from` and `valid_to`
  on a new table, written through `apply_update`, so undo and as-of views work
  unchanged.
- Dates are whole days. An entry's time of day doesn't affect which block it is in.

## Effect on Phase 4 (bank imports)

Implemented by `docs/specs/2026-11-29-books-importers-design.md`. The parent design's import flow changes as follows.

- The user picks a file, a recipe and the **date range the file covers**. The range
  defaults to the file's first and last transaction dates, and the user confirms or
  adjusts it, because quiet days at either end can't be inferred.
- The import follows **replace on overlap**: the preview shows new entries, replaced
  entries and the overlap warning. Row-by-row duplicate matching and most conflict
  screens are no longer needed.
- For files without a balance column, the opening balance comes from the Book's
  balance at the day before the range starts. If that day isn't covered (a gap), the
  preview asks for it.
- Balance-chain checks across blocks belong to Phase 4.

## Suggested steps

1. Blocks table and migration (assumed blocks for existing Books); repository loading
   and saving; the trim and replace logic in pure functions; gaps and covered-through
   date.
2. Workbook seeding with `Covered from` and `Covered to`, with validation; the demo
   workbook updated.
3. Hand edits: extend coverage on save, Declare coverage, the entries-inside-blocks
   rule, and update summaries.
4. API and dashboard: coverage in the Accounts table, the account timeline, the
   Overview strip, and marking uncovered periods on the balance charts.
5. Docs and a browser check.

## Left to the builder

- Table and API shapes; how blocks are carried to the frontend.
- Chart styling for uncovered periods, and timeline colours (within the validated
  palette rules in CLAUDE.md).
- Wording of warnings and flags. They must name the account, the dates and the counts.
