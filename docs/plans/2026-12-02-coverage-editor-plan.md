# Coverage editor Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the read-only Plotly coverage chart with an Angular SVG timeline whose blocks can be selected and removed (with every later block of the same account and their entries), backed by a new "remove coverage from date X" edit.

**Architecture:** A pure edit `remove_coverage` in `books/edit_coverage.py` behind `POST accounts/{uid}/coverage/remove`, saved through the existing `_save` (stale check, preview build, one undoable update). On the frontend, pure scale/tick/cascade helpers in `shared/coverage-timeline.ts`, a standalone `app-coverage-timeline` component that draws from `GET coverage` data, used selectable on the Coverage page and read-only in the Accounts detail panel. The Plotly coverage figures and their endpoints are then deleted.

**Tech Stack:** Python 3.13, FastAPI, unittest, Postgres (tests); Angular 22 (standalone, signals, zoneless), Angular Material 3, Vitest.

**Spec:** `docs/specs/2026-12-02-coverage-editor-design.md`

## Global Constraints

- Work on a new branch `coverage-editor` from `main` (Task 1 creates it). Commit the spec with Task 1.
- Fictional names only in code, tests and docs (the repo is generic).
- Removal is by whole blocks: the cut is always at the start of one of the account's open blocks.
- Removal always needs confirmation (409 `NeedsConfirmation` without `confirm`), even with no entries.
- Change kind is `"coverage"`.
- Removal is offered only on the latest version (`BookService.isLatest()`); past versions are read-only.
- Dates shown to the user are day-first (`formatDmy`, `dd/mm/yyyy`).
- Buttons use the unified Material API (`matButton="outlined"` etc.); shared layout classes from `styles.scss` are not redefined.
- Colours come from `chart-theme.ts` (`sequentialColor`, `vintageRanks`, `VINTAGE_FLOOR`, `coverageStatusColors`); no new hues.
- Python tests: `uv run python -m unittest ...` from the repo root with Postgres up (`docker compose up -d`). Angular tests: `cd web && fnm exec --using=24 -- npx.cmd ng test --watch=false`.

## Review Focus

1. **Stale click.** The page's blocks are older than the Book (another tab removed or declared coverage): `start` is no longer a block start → 422 whose message shows in the selection panel, not a silent failure. (Task 2 API test, Task 5 page test.)
2. **Entries with a time of day on the start date** (e.g. 01/02/2025 09:30 when removing from 01/02/2025) are removed: compare `entry.date.date() >= start`. (Task 1 test.)
3. **Removing all coverage of the Book's only account with entries**: 201, and the new latest version is not buildable (meta 409), which `BookService.afterSave` already tolerates. (Task 2 API test.)
4. **A one-day block on a long timeline** stays visible and clickable: rects are at least `MIN_BLOCK_PX` (3) wide. (Task 3 helper test.)
5. **Selection after a reload**: after a save the selected block no longer exists; the page clears the selection, and the component ignores a `selected` value that matches no block. (Task 4 and Task 5 tests.)

---

### Task 1: `remove_coverage` edit (pure)

**Files:**
- Modify: `personal_finance/books/edit_coverage.py`
- Test: `tests/test_edit_accounts.py` (class `TestCoverageEdits`)
- Add (commit): `docs/specs/2026-12-02-coverage-editor-design.md`, this plan

**Interfaces:**
- Produces: `remove_coverage(rows: BookRows, account_uid: UUID, start: date, confirm: bool) -> Change` and `blocks_text(n: int) -> str` ("1 block" / "N blocks") in `books/edit_coverage.py`.

- [ ] **Step 1: Branch**

```bash
git checkout -b coverage-editor main
```

- [ ] **Step 2: Write the failing tests** in `TestCoverageEdits`. Build multi-block rows with a helper in the class:

```python
def _three_blocks(self, closed=None):
    """Bank A covered Jan, Feb and Mar 2025 as three blocks; entries 01/01, 01/02 09:30, 01/03."""
    a = replace(self.content.accounts[0], closed_date=closed, status="Closed" if closed else "Active")
    uid = a.account_uid
    entries = [replace(e, date=e.date.replace(hour=9, minute=30)) if e.date.month == 2 else e
               for e in self.content.entries]
    blocks = [BlockRecord(uid, date(2025, 1, 1), date(2025, 1, 31)),
              BlockRecord(uid, date(2025, 2, 1), date(2025, 2, 28)),
              BlockRecord(uid, date(2025, 3, 1), date(2025, 3, 31))]
    return rows_of(replace(self.content, accounts=[a], entries=entries, blocks=blocks))
```

Tests (import `remove_coverage` inside each, as the class does):

```python
def test_remove_coverage_needs_confirmation_with_counts(self):
    rows = self._three_blocks()
    with self.assertRaises(NeedsConfirmation) as ctx:
        remove_coverage(rows, self.uid_a, date(2025, 2, 1), False)
    self.assertEqual(ctx.exception.message,
        "Bank A: removing coverage from 01/02/2025 removes 2 blocks (01/02/2025 to 31/03/2025) and 2 entries.")

def test_remove_coverage_closes_later_blocks_and_entries_from_start(self):
    rows = self._three_blocks()
    change = remove_coverage(rows, self.uid_a, date(2025, 2, 1), True)
    self.assertEqual(change.kind, "coverage")
    self.assertEqual(change.summary, "Removed coverage for Bank A from 01 Feb 2025: 2 blocks, 2 entries removed")
    kept = preview(rows, change)
    self.assertEqual([(b.start, b.end) for b in kept.blocks], [(date(2025, 1, 1), date(2025, 1, 31))])
    self.assertEqual([e.date.date() for e in kept.entries], [date(2025, 1, 1)])  # 01/02 09:30 went too

def test_remove_coverage_from_a_block_after_a_gap_keeps_earlier_blocks(self):
    # blocks Jan and Mar (gap Feb, entries only 01/01 and 01/03); remove from 01/03 keeps Jan only, 1 entry removed

def test_remove_coverage_start_must_be_a_block_start(self):
    with self.assertRaises(EditInvalid) as ctx:
        remove_coverage(self._three_blocks(), self.uid_a, date(2025, 2, 2), True)
    self.assertEqual(ctx.exception.problems,
        [(("body", "start"), "No coverage block of Bank A starts on 02/02/2025.")])
    # unknown account → EditInvalid with ("path", "account_uid")

def test_remove_all_coverage_says_the_account_leaves_the_dashboard(self):
    # start 01/01/2025, confirm False → message ends with
    # " This removes all of Bank A's coverage, so it will no longer appear on the dashboard."
    # confirm True → preview has no blocks and no entries for Bank A; the account row stays

def test_remove_coverage_reopens_a_closed_account(self):
    rows = self._three_blocks(closed=date(2025, 3, 20))
    # confirm False → message ends with " It also reopens the account, closed on 20/03/2025."
    change = remove_coverage(rows, self.uid_a, date(2025, 3, 1), True)
    self.assertTrue(change.summary.endswith(", account reopened"))
    (acc,) = preview(rows, change).accounts
    self.assertEqual((acc.closed_date, acc.status, acc.position), (None, "Active", rows.accounts[0][1].position))
    # closed 15/01/2025 and removing from 01/02 → account untouched (no account rows closed)
```

Add `from personal_finance.books.content import BlockRecord` to the file's imports if not already imported at module level.

- [ ] **Step 3: Run to verify they fail**

Run: `uv run python -m unittest tests.test_edit_accounts.TestCoverageEdits -v`
Expected: the new tests FAIL with `ImportError: cannot import name 'remove_coverage'`.

- [ ] **Step 4: Implement `remove_coverage` and `blocks_text`** in `books/edit_coverage.py`.

- Account via `_account`. Open blocks of the account from `rows.blocks`; if none has `b.start == start` → `EditInvalid([(("body", "start"), f"No coverage block of {id} starts on {start:%d/%m/%Y}.")])`.
- Close: block ids with `b.start >= start` for that account; entry ids with `e.date.date() >= start` for that account.
- `through` = max end of the closed blocks. `all_gone` = no open block of the account starts before `start`. `reopen` = `account.closed_date is not None and account.closed_date >= start`.
- Message (exact): `f"{id}: removing coverage from {start:%d/%m/%Y} removes {blocks_text(n)} ({start:%d/%m/%Y} to {through:%d/%m/%Y}) and {entries_text(m)}."`, then `" This removes all of {id}'s coverage, so it will no longer appear on the dashboard."` when `all_gone`, then `" It also reopens the account, closed on {closed:%d/%m/%Y}."` when `reopen`. Raised as `NeedsConfirmation` unless `confirm`.
- Summary: `f"Removed coverage for {id} from {start:%d %b %Y}: {blocks_text(n)}, {entries_text(m)} removed"` + `", account reopened"` when `reopen`.
- When `reopen`: close the account's row id and add `replace(account, closed_date=None, status="Active")` in `BookContent([reopened], [], {}, [])`; otherwise add `BookContent([], [], {}, [])`. `Closures(entries=..., blocks=..., accounts=[row_id] or [])`.

- [ ] **Step 5: Run to verify they pass**

Run: `uv run python -m unittest tests.test_edit_accounts -v`
Expected: all PASS.

- [ ] **Step 6: Commit**

```bash
git add personal_finance/books/edit_coverage.py tests/test_edit_accounts.py docs/specs/2026-12-02-coverage-editor-design.md docs/plans/2026-12-02-coverage-editor-plan.md
git commit -m "Coverage: remove an account's coverage from a block onwards"
```

---

### Task 2: `POST accounts/{uid}/coverage/remove`

**Files:**
- Modify: `personal_finance/api/edit_models.py` (new body), `personal_finance/api/edit_routes.py`
- Test: `tests/test_edit_api.py`

**Interfaces:**
- Consumes: `remove_coverage` (Task 1).
- Produces: `POST /api/books/{book}/accounts/{uid}/coverage/remove`, body `RemoveCoverageBody {base_update: int | None, start: date, confirm: bool = False}` → 201 `UpdateInfo`; 409 `{detail: str}` (stale or needs confirmation); 422 `{detail: [{loc, msg}]}`.

- [ ] **Step 1: Write the failing tests** in `EditApiTests` (use `book_with_entries`: entries 31/01 and 28/02/2025; declare a second block first so there are two):

```python
def test_remove_coverage_409_then_confirm_then_undo(self):
    book, uid = self.book_with_entries()
    url = f"/api/books/{book}/accounts/{uid}/coverage"
    self.assertEqual(self.client.post(url, json={"base_update": 2, "start": "2025-03-01", "end": "2025-03-31"}).status_code, 201)
    blocks = self.client.get(f"/api/books/{book}/accounts/{uid}/entries").json()["blocks"]
    first, second = blocks[0]["start"], blocks[1]["start"]
    r = self.client.post(url + "/remove", json={"base_update": 3, "start": second})
    self.assertEqual(r.status_code, 409, r.text)
    self.assertIn("removing coverage from", r.json()["detail"])
    r = self.client.post(url + "/remove", json={"base_update": 3, "start": second, "confirm": True})
    self.assertEqual((r.status_code, r.json()["kind"]), (201, "coverage"), r.text)
    after = self.client.get(f"/api/books/{book}/accounts/{uid}/entries").json()
    self.assertEqual([b["start"] for b in after["blocks"]], [first])
    self.assertTrue(self.client.post(f"/api/books/{book}/updates/4/undo").json()["undone"])
    restored = self.client.get(f"/api/books/{book}/accounts/{uid}/entries").json()
    self.assertEqual(restored["blocks"], blocks)

def test_remove_coverage_bad_start_is_422_and_stale_is_409(self):
    # start not a block start → 422, detail[0]["loc"] == ["body", "start"]
    # base_update 1 → (409, STALE)

def test_remove_all_coverage_of_the_only_account(self):
    # remove from the first block's start with confirm → 201;
    # GET /api/books/{book}/versions/{seq}/meta → 409 (no account has entries)
```

- [ ] **Step 2: Run to verify they fail**

Run: `uv run python -m unittest tests.test_edit_api -v`
Expected: new tests FAIL with 404/405 on `/coverage/remove`.

- [ ] **Step 3: Add `RemoveCoverageBody` and the route** `post_remove_coverage(request, book_id, account_uid, body) -> UpdateInfo`, `status_code=201`, calling `_save(request, book_id, body.base_update, lambda rows: remove_coverage(rows, account_uid, body.start, body.confirm))`, next to `post_confirm_coverage`.

- [ ] **Step 4: Run to verify they pass**

Run: `uv run python -m unittest tests.test_edit_api -v`
Expected: all PASS.

- [ ] **Step 5: Commit**

```bash
git add personal_finance/api/edit_models.py personal_finance/api/edit_routes.py tests/test_edit_api.py
git commit -m "API: remove coverage from a block onwards"
```

---

### Task 3: Timeline helpers (pure TypeScript)

**Files:**
- Create: `web/src/app/shared/coverage-timeline.ts`
- Test: `web/src/app/shared/coverage-timeline.spec.ts`

**Interfaces:**
- Produces (all exported from `shared/coverage-timeline.ts`):
  - `DAY_MS = 86_400_000`, `MIN_BLOCK_PX = 3`, `MIN_TICK_GAP_PX = 60`
  - `dayMs(iso: string): number` — UTC midnight of a `yyyy-mm-dd` date.
  - `interface TimeScale { startMs: number; endMs: number; width: number }` and `xAt(scale: TimeScale, ms: number): number`.
  - `spanX(scale: TimeScale, start: string, end: string): { x: number; width: number }` — from start's midnight to the day after `end`, width at least `MIN_BLOCK_PX`.
  - `timeTicks(scale: TimeScale): { ms: number; label: string }[]` — the finest of month, quarter (Jan/Apr/Jul/Oct), year starts inside the range whose average spacing is ≥ `MIN_TICK_GAP_PX`; labels `'Mar 2025'` for month/quarter, `'2025'` for year (English month abbreviations, UTC).
  - `vintageRankMap(accounts: AccountCoverage[]): Map<string | null, number>` — distinct known vintages sorted, ranked with `vintageRanks`; `null` → `VINTAGE_FLOOR`.
  - `cascade(account: AccountCoverage, start: string): CoverageBlock[]` — the account's blocks with `block.start >= start`, sorted by start.

- [ ] **Step 1: Write the failing tests**

```ts
it('maps days onto the width', () => {
  const s = { startMs: dayMs('2025-01-01'), endMs: dayMs('2025-01-11'), width: 100 };
  expect(spanX(s, '2025-01-01', '2025-01-05')).toEqual({ x: 0, width: 50 });
});
it('keeps a one-day block at least MIN_BLOCK_PX wide', () => {
  const s = { startMs: dayMs('2015-01-01'), endMs: dayMs('2025-01-01'), width: 300 };
  expect(spanX(s, '2020-06-01', '2020-06-01').width).toBe(MIN_BLOCK_PX);
});
it('uses month ticks on a short range and year ticks on a long one', () => {
  // 2025-01-01..2025-04-01 at 600 px → labels ['Jan 2025','Feb 2025','Mar 2025','Apr 2025']
  // 2015-01-01..2025-01-01 at 600 px → every label matches /^\d{4}$/
});
it('ranks vintages oldest to newest, unknown at the floor', () => {
  // vintages '2025-02-01', '2025-03-01', null → 0.35, 1, null → 0.35
});
it('cascades from a block to the account\'s later blocks', () => {
  // TABLE-like account with blocks Jan, Feb, Mar → cascade(a, Feb.start) is [Feb, Mar]
});
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd web && fnm exec --using=24 -- npx.cmd ng test --watch=false`
Expected: FAIL, module `./coverage-timeline` not found.

- [ ] **Step 3: Implement the helpers** listed under Interfaces.

- [ ] **Step 4: Run to verify they pass** (same command). Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add web/src/app/shared/coverage-timeline.ts web/src/app/shared/coverage-timeline.spec.ts
git commit -m "Coverage timeline: scale, ticks, ranks and cascade helpers"
```

---

### Task 4: `app-coverage-timeline` component

**Files:**
- Create: `web/src/app/shared/coverage-timeline.component.ts`
- Test: `web/src/app/shared/coverage-timeline.component.spec.ts`

**Interfaces:**
- Consumes: Task 3 helpers; `ThemeService.mode()`; `sequentialColor`, `coverageStatusColors` from `chart-theme.ts`; `formatDmy`.
- Produces: `CoverageTimelineComponent`, selector `app-coverage-timeline`, and `export interface CoverageSelection { accountUid: string; start: string }`.
  - Inputs: `accounts = input.required<AccountCoverage[]>()`, `endDate = input.required<string>()`, `selectable = input(false)`.
  - Model: `selected = model<CoverageSelection | null>(null)`.
  - DOM contract (used by tests and pages): each block is `<rect class="block">` with `data-account` (uid) and `data-start`; classes `selected`, `in-cascade`, `dimmed`, `assumed`; gaps `rect.gap`, behind `rect.behind`; when `selectable`, blocks have `role="button"`, `tabindex="0"` and an `aria-label` like `"Bank A, 01/01/2025 to 31/01/2025, added 01/02/2025"` (or `", assumed"`).

- [ ] **Step 1: Write the failing tests** (TestBed, the `TABLE` fixture shape from `coverage.page.spec.ts`, with a third block for Bank A):

```ts
it('draws one row per account and one rect per block', ...)       // 2 labels; rect.block count = 3; rect.gap count = 1
it('colours blocks by vintage rank', ...)                          // fill of newest block === sequentialColor(1, mode)
it('selects a block on click and marks the cascade', ...)          // click 2nd block → selected() = {accountUid:'u1', start}; 2nd and 3rd have in-cascade, 1st has dimmed
it('previews the cascade on hover without selecting', ...)         // mouseenter 2nd → in-cascade on 2nd/3rd; selected() stays null
it('selects with Enter and clears with Escape', ...)               // keydown Enter on block → selected; keydown Escape → null
it('clicking the selected block again clears it', ...)
it('ignores a selection that matches no block', ...)               // set selected {u1,'1999-01-01'} → no rect has in-cascade or dimmed
it('is not interactive when not selectable', ...)                  // no role="button", click does not change selected()
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd web && fnm exec --using=24 -- npx.cmd ng test --watch=false`
Expected: FAIL, component not found.

- [ ] **Step 3: Implement the component.**

- Layout: a left label column (HTML, fixed ~160 px, ellipsis, `title` with the full id) and an SVG plot area; row height 40 px, bar height 24 px; an x-axis row with `timeTicks` labels and light grid lines (`--mat-sys-outline-variant`).
- Width from a `ResizeObserver` on the plot area, guarded with `typeof ResizeObserver !== 'undefined'`; fall back to 800 px when the measured width is 0 (tests).
- Scale: `startMs` = earliest block start over all accounts (or `endDate` when there are none), `endMs` = day after `endDate`.
- Blocks filled with `sequentialColor(vintageRankMap(accounts).get(vintage), mode)`, outlined with `--mat-sys-surface`; assumed blocks get an SVG `<pattern>` hatch overlay (same 45° stripes as the legend). Gaps and the behind stretch (`behind` true: `covered_through + 1 day` to `endDate`) use `coverageStatusColors(mode)`.
- Highlight: `active` = `selected()` if it matches a block, else the hovered/focused block. With an `active` block, the account's `cascade(...)` blocks get `in-cascade` (outline `--mat-sys-error`, 2 px), every other block gets `dimmed` (opacity 0.35), and the active block also `selected` when it is the selection.
- Tooltip: a positioned `div` (role `tooltip`) shown on hover and focus with `"01/03/2025 to 31/03/2025 (added 02/04/2025)"` or `"(assumed)"`; plain hover only when not selectable.
- Events only when `selectable()`: click/Enter/Space toggles selection; Escape and a click on empty plot area clear it.

- [ ] **Step 4: Run to verify they pass.** Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add web/src/app/shared/coverage-timeline.component.ts web/src/app/shared/coverage-timeline.component.spec.ts
git commit -m "Coverage timeline component with selectable blocks"
```

---

### Task 5: Coverage page: timeline and Remove

**Files:**
- Modify: `web/src/app/core/api.service.ts`, `web/src/app/pages/coverage/coverage.page.ts`
- Test: `web/src/app/pages/coverage/coverage.page.spec.ts`

**Interfaces:**
- Consumes: `CoverageTimelineComponent`, `CoverageSelection` (Task 4), `cascade` (Task 3), endpoint (Task 2), `ConfirmDialog`, `BookService.isLatest()/book()/afterSave(id)`, `STALE_MESSAGE`, `errorMessage`.
- Produces: `ApiService.removeCoverage(id: string, uid: string, base: number | null, start: string, confirm: boolean): Observable<UpdateInfo>` posting `{base_update, start, confirm}` to `/api/books/${id}/accounts/${uid}/coverage/remove`.

- [ ] **Step 1: Write the failing tests** (extend the spec; set `BookService.book` so `latest_update` = `META.update` for latest, another value for past; stub `MatDialog.open` to return `{ afterClosed: () => of(true) }`):

```ts
it('shows the timeline instead of the Plotly chart', ...)   // no request to charts/coverage; app-coverage-timeline present
it('shows the selection panel with the range to remove', ...)
// select Bank A's block starting 2025-02-10 → panel text contains 'Bank A' and
// 'Removes 10/02/2025 to 01/03/2025 (1 block)' and a 'Remove' button
it('asks the server, confirms the 409 message, then saves with confirm', ...)
// click Remove → expect POST .../coverage/remove {base_update: 2, start: '2025-02-10', confirm: false} → flush 409 {detail: 'msg'}
// dialog opened with message 'msg' → POST again with confirm: true → flush 201 → afterSave called, selection cleared
it('shows a 422 problem in the panel', ...)                 // flush 422 {detail:[{loc:['body','start'],msg:'No coverage block of Bank A starts on 10/02/2025.'}]} → text shown
it('offers no removal on a past version', ...)              // not latest → timeline not selectable; hint 'Go to the latest version to remove coverage.'
```

- [ ] **Step 2: Run to verify they fail**

Run: `cd web && fnm exec --using=24 -- npx.cmd ng test --watch=false`
Expected: the new tests FAIL.

- [ ] **Step 3: Implement.**

- `ApiService.removeCoverage` as in Interfaces.
- Page: drop the `chart` resource, `ChartCardComponent` and `chartHeight`; inside an outlined `mat-card`, `<app-coverage-timeline [accounts]="t.accounts" [endDate]="t.end_date" [selectable]="book.isLatest()" [(selected)]="selected" />`, then the legend, then the table (unchanged).
- `selected = signal<CoverageSelection | null>(null)`; `selection` computed = account + `cascade(...)` blocks (null when the account or block isn't found).
- Panel (when `selection()`): account id, `Removes {dmy(start)} to {dmy(last.end)} ({n} block|blocks)`, `<button matButton="outlined" class="remove">Remove</button>` (error colour via the `mat.button-overrides` token or a scoped class), and the error line (`role="alert"`).
- Remove: `removeCoverage(bookId, uid, latest_update, start, false)`; on 409 whose detail is not `STALE_MESSAGE` open `ConfirmDialog` with `{title: 'Remove coverage?', message: detail, confirmLabel: 'Remove'}`; on confirm repeat with `true`; on 201 `afterSave(bookId)` then `selected.set(null)`; other errors → `errorMessage(error)` in the panel (stale shows `STALE_MESSAGE`).
- Past version: under the timeline, `<p class="hint">Go to the latest version to remove coverage.</p>`.

- [ ] **Step 4: Run to verify they pass.** Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add web/src/app/core/api.service.ts web/src/app/pages/coverage/coverage.page.ts web/src/app/pages/coverage/coverage.page.spec.ts
git commit -m "Coverage page: interactive timeline and removing coverage"
```

---

### Task 6: Accounts detail panel uses the timeline

**Files:**
- Modify: `web/src/app/pages/accounts/accounts.page.ts`, `web/src/app/pages/accounts/accounts.page.html`
- Test: `web/src/app/pages/accounts/accounts.page.spec.ts`

**Interfaces:**
- Consumes: `CoverageTimelineComponent` (Task 4); the page's existing `coverage` resource and `selectedCoverage` computed.

- [ ] **Step 1: Update the failing test**: the account detail panel renders `app-coverage-timeline` with one row and makes no request to `charts/account-coverage` (replace any existing expectation of that request).

- [ ] **Step 2: Run to verify it fails.** Expected: FAIL (the old chart request is made).

- [ ] **Step 3: Implement**: delete `accountCoverage`; in the template replace the coverage `app-chart-card` with an outlined card holding `<app-coverage-timeline [accounts]="accounts" [endDate]="coverage.value()!.end_date" />` inside the existing `@if (selectedCoverage(); as accounts)`, keeping the legend. Not selectable.

- [ ] **Step 4: Run to verify it passes.** Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add web/src/app/pages/accounts
git commit -m "Accounts: coverage timeline in the detail panel"
```

---

### Task 7: Remove the Plotly coverage figures; docs

**Files:**
- Modify: `personal_finance/figures/coverage.py` (keep only `shade_uncovered`, `UNCOVERED_OPACITY`, and what they need), `personal_finance/api/routes.py` (delete `account_coverage_chart`, `coverage_chart`, their import), `web/src/app/shared/chart-theme.ts` (comments that point at the Python `VINTAGE_FLOOR`/`vintage_ranks`), `CLAUDE.md`, `docs/specs/2026-11-28-books-coverage-design.md` (non-goal line: note it is lifted by the 2026-12-02 design)
- Modify/Delete tests: `tests/test_coverage_figures.py` (keep only `test_uncovered_opacity_is_visible_on_dark_surfaces`), any test in `tests/test_api.py` or `tests/test_books_api.py` hitting `charts/coverage` or `charts/account-coverage`; `tests/test_bank_colors.py` if it compares `VINTAGE_FLOOR` across sides

- [ ] **Step 1: Find every user**

Run: `git grep -n -E "charts/(account-)?coverage|plot_(account_)?coverage|vintage_ranks|VINTAGE_FLOOR"`
Expected: only the files listed above (plus `chart-theme.ts`/legend/timeline uses of the TS `VINTAGE_FLOOR`, which stay).

- [ ] **Step 2: Delete the code and tests listed above**, and add one API test: `GET .../charts/coverage` returns 404.

- [ ] **Step 3: Update `CLAUDE.md`**: data flow item 5 (no `charts/coverage`/`charts/account-coverage`; the Coverage page and account panel use `app-coverage-timeline` from `GET coverage`); Coverage section (new `remove_coverage` / `POST accounts/{uid}/coverage/remove` bullet with its rules: whole blocks, later blocks and entries from `start` go, always confirms, reopens a closed account whose closed date is on or after `start`; drop "Shortening or removing coverage other than by undo isn't supported"; vintage ranks now defined only in `chart-theme.ts`); Frontend section (the component and the Coverage page's Remove panel).

- [ ] **Step 4: Run everything**

Run: `uv run python -m unittest discover tests` then `cd web && fnm exec --using=24 -- npx.cmd ng test --watch=false && fnm exec --using=24 -- npm.cmd run build`
Expected: all tests PASS, build succeeds.

- [ ] **Step 5: Commit**

```bash
git add -A
git commit -m "Remove Plotly coverage figures; document the coverage editor"
```

- [ ] **Step 6: Check in the running app** (`uv run personal-finance` on a Book made from `data/demo_data.xlsx`): select a middle block, see the cascade, remove, confirm, see the shorter coverage, undo from History, see it restored; both themes; keyboard only.
