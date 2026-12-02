# Coverage editor: clickable blocks and removing coverage — design

Date: 2026-12-02
Status: draft, for review
Builds on: `docs/specs/2026-11-28-books-coverage-design.md` (Phase 3), which listed
"shortening or removing coverage other than by undo" as a known limitation. This design
lifts it.

## Intent

The Coverage page shows each account's blocks as a timeline, but it is a picture: a
Plotly figure drawn by the server. The user wants it to be a real component where each
block is a thing they can click, select and remove.

Removing never leaves a hole. Removing a block removes it **and every later block of the
same account** (later in time on that account's row, not "added more recently"), so the
account's coverage simply ends earlier. Because a Book never has entries outside
coverage, the entries in the removed period go too. The removal is one update, so undo
brings everything back.

## Goals

1. **A coverage timeline component** (`app-coverage-timeline`), drawn by Angular as SVG
   from the block data the API already returns. Same structure as today: one row per
   account down the side, time across, blocks coloured by vintage, assumed blocks
   hatched, gaps and the "behind" stretch marked.
2. **Blocks are interactive.** Each block can be hovered, focused (keyboard) and
   selected. Pointing at or selecting a block highlights it and every later block of
   that account as "would be removed"; everything else dims.
3. **Remove from here.** With a block selected (latest version only), a panel shows the
   account, the period that would be removed (selected block's start to the account's
   covered-through date) and a **Remove** button. Removing asks for confirmation naming
   the number of blocks and entries, then saves one update.
4. **Server edit.** A new pure edit, "remove an account's coverage from date X onwards",
   closes every block of the account starting on or after X and every entry of the
   account dated on or after X.
5. **One coverage view everywhere.** The account detail panel (Accounts tab) uses the
   same component, read-only, in place of its Plotly coverage chart.

## Non-goals

- Removing a block in the middle while keeping later blocks (that would make a gap; the
  user explicitly wants later blocks to go with it).
- Shortening a block partway (removing from a date inside a block). Removal is by whole
  blocks: the cut is always at a block's start.
- Zoom and pan. The Plotly chart had them; the component shows the whole history. Can
  come later if missed.
- Removing coverage from past versions. Past versions stay read-only, as everywhere else.
- Leading into a re-import after a removal. The user can go to Import afterwards.

## Anti-goals

- Removing data without a warning that says how much goes (blocks and entries).
- A removal that undo can't fully restore.
- A gap created by removal.
- A component that only a mouse can use.

## Approaches

- **A. Keep the Plotly chart and add click events.** Least code, keeps theming, hover
  and zoom, but Plotly isn't built for selection: highlighting the cascade means
  restyling traces by hand, and blocks can't be reached by keyboard. It would stay a
  chart with a click handler.
- **B. A new Angular SVG component (chosen).** Blocks are real focusable elements, the
  cascade preview is natural, and one component serves both the Coverage page and the
  account detail panel. Costs: drawing the date axis ourselves, carrying the vintage
  colours and hatching across both themes, and losing zoom/pan.

The user chose **B** because they want blocks to be things you click and remove, which
Plotly could only approximate.

## Design

### Server

**Edit** `books/edit_coverage.remove_coverage(rows, account_uid, start, confirm) -> Change`
(pure, like `declare_coverage`):

- Unknown account: `EditInvalid` (as `_account`).
- `start` must be the start of one of the account's open blocks, else `EditInvalid`
  `(("body", "start"), "No coverage block starts on dd/mm/yyyy.")`. This keeps removal by
  whole blocks and guards against a stale click.
- Closes: every block of the account with `start >= start` (blocks of an account never
  overlap, since `place_block` trims), and every entry of the account with
  `entry.date.date() >= start`. Trades are entries, so they go too. Tickers stay.
- Without `confirm`: `NeedsConfirmation` with a message such as
  `"<id>: removing coverage from 01/03/2025 removes 3 blocks (01/03/2025 to
  30/06/2025) and 42 entries."` Removal always needs confirmation, even with no entries,
  since coverage is lost.
- Summary: `"Removed coverage for <id> from 01 Mar 2025: 3 blocks, 42 entries removed"`
  (`entries_text`, block singular/plural).
- Kind: `"coverage"` (same as declare/confirm).
- **Closed account (Claude's call):** if the account has a `closed_date` after the
  coverage that remains (or no coverage remains), the change also re-adds the account row without the closed date (close the
  old account row, add the same record with `closed_date=None`), and the confirmation
  says "and reopens the account". Reason: a closed account is covered up to its closed
  date (Phase 3 rule); once that coverage is removed, the closure is no longer backed
  by data. Undo restores the closed date.

**Endpoint** `POST /api/books/{book}/accounts/{uid}/coverage/remove`, body
`{base_update, start, confirm}`, through `_save` like the other coverage endpoints
(201 `UpdateInfo`; 409 for stale `base_update` or `NeedsConfirmation`; 422 for
`EditInvalid`). `_check_coverage` passes by construction.

**Removing all of an account's coverage** (selecting its first block) leaves the account
with no entries, so the dashboard tabs leave it out (existing rule). The Coverage page
keeps it as an empty row (a version's coverage lists every account, with or without
entries), and Manage > Accounts' "Declare coverage" brings it back. If it was the Book's only account with entries, `_save` skips the build
(existing rule) and the Book shows its "no entries yet" state. The confirmation says so:
"This removes all of <id>'s coverage; it will no longer appear on the dashboard."

**Removed:** the Plotly coverage figures, now unused: `charts/coverage`,
`charts/account-coverage`, `plot_coverage`, `plot_account_coverage`, `vintage_ranks`,
`VINTAGE_FLOOR` on the Python side (and their tests). `shade_uncovered` and
`UNCOVERED_OPACITY` stay (balance charts). The vintage rank rule then lives only in
`chart-theme.ts` (`vintageRanks`, `VINTAGE_FLOOR`); update CLAUDE.md, which says it is
defined once per side.

### Frontend

**`shared/coverage-timeline.component.ts`** (`app-coverage-timeline`), standalone,
OnPush, signals.

Inputs:
- `accounts: AccountCoverage[]` (from `GET coverage`; already has `uid`, `blocks` with
  `vintage` and `assumed`, `gaps`, `covered_through`, `behind`).
- `endDate: string` (the version's `end_date`, right edge and end of "behind").
- `selectable: boolean` (default false).

No closed-date input: each account's `behind` flag already accounts for closed accounts
(the "behind" stretch is drawn only when it is true).

Outputs / model:
- `selected: model<{ accountUid: string; start: string } | null>`.

Drawing (SVG, width from a `ResizeObserver` on the host, height `rows * 40 + axis`):
- Left: account labels (fixed column, ellipsis with full name in `title`).
- Time scale: linear from the earliest block start across all rows to `endDate`, whole
  days, a block spanning `start` to `end + 1 day` (as the Plotly bars did).
- Axis: ticks at month, quarter or year starts depending on span and width (pick the
  finest that keeps ticks at least ~60 px apart), labelled `MMM yyyy` / `yyyy`, light
  vertical grid lines.
- Blocks: `rect`s coloured `sequentialColor(rank, mode)` with ranks from
  `vintageRanks` over the distinct vintages across all accounts (unknown vintage =
  `VINTAGE_FLOOR`), as `coverage-legend` does today; assumed blocks get an SVG pattern
  hatch over the colour; outlined with the surface colour.
- Gaps and behind: `coverageStatusColors(mode)`, not interactive.
- Tooltip on hover/focus: "01/03/2025 to 31/03/2025 (added 02/04/2025)" / "(assumed)",
  same text as the old hover. A small positioned div, not the native `title`, so it
  also shows on keyboard focus.
- Theme: reads `ThemeService.mode()`.

Interaction (only when `selectable`):
- Each block is a `role="button"` `tabindex="0"` element with an `aria-label` (account,
  dates, vintage). Click, Enter or Space selects; clicking the selected block again or
  Escape clears; clicking empty space clears.
- Hover/focus on a block (or a selection) previews the cascade: that block and the
  account's later blocks get an error-coloured outline and keep full opacity; every
  other block dims (about 0.35 opacity). A selection overrides the hover preview.
- Not selectable: blocks still show tooltips on hover; no focus stops.

**Coverage page** (`pages/coverage/coverage.page.ts`):
- Replaces `app-chart-card` with the component inside an outlined card, fed by the
  `coverage` resource it already loads (the `charts/coverage` request goes).
- `selectable` when `BookService.isLatest()`.
- Below the timeline, when a block is selected, a selection panel: account id, "Removes
  01/03/2025 to 30/06/2025 (3 blocks)" and a **Remove** button (`matButton="outlined"`,
  error colour). Remove posts without `confirm`; the 409 message opens
  `ConfirmDialogComponent`; confirming posts with `confirm: true`, then
  `BookService.afterSave` reloads the latest version and the selection clears. A stale
  `base_update` or other error shows in the panel.
- On past versions, a hint under the timeline: "Go to the latest version to remove
  coverage." (the read-only banner is already shown).
- The legend and the table stay.

**Accounts page detail panel:** the `charts/account-coverage` chart becomes
`<app-coverage-timeline [accounts]="[thisAccount]" [endDate]="...">`, read-only, fed from
the `coverage` resource (one account picked by id).

**API service:** `removeCoverage(book, uid, {base_update, start, confirm})`.

### Tests

- Python (`tests/`): `remove_coverage` closes the selected and later blocks and the
  entries on or after `start`, leaves earlier ones; refuses a `start` that isn't a
  block start; needs confirmation (message counts); reopens a closed account; removing
  the first block removes everything. Endpoint: 201, 409 without confirm, 409 stale,
  422 bad start; undo restores blocks, entries and the closed date.
- Angular (Vitest): the component renders one row per account and one rect per block;
  ranks/colours match `vintageRanks`; selecting a block emits it and marks the later
  blocks; keyboard select/clear; not selectable when `selectable` is false. Coverage
  page: Remove flow (409 then confirm then afterSave), hidden on past versions.

## Left to the builder

- Exact tick algorithm, sizes, spacing and the tooltip's look, within the Material
  theme and the existing `chart-theme.ts` colours.
- Whether the component's SVG patterns, scale and tick helpers live in the component
  or a small helper file.
- Wording of messages beyond the examples above.

## Calls made by Claude (for review)

- Removal cuts at whole blocks only, never inside a block.
- Removal always asks for confirmation, even with no entries.
- Removing coverage of a closed account's closed date reopens the account.
- The Plotly coverage figures and their endpoints are removed rather than kept unused.
- The account detail panel uses the component read-only; removal happens only on the
  Coverage page.
- Zoom and pan are dropped for now.
