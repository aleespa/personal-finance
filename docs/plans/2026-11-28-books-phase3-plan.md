# Books Phase 3 (Coverage Blocks + Side Menu) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give every account coverage blocks (versioned periods of complete data with a vintage), detect gaps, show coverage across the dashboard, let workbooks and hand edits declare coverage, and replace the top tabs with a hierarchical side menu.

**Architecture:**
- **Storage.** A new versioned `blocks` table is written through `apply_update`, exactly like accounts and entries, so undo and as-of views work unchanged.
- **Pure logic.** `personal_finance/books/coverage.py` handles trimming overlapping blocks, gaps, covered-through dates and the "entries inside blocks" check.
- **Wiring.** Seeding, editing, the version builder and the API use it.
- **Angular.** A sidenav shell, a Coverage page, coverage columns and timelines, and coverage inputs in the editors.

**Tech Stack:** Python 3.13, FastAPI, SQLAlchemy Core, Alembic, Postgres; pandas and Plotly; Angular 22 + Material 3 (sidenav, lists), Vitest.

**Spec:** `docs/specs/2026-11-28-books-coverage-design.md` (parent: `docs/specs/2026-11-28-books-design.md`; Phase 2: `docs/specs/2026-11-28-books-phase2-design.md`).

## Global Constraints

- **Blocks are versioned** with `valid_from` and `valid_to` and written only through `BookRepository.apply_update`. Undo and as-of views must restore blocks exactly, including blocks an update trimmed.
- **Dates are whole days.** A block is `[start, end]`, inclusive. An entry's time of day doesn't affect which block it belongs to.
- **Blocks of one account never overlap** among open rows. A new block trims the older ones it overlaps (closes them and re-adds the parts it doesn't cover), splitting a block when needed.
- **Gaps** are the periods between an account's first covered date and its covered-through date that are in no block. Blocks ending on D and starting on D + 1 leave no gap.
- **Every entry must lie inside one of its account's blocks.** Anything else is refused with a field error.
- **Workbook `Accounts` sheet:** `Covered from` and `Covered to` are required (day-first dates), with `Covered from` ≤ `Covered to`. Every entry of the account must be inside that range, and a `Closed date` must not be after `Covered to`. One block per account.
- **Existing Books** get one assumed block per account, from its first to its last entry date, through an Alembic data migration. Accounts with no entries get none. Assumed blocks are displayed distinctly.
- **The synthetic `Holdings` account** has no coverage.
- **The 60-day stale flag is replaced by coverage.**
  - **Columns:** the Accounts table gets "Covered to" and "Gaps" (count and total days).
  - **Flag:** an active account is flagged when it has gaps or its covered-through date is before the version's date, and the text says which.
- **Replace on overlap:** declaring coverage `[A, B]` replaces the account's entries dated within `[A, B]` and trims older blocks. It needs explicit confirmation, a `NeedsConfirmation` 409 whose message names the dates and counts. Entries outside `[A, B]` are never touched.
- **Side menu (user request):**
  - The top tabs and the Manage dropdown become a left-hand, hierarchical side menu: **Books**; then, under the open Book's name, **Dashboard** (Overview, Accounts, Investments when the version has holdings, Transactions), **Coverage**, **History**, and **Manage** (Accounts, Tickers; latest version only).
  - The current page is highlighted and its group expanded, and links keep `?v=`.
  - The toolbar keeps the app name, the version picker and the theme toggle.
  - On narrow screens the menu collapses behind a menu button.
- **Everything from Phases 1–2 still holds:**
  - one save = one update;
  - `base_update` stale checks;
  - 404 = unknown Book; 409 = not applicable or needs confirmation; 422 `{"detail": [{"loc": [...], "msg": ...}]}`;
  - naive entry dates;
  - offline tests on `personal_finance_test`;
  - the generic repo: `git grep -n -i -F -f .personal-terms -- . ':!uv.lock' ':!web/package-lock.json'` prints nothing, and that file is never printed;
  - UTF-8 files;
  - charts follow the palette rules in CLAUDE.md (no new hues).
- **No compatibility with old workbook layouts.**

## Review Focus

1. **Undo of an update that trimmed or split blocks** restores the original blocks exactly. Test in Task 1.
2. **A block declared in the middle of an existing block** splits it into two. Adjacent blocks leave no gap. Tests in Task 2.
3. **A workbook entry dated outside its account's `Covered from`–`Covered to`** gives a 422 naming the sheet and Excel row, and no Book is created. Test in Task 3.
4. **Saving entries before the account's first covered date, or with a "Covered to" earlier than the latest new entry,** gives a 422 on that field and saves nothing. Test in Task 4.
5. **Narrow screen.** The side menu collapses and opens from the menu button, and choosing a page closes it. Test in Task 6.

---

## File Structure

```
personal_finance/db/tables.py                 + blocks table
personal_finance/db/migrations/versions/0002_blocks.py   schema + assumed-block data migration
personal_finance/books/content.py             + BlockRecord; BookContent.blocks
personal_finance/books/repository.py          blocks in BookRows / Closures / insert / close / undo / load
personal_finance/books/coverage.py            NEW pure logic: trim, gaps, covered_through, outside-entries
personal_finance/books/seed.py, data.py, schemas.py   Covered from / Covered to
personal_finance/books/edit_entries.py, edit_accounts.py, editing.py   coverage on edits; declare_coverage
personal_finance/books/version.py, account_stats.py   coverage per account; replaces stale
personal_finance/figures/coverage.py          NEW coverage timeline/strip figures + uncovered shading helper
personal_finance/api/edit_routes.py, edit_models.py, routes.py, models.py
data/demo_data.xlsx, tests/book_fixtures.py   coverage columns
web/src/app/app.{html,ts,scss,routes.ts}      sidenav shell
web/src/app/pages/coverage/                   NEW Coverage page
web/src/app/pages/{overview,accounts,entries-editor,manage-accounts}/   coverage UI
```

---

### Task 1: Blocks storage (table, migration, content, repository)

**Files:**
- Modify: `personal_finance/db/tables.py`, `personal_finance/books/content.py`, `personal_finance/books/repository.py`
- Create: `personal_finance/db/migrations/versions/0002_blocks.py`
- Test: `tests/test_db.py`, `tests/test_repository.py`

**Interfaces:**
- **Produces in `content.py`:**
  - `@dataclass(frozen=True) class BlockRecord: account_uid: UUID; start: date; end: date; assumed: bool = False; update: int | None = None; vintage: date | None = None`. `update` and `vintage` are filled only when read from the database (the `valid_from` seq and that update's `as_of`).
  - `BookContent` gains a last field `blocks: list[BlockRecord] = field(default_factory=list)`.
- **Produces in `repository.py`:**
  - `BookRows` gains `blocks: list[tuple[int, BlockRecord]] = field(default_factory=list)`.
  - `Closures` gains `blocks: list[int]`.
  - `apply_update` inserts `add.blocks` and closes `close.blocks`.
  - `undo` deletes and reopens `blocks` rows like the other tables.
  - `load_content` and `load_rows` return blocks ordered by account position, then `start`, each with `update` and `vintage` filled.
  - `delete_book` cascades.
- **Table `blocks`:** `id serial pk`, `book_id uuid fk→books cascade`, `account_uid uuid`, `start_date date`, `end_date date`, `assumed bool not null default false`, `valid_from int`, `valid_to int null`. Indexes on `(book_id, valid_from)` and `(book_id, valid_to)`.
- **Migration `0002`:**
  - Use explicit `op.create_table` and `op.create_index` calls, never `metadata.create_all`, plus a downgrade.
  - The data step inserts one assumed block per account row: `account_uid`, `start_date` = min(`date`) and `end_date` = max(`date`) over all `entries` rows of that `book_id` and `account_uid`, `assumed=true`, and `valid_from`/`valid_to` copied from the account row.
  - Account rows whose uid has no entries get no block.

- [ ] **Step 1: Write the failing tests**

```python
# test_db.py
def test_schema_matches_tables_and_version_is_0002(self): ...  # compare_metadata empty; alembic_version == "0002"
def test_migration_adds_assumed_blocks(self):
    # upgrade to 0001, insert a book, an update, an account row (valid_from=1) and two entries
    # (2025-01-05, 2025-03-20) with raw SQL, then upgrade to head
    # -> one blocks row: start 2025-01-05, end 2025-03-20, assumed True, valid_from 1, valid_to NULL
# test_repository.py
def test_blocks_round_trip_with_vintage(self):
    content = replace(simple_content(), blocks=[BlockRecord(uid_a, date(2025,1,1), date(2025,3,31))])
    repo.apply_update(book.id, "seed", "s", content, as_of=date(2026,1,2))
    (b,) = repo.load_content(book.id, 1).blocks
    self.assertEqual((b.start, b.end, b.assumed, b.update, b.vintage), (date(2025,1,1), date(2025,3,31), False, 1, date(2026,1,2)))
def test_undo_restores_trimmed_blocks(self):                       # Review Focus 1
    # update 2 closes block 1 and adds [2025-01-01..2025-01-31] and [2025-03-01..2025-03-31] plus a new
    # block [2025-02-01..2025-02-28]; undo 2 -> load_rows(book).blocks == the original single block
```

- [ ] **Step 2: Run them to verify they fail.** Run `uv run python -m unittest tests.test_db tests.test_repository -v`. Expected: FAIL.
- [ ] **Step 3: Implement** the table, the migration, the content fields and the repository support.
- [ ] **Step 4: Run** the full Python suite. Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "Store coverage blocks as versioned rows"`

---

### Task 2: Coverage logic (pure)

**Files:**
- Create: `personal_finance/books/coverage.py`, `tests/test_coverage.py`

**Interfaces:**
- Consumes: `BookRows`, `BlockRecord` (Task 1).
- Produces:
  - `@dataclass(frozen=True) class Gap: start: date; end: date` with a `days` property (`(end - start).days + 1`).
  - `def account_blocks(blocks: Iterable[BlockRecord], account_uid: UUID) -> list[BlockRecord]`: sorted by start.
  - `def covered_through(blocks: list[BlockRecord]) -> date | None`
  - `def first_covered(blocks: list[BlockRecord]) -> date | None`
  - `def gaps(blocks: list[BlockRecord]) -> list[Gap]`: between first covered and covered-through.
  - `def covered(blocks: list[BlockRecord], day: date) -> bool`
  - `def uncovered_ranges(blocks: list[BlockRecord], until: date) -> list[Gap]`: gaps, plus `[covered_through + 1, until]` when `until` is later. Empty when there are no blocks.
  - `def place_block(rows: BookRows, account_uid: UUID, start: date, end: date) -> tuple[list[BlockRecord], list[int]]`: returns blocks to add (the new block plus the trimmed remainders of overlapping ones) and row ids to close (the overlapping blocks). Raises `ValueError` if `start > end`.
  - `def entries_outside(content: BookContent) -> list[tuple[int, EntryRecord]]`: index into `content.entries` and the entry, for every entry whose account has blocks and whose date is in none of them, or whose account has no blocks. Holdings is not in content, so it is unaffected.

- [ ] **Step 1: Write the failing tests**

```python
def test_gaps_and_adjacent_blocks(self):                           # Review Focus 2
    bs = [blk("2025-01-01","2025-01-31"), blk("2025-02-01","2025-02-28"), blk("2025-04-01","2025-04-30")]
    self.assertEqual(gaps(bs), [Gap(date(2025,3,1), date(2025,3,31))])
    self.assertEqual(gaps(bs)[0].days, 31)
    self.assertEqual(covered_through(bs), date(2025,4,30))
def test_place_block_splits_middle(self):                           # Review Focus 2
    rows = rows_with_blocks([blk("2025-01-01","2025-12-31")])       # row id 1
    add, close = place_block(rows, UID, date(2025,6,1), date(2025,6,30))
    self.assertEqual(close, [1])
    self.assertEqual(sorted((b.start, b.end) for b in add), [
        (date(2025,1,1), date(2025,5,31)), (date(2025,6,1), date(2025,6,30)), (date(2025,7,1), date(2025,12,31))])
def test_place_block_trims_ends_and_swallows(self): ...  # overlapping start / end / fully covered blocks
def test_place_block_other_accounts_untouched(self): ...
def test_uncovered_ranges_include_behind(self):
    self.assertEqual(uncovered_ranges([blk("2025-01-01","2025-01-31")], date(2025,2,10)),
                     [Gap(date(2025,2,1), date(2025,2,10))])
def test_entries_outside(self): ...  # entry dated 09:30 on a block's end day is inside; a day after is outside
```

- [ ] **Step 2: Run them to verify they fail.** Run `uv run python -m unittest tests.test_coverage -v`.
- [ ] **Step 3: Implement** `coverage.py`.
- [ ] **Step 4: Run** the suite. Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "Add coverage logic: placing blocks, gaps and covered-through dates"`

---

### Task 3: Workbook coverage columns

**Files:**
- Modify:
  - `personal_finance/schemas.py` (`ACCOUNTS_SCHEMA`: `covered_from` and `covered_to` required dates)
  - `personal_finance/data.py` (`read_accounts_table` parses both columns day-first via `parse_dates` and checks `covered_from <= covered_to`)
  - `personal_finance/books/seed.py` (one `BlockRecord` per account; entries inside the block; `closed_date <= covered_to`)
  - `data/demo_data.xlsx`
  - `tests/book_fixtures.py`, and any test building `Accounts` sheets
- Test: `tests/test_seed.py`, `tests/test_validation.py`, `tests/test_books_api.py`

**Interfaces:**
- Consumes: `BlockRecord` (Task 1).
- Produces:
  - `content_from_workbook` returns `content.blocks` with one non-assumed block per account.
  - Hand-kept investment accounts created from `Holdings` (`<Account> - Stocks` / `Investments`) get a block from their first to their last trade date. *(Plan ruling: the workbook has no coverage row for an account the seed creates.)*
- Validation messages, using the existing `WorkbookValidationError` style:
  - missing columns go through Pandera ("missing required column(s) 'Covered from', 'Covered to'");
  - `f"Sheet 'Accounts' has 'Covered from' after 'Covered to' in Excel row(s) {rows}."`;
  - `f"Sheet '{account_id}' has balance entries outside the account's coverage ({from:%d/%m/%Y} to {to:%d/%m/%Y}) in Excel row(s) {rows}."`;
  - `f"Sheet 'Accounts' has a 'Closed date' after 'Covered to' in Excel row(s) {rows}."`
- The demo workbook gets `Covered from` = each account's first entry date and `Covered to` = its last entry date, written with a throwaway script (not committed).

- [ ] **Step 1: Write the failing tests:**
  - `test_blocks_from_coverage_columns`;
  - `test_entry_outside_coverage_is_rejected` (Review Focus 3: API 422 naming the sheet and Excel row, and the Book count unchanged);
  - `test_covered_from_after_covered_to`;
  - `test_closed_after_covered_to`;
  - `test_missing_coverage_columns`;
  - `test_seed_created_stock_accounts_get_trade_span_block`.
- [ ] **Step 2: Run them to verify they fail.**
- [ ] **Step 3: Implement.** Update every test fixture's `Accounts` sheet with coverage columns spanning its entries, and the demo workbook.
- [ ] **Step 4: Run** the full suite. Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "Read account coverage from the workbook"`

---

### Task 4: Coverage in edits and the edit API

**Files:**
- Modify:
  - `personal_finance/books/edit_entries.py`, `edit_accounts.py`
  - `editing.py` (`preview` includes blocks)
  - `personal_finance/api/edit_models.py`, `edit_routes.py`
- Create: `personal_finance/books/edit_coverage.py`
- Test: `tests/test_edit_entries.py`, `tests/test_edit_accounts.py`, `tests/test_edit_api.py`

**Interfaces:**
- Consumes: Tasks 1–2.
- Produces:
  - **`set_entries(rows, account_uid, items, new_tickers, covered_from: date | None = None, covered_to: date | None = None) -> Change`**:
    - Let `T` = the account's covered-through date.
    - If any resulting entry is dated after `T` (or the account has no blocks), a block is added via `place_block`.
      - Its start is `T + 1`; for an account with no blocks it is `covered_from`, defaulting to the earliest entry.
      - Its end is `covered_to`, defaulting to the latest entry date. It must be ≥ the latest entry date.
    - Then every resulting entry must be inside a block. An entry dated before the first covered date gets `("body","entries",i,"date")` "Before this account's coverage starts (DD/MM/YYYY). Declare coverage first."
    - A `covered_to` earlier than the latest new entry gets `("body","covered_to")` "Covered to can't be before the latest entry (DD/MM/YYYY)."
    - The summary gains `", covered to {end:%d %b %Y} (+1 block)"` when a block is added.
    - A batch whose only change is a `covered_to` later than `T` (no entry changes) adds the block and is not "Nothing to save.".
  - **`declare_coverage(rows, account_uid, start: date, end: date, confirm: bool) -> Change`** in `edit_coverage.py`:
    - Kind `coverage`.
    - It places the block and closes the account's entries dated within `[start, end]`.
    - When it would close entries or trim blocks and `confirm` is false, it raises `NeedsConfirmation`: `f"{account_id}: {start:%d/%m/%Y} to {end:%d/%m/%Y} is already covered (added {vintages}). Declaring it replaces {n} entries."`
    - The summary is `f"Declared coverage for {account_id}: {start:%d %b %Y} to {end:%d %b %Y}"`, plus `f", {n} entries removed"` when n > 0.
    - `start > end` gets `("body","end")` "End must be on or after start.".
  - **`delete_account`** also closes the account's blocks.
  - **`edit_account`:** a `closed_date` after the account's covered-through date gets `("body","closed_date")` "Closed date can't be after the account's coverage (DD/MM/YYYY)."
  - **API:**
    - `PUT .../entries` body gains `covered_from: date | None` and `covered_to: date | None`.
    - `GET .../entries` returns `blocks: [{start, end, assumed, update, vintage}]` and `covered_through`.
    - `GET /accounts` items gain `covered_through: date | None`, `gaps: int` and `gap_days: int`.
    - New `POST /api/books/{id}/accounts/{uid}/coverage` `{base_update, start, end, confirm}` returns 201 `UpdateInfo`; a `NeedsConfirmation` gives 409.
    - All writes go through `_save` (stale check, preview with blocks, `build_version` safety net, `apply_update`).

- [ ] **Step 1: Write the failing tests**

```python
def test_new_entries_extend_coverage(self):
    change = set_entries(rows, uid_a, items + [EntryInput(None, datetime(2025,4,15), 140.0, None, None)], {})
    (b,) = change.add.blocks
    self.assertEqual((b.start, b.end), (date(2025,4,1), date(2025,4,15)))   # covered through 2025-03-31 before
    self.assertTrue(change.summary.endswith(", covered to 15 Apr 2025 (+1 block)"))
def test_covered_to_extends_without_entries(self): ...       # only covered_to later -> one block, not Nothing to save
def test_entry_before_coverage_and_bad_covered_to(self):     # Review Focus 4
    # entry 2024-12-31 -> ("body","entries",0,"date"); covered_to 2025-04-10 with a 2025-04-15 entry -> ("body","covered_to")
def test_corrections_inside_coverage_add_no_block(self): ...
def test_declare_coverage_needs_confirmation_then_replaces(self):
    with self.assertRaises(NeedsConfirmation): declare_coverage(rows, uid_a, date(2025,2,1), date(2025,2,28), False)
    change = declare_coverage(rows, uid_a, date(2025,2,1), date(2025,2,28), True)
    self.assertEqual(len(change.close.entries), 1)        # the 2025-02-01 entry
    self.assertEqual(change.summary, "Declared coverage for Bank A: 01 Feb 2025 to 28 Feb 2025, 1 entries removed")
def test_declare_coverage_for_a_gap_needs_no_confirmation(self): ...
def test_delete_account_closes_blocks(self): ...
def test_closed_date_after_coverage(self): ...
# API: declare 409 then confirm 201; entries GET shapes; accounts list covered_through/gaps; stale 409 still first
```

- [ ] **Step 2: Run them to verify they fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the full suite. Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "Extend and declare coverage when editing a Book"`

---

### Task 5: Coverage in versions, stats, charts and the dashboard API

**Files:**
- Modify:
  - `personal_finance/books/version.py`
  - `personal_finance/account_stats.py`
  - `personal_finance/figures/account_line.py`
  - `personal_finance/api/routes.py`, `models.py`
- Create: `personal_finance/figures/coverage.py`, `tests/test_coverage_figures.py`
- Test: `tests/test_account_stats.py`, `tests/test_books_api.py`

**Interfaces:**
- Produces:
  - **`LoadedVersion` gains `coverage: dict[str, list[BlockRecord]]`**: account id → its blocks, for every account in the content, including accounts left out of the dashboard because they have no entries.
  - **`account_stats(...)`:**
    - Drop `never_stale`, the `days_since_update`/`stale` fields and `STALE_AFTER_DAYS`.
    - Add `covered_through: date | None`, `gaps: int`, `gap_days: int`, `assumed: bool` (any assumed block), and `flag: Literal["gaps", "behind", "gaps_behind"] | None`. The flag is for active, non-Holdings accounts: "behind" when `covered_through < version end date`. The function takes `coverage: dict[str, list[BlockRecord]]`.
    - `AccountsTable` drops `stale_after_days`.
  - **`GET /books/{id}/versions/{n}/coverage`** returns `{end_date, accounts: [{id, uid, covered_from, covered_through, assumed, blocks: [{start, end, update, vintage, assumed}], gaps: [{start, end, days}]}]}` in account order.
  - **`charts/account-coverage?account=`:**
    - A Plotly horizontal timeline for one account: one bar segment per block (`base` = start, length in days).
    - Colours are interpolated on the `SEQUENTIAL` scale by vintage, oldest lightest. Assumed blocks use the same colour with a `/` pattern.
    - Gaps use `NEGATIVE` and "behind" uses the `OTHER` grey.
    - Hover text shows the dates and the vintage (`added DD/MM/YYYY`, or `assumed`).
    - The figure has `meta="sequential"`, so the frontend themes it like the heatmaps.
  - **`charts/coverage`:** the same encoding with one row per account (the Coverage page strip).
  - **`charts/account-line`:** adds `layout.shapes`, grey `rect`s at 0.12 opacity spanning the y-axis, for `uncovered_ranges(blocks, end_date)`. For `account=total` it uses the union over active accounts.
  - **`GET .../summary`** gains `accounts_with_gaps: int` and `accounts_behind: int`.

- [ ] **Step 1: Write the failing tests:**
  - `test_stats_flags` (gaps / behind / both / none);
  - `test_coverage_endpoint_shape`, including an account without entries;
  - `test_account_coverage_figure_segments_and_colours` (oldest block lightest; gap bar uses NEGATIVE; assumed has the pattern);
  - `test_account_line_shades_uncovered` (one shape per uncovered range);
  - `test_summary_coverage_counts`.
- [ ] **Step 2: Run them to verify they fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the full suite. Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "Show coverage in versions, account stats and charts"`

---

### Task 6: Side menu shell

**Files:**
- Modify: `web/src/app/app.{html,ts,scss}`, `web/src/app/app.routes.ts`, `web/src/app/app.spec.ts`
- Create: `web/src/app/pages/coverage/coverage.page.ts` (heading-only placeholder for Task 7), route `books/:bookId/coverage` with the version guards (like `overview`)

**Interfaces:**
- Produces:
  - **Layout:** a `mat-sidenav-container`. The sidenav is `mode="side"` and opened on wide screens, and `mode="over"` and closed when `BreakpointObserver` matches `(max-width: 899px)`.
  - **Toolbar:** a menu button (`aria-label="Open navigation"`) shown only in over mode. It keeps the app name, the version picker and the theme toggle.
  - **Nav tree** (a `mat-nav-list`), with labels exactly:
    - `Books`
    - the Book name as a heading, then the groups:
      - `Dashboard`: `Overview`, `Accounts`, `Investments` (only if `meta()?.has_holdings`), `Transactions`
      - `Coverage`
      - `History`
      - `Manage` (only when `canManage()`): `Accounts`, `Tickers`
  - **Groups** are expandable (a button with `aria-expanded`); the group holding the active route starts expanded.
  - **Links** use `routerLinkActive` (class `active`, `aria-current="page"`) and `queryParamsHandling="preserve"`, except Manage links, which drop `v`.
  - **In over mode,** choosing a page closes the sidenav.
  - **Removed:** the `mat-tab-nav-bar`, the Manage `mat-menu` and the `tabs` array.

- [ ] **Step 1: Write the failing specs (`app.spec.ts`):**
  - the tree labels and hierarchy;
  - Investments hidden without holdings;
  - Manage hidden on a past version;
  - the active link has `aria-current="page"` and its group is expanded;
  - links keep `?v=`;
  - narrow screen (Review Focus 5): the menu button opens the sidenav, and clicking a link closes it.

  Mock `BreakpointObserver` to choose wide or narrow.
- [ ] **Step 2: Run** the web tests. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the web tests and the build. Expected: PASS, no new warnings, and no budget increase (say so if exceeded).
- [ ] **Step 5: Commit** — `git commit -m "Replace the tabs with a hierarchical side menu"`

---

### Task 7: Coverage views in the dashboard

**Files:**
- Modify:
  - `web/src/app/pages/coverage/coverage.page.*` (replace the placeholder)
  - `web/src/app/pages/overview/overview.page.*`
  - `web/src/app/pages/accounts/accounts-table.component.ts`, `accounts.page.*`
  - `web/src/app/core/models.ts`
- Test: specs next to each

**Interfaces:**
- Consumes: the Task 5 endpoints (`coverage`, `charts/coverage`, `charts/account-coverage`, `summary` coverage counts, the `accounts` fields).
- Produces:
  - **Coverage page:**
    - A chart card `Coverage` with `charts/coverage`.
    - Below it, a table with columns Account, Covered from, Covered to, Gaps (each as "DD/MM/YYYY – DD/MM/YYYY (N days)"), and Assumed (yes/no).
    - A one-line explanation: `Gaps are periods with no data between an account's first and last covered dates.`
  - **Overview:** one line above the charts.
    - When `accounts_with_gaps + accounts_behind > 0`: `"{n} account(s) have gaps, {m} are behind"`, omitting zero parts, linking to the Coverage page.
    - Otherwise: `"All accounts are fully covered"`.
  - **Accounts table:** the "Last updated" column is replaced by **Covered to** (date) and **Gaps** (`N (D days)`). A warning icon and text show the flag: `Has gaps`, `Behind`, or `Has gaps · Behind`.
  - **Account detail panel:** adds a chart card `Coverage` with `charts/account-coverage?account=` (not for Holdings).
  - **TypeScript models** follow the Task 5 shapes; `stale`, `days_since_update` and `stale_after_days` are removed.

- [ ] **Step 1: Write the failing specs:**
  - Coverage page table rows and gap text;
  - Overview line variants;
  - Accounts table columns and flag text;
  - the detail panel requests `charts/account-coverage` for a real account but not Holdings.
- [ ] **Step 2: Run** the specs. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the specs and the build. Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "Show coverage on the dashboard"`

---

### Task 8: Coverage in the editors

**Files:**
- Modify:
  - `web/src/app/pages/entries-editor/entries-editor.page.*`
  - `web/src/app/pages/manage-accounts/manage-accounts.page.*`
  - `web/src/app/core/{models,api.service}.ts`
- Create: `web/src/app/pages/manage-accounts/declare-coverage.dialog.ts`

**Interfaces:**
- Consumes: the Task 4 API (`covered_from` and `covered_to` on PUT entries; blocks and `covered_through` on GET entries; the accounts list coverage fields; `POST .../coverage`).
- Produces:
  - **Entries editor:**
    - A coverage line above the grid: `Covered {from} – {through} · {n} block(s)`, plus `· {g} gap(s)` when there are gaps.
    - A **Covered to** date input. It defaults to empty, meaning "up to the latest entry", and is sent as `covered_to` when set.
    - A **Covered from** date input, shown only when the account has no blocks.
    - Both count as unsaved changes when set.
    - 422s on `["body","covered_to"]` and `["body","covered_from"]` show under the inputs.
    - Dates are sent via a date-only ISO string (`YYYY-MM-DD`).
  - **`ApiService.declareCoverage(id, uid, base, start, end, confirm)`.**
  - **Manage accounts:**
    - Columns **Covered to** and **Gaps**.
    - A `Declare coverage` row action opens a dialog with Start and End (date-only) and `disableClose`.
    - A 409 that isn't the stale message shows the server message in a ConfirmDialog (`Replace`), then resends with `confirm=true`.
    - After success: `afterSave`, then reload.

- [ ] **Step 1: Write the failing specs:**
  - the editor coverage line;
  - `covered_to` sent in the PUT body;
  - the Covered from input only when there are no blocks;
  - the field error under Covered to;
  - Declare coverage: the 409 leads to a confirm, then `confirm=true`, then a reload;
  - the accounts list columns.
- [ ] **Step 2: Run** the specs. Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the specs and the build. Expected: PASS.
- [ ] **Step 5: Commit** — `git commit -m "Declare and extend coverage from the editors"`

---

### Task 9: Docs and end-to-end check

**Files:**
- Modify: `README.md` (the workbook format's `Covered from`/`Covered to`; coverage, gaps and blocks; the side menu), `CLAUDE.md` (blocks table and migration, `coverage.py`, coverage in versions, stats and charts, the edit and coverage API, the sidenav shell; remove stale-flag text)

- [ ] **Step 1: Update** `README.md` and `CLAUDE.md` to match Tasks 1–8. Verify every claim in the code.
- [ ] **Step 2: Run** `uv run python -m unittest discover tests` and `cd web && fnm exec --using=24 -- npx.cmd ng test --watch=false`. Expected: all PASS.
- [ ] **Step 3: End-to-end check** (fictional data, test database or a throwaway Book):
  - create a Book from the demo workbook, which gives blocks;
  - add entries past the coverage (a block is added);
  - declare a quiet period that leaves a gap, then fill it;
  - undo;
  - check the coverage endpoint and charts at each step;
  - browser check of the side menu and the Coverage page, if the browser extension is available.
- [ ] **Step 4: Run** the personal-terms grep (expected: no output), then commit — `git commit -m "Document coverage blocks and the side menu"`
