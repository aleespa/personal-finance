# UI polish: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Polish the side menu, page headers, shared tables, and the Accounts, Importers and
Import pages, as `docs/specs/2026-11-29-ui-polish-design.md` describes.

**Architecture:**
- Global `.page`, `.page-header`, `.page-subtitle` and `.data-table` classes go in
  `web/src/styles.scss`.
- Each page opts in.
- Page-specific changes stay in each page's component.

**Tech Stack:** Angular 22, Angular Material 3, `@angular/cdk` (drag-drop), Vitest.

**Spec:** `docs/specs/2026-11-29-ui-polish-design.md`

## Global Constraints

- **Dependencies:** no new npm dependencies.
- **Styling:**
  - `--mat-sys-*` tokens only;
  - must work in both themes;
  - files stay UTF-8 (check with `file <path>`).
- **Accessibility:**
  - every icon button has an `aria-label` and a `matTooltip` with the same text;
  - the drop zone is keyboard operable;
  - reorder stays possible from the keyboard (⋮ menu: Move up / Move down).
- **Behaviour:** existing behaviour is unchanged. Existing specs keep passing; update a selector
  only when the markup it targets has to change, and say so in the report.
- **Dashboard:** the dashboard pages (Overview, Accounts tab, Investments, Transactions) are
  not changed.
- **Tests:** from `web/`, run `fnm exec --using=24 -- npx.cmd ng test --watch=false` and
  `fnm exec --using=24 -- npm.cmd run build`.
- **Commits:**
  - on branch `ui-polish`; never push or amend;
  - each message ends with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` and
    `Claude-Session: https://claude.ai/code/session_01WsobNAEqVStoBB4EPZ7ek7`.

## Review Focus

1. **Keyboard reordering on Accounts:** "Move up" and "Move down" in the ⋮ menu call the same
   reorder save as drag and drop. Test: `reorders from the menu` (Task 3).
2. **Drop zone:** dropping a non-file drag, such as text, is ignored. Dropping two files takes
   the first. Tests: `ignores drops without files` and `takes the first dropped file`
   (Task 5).
3. **Group arrow:** no text ligature can show in the side menu. The arrow is a standalone
   icon. Test: `group arrow is an icon outside the list text slot` (Task 2).

---

### Task 1: Shared page header, page padding and table style

**Files:**
- Modify: `web/src/styles.scss`, `web/src/app/app.scss` (`main` padding)
- Modify the page templates and their scss: books, new-book, history, coverage, tickers,
  manage-accounts, entries-editor, importers, import. Each page's root gets `class="page"`,
  its header becomes `<header class="page-header">` with `<h1>` and an optional
  `<p class="page-subtitle">`, and its tables get `class="data-table"`. Remove the per-page
  `.head` and table rules that the shared classes now cover.

- [ ] **Step 1: Write the specs.**
  - `history.page.spec.ts`: the header has the subtitle "Every change to this Book. Undo removes
    the latest."
  - `tickers.page.spec.ts`: the subtitle is "Yahoo Finance tickers used to price holdings."
- [ ] **Step 2: Run the web tests.** Expected: the new specs FAIL.
- [ ] **Step 3: Implement the shared classes and apply them to every page listed.** Use the
  exact subtitles from the spec.
- [ ] **Step 4: Run the web tests and the build.** Expected: both pass.
- [ ] **Step 5: Commit** with the message `Shared page header, spacing and table style`.

### Task 2: Side menu

**Files:** `web/src/app/app.html`, `web/src/app/app.scss`, `web/src/app/app.spec.ts`

- [ ] **Step 1: Write the specs.**
  - `group arrow is an icon outside the list text slot`: each group button contains
    `mat-icon.group-arrow` with the text `expand_more`. It has no `matListItemMeta`, and
    carries class `open` when the group is expanded.
  - `top-level items have icons`: Books `library_books`, Dashboard `dashboard`, Coverage
    `event_available`, History `history`, Manage `tune`.
- [ ] **Step 2: Run the web tests.** Expected: FAIL.
- [ ] **Step 3: Implement it.**
  - Leading icons use `matListItemIcon`.
  - The group arrow is a plain `mat-icon.group-arrow` placed after the title, pushed right with
    `margin-left: auto`, with `transform: rotate(180deg)` when open and a 150ms transition.
  - The rest follows the spec: 12px inline margin, pill active/hover, the Book label under a
    `mat-divider`, width 272px, indented children.
- [ ] **Step 4: Run the web tests and the build.** Expected: both pass.
- [ ] **Step 5: Commit** with the message `Side menu: icons, spacing and a real group arrow`.

### Task 3: Accounts (Manage), option B

**Files:** `web/src/app/pages/manage-accounts/manage-accounts.page.{html,scss,ts,spec.ts}`

- [ ] **Step 1: Write the specs.**
  - `rows have a drag handle`, with `aria-label="Drag to reorder"`.
  - `drop reorders`: calling the drop handler with `previousIndex 0`, `currentIndex 2` saves
    the new order through the existing reorder API.
  - `reorders from the menu`: the ⋮ menu's "Move down" on row 0 saves the same order as the
    current down button.
  - `icon buttons have tooltips`: Entries, Coverage, Edit, and More actions.
  - `menu holds Close and Delete`.
  - `status is a badge`: "Active", or "Closed" with the closed-at detail as a tooltip.
  - `gaps show a dash when none`, and the count with a warning icon otherwise.
  - Remove the specs for the old up and down buttons. Move their order assertions to the menu
    and drop specs.
- [ ] **Step 2: Run the web tests.** Expected: FAIL.
- [ ] **Step 3: Implement it.**
  - Use `CdkDropList` / `CdkDrag` / `CdkDragHandle` on `tbody`/`tr`, `MatMenu`,
    `MatTooltip` and `moveItemInArray`. Keep the existing `move(i, delta)` for the menu.
  - Keep "Confirm coverage" (`verified`) visible only when `assumed`.
- [ ] **Step 4: Run the web tests and the build.** Expected: both pass.
- [ ] **Step 5: Commit** with the message `Accounts: drag to reorder, labelled actions, status badge`.

### Task 4: Importers table

**Files:** `web/src/app/pages/importers/importers.page.{html,scss,ts,spec.ts}`

- [ ] **Step 1: Write the specs.**
  - `lists importers in a table`: Name, and the target is the account id or
    `Routing · 2 values`.
  - `edit opens the editor in place of the table`, with "Back to importers" returning to the
    table. The back action goes through the same unsaved-changes confirmation as switching
    importers.
  - `delete from the table`: uses the existing ConfirmDialog delete flow.
  - `empty state`: "No importers yet", with an explanation and a New importer button.
  - Adapt the existing editor specs only where they open the editor through the old `.pick`
    buttons.
- [ ] **Step 2: Run the web tests.** Expected: FAIL.
- [ ] **Step 3: Implement it.** The account names come from the accounts list the page already
  loads.
- [ ] **Step 4: Run the web tests and the build.** Expected: both pass.
- [ ] **Step 5: Commit** with the message `Importers: table with an in-place editor`.

### Task 5: Import page, drop zone and Material controls

**Files:** `web/src/app/pages/import/import.page.{html,scss,ts,spec.ts}`

- [ ] **Step 1: Write the specs.**
  - **Drop zone:**
    - `drop zone accepts a dropped file`: a `drop` event carrying one File in `dataTransfer`
      sets the file and previews.
    - `takes the first dropped file`.
    - `ignores drops without files`.
    - `drop zone highlights while dragging over`: it has class `over` after `dragover` and loses
      it after `dragleave`/`drop`.
    - `drop zone opens the file picker on click and on Enter/Space`.
    - `shows the file name and size`.
  - **Controls:**
    - `importer is a mat-select`.
    - `dates are matInput date fields`.
  - **Preview:** `account preview shows stat tiles`: rows, replaced, opening and closing.
  - Adapt the existing specs' selectors where the controls changed.
- [ ] **Step 2: Run the web tests.** Expected: FAIL.
- [ ] **Step 3: Implement it.**
  - `preventDefault` on `dragover`/`drop`.
  - Keep the hidden `<input type="file">` for clicks.
  - Size is shown as B, KB or MB with one decimal.
- [ ] **Step 4: Run the web tests and the build.** Expected: both pass.
- [ ] **Step 5: Commit** with the message `Import: drop zone, Material controls, stat tiles`.
