# UI polish: shell, page headers, Accounts, Importers, Import

Date: 2026-11-29. This is a small design: it covers what was agreed in conversation.

## Why

The user finds parts of the app hard to use:
- **The side menu** looks plain: it has no margins, and the group arrow shows as the clipped
  text "expa".
- **Page headers** are cramped.
- **The Accounts page** has too many unexplained icons.
- **Importers** is a row of buttons, not a table.
- **Import** uses bare browser controls and has no drag and drop.

The dashboard pages are fine and stay as they are.

## Approaches (Accounts row actions)

The user chose **B**.

- **A.** Entries plus an overflow menu, with a drag handle to reorder.
- **B (chosen).** Fewer icon buttons, each with a tooltip; a drag handle to reorder; an
  overflow menu for the rare and destructive actions.
- **C.** A row opens a side panel with labelled actions.

The other parts each had one sensible way and were approved as shown.

## Design

1. **Side menu (`app.html`, `app.scss`)**
   - **The group arrow:** it is drawn outside the list item's trailing-text slot. Angular
     Material sets that slot's font to the text font, which is what turns the icon into the
     text "expa…". The arrow is a `mat-icon` `expand_more` that rotates 180° when the group is
     open. `aria-expanded` stays.
   - **Icons on top-level items:**
     - Books: `library_books`
     - Dashboard: `dashboard`
     - Coverage: `event_available`
     - History: `history`
     - Manage: `tune`

     Child items have no icon and are indented.
   - **Layout:**
     - 12px inline margin, with rounded (pill) active and hover states using
       `--mat-sys-secondary-container`.
     - The Book name is a small uppercase-free section label (`label-large`, on-surface-variant),
       below a divider.
     - Width 272px.
2. **Shared page header and spacing (`styles.scss`)**
   - Global classes:
     - `.page-header`: flex row; a title (`headline-small`) and an optional one-line
       `.page-subtitle` (`body-medium`, on-surface-variant) on the left; actions on the right;
       24px top padding and 24px bottom margin.
     - `.page`: page content padding, 8px 32px 32px; 16px on narrow screens.
   - **Applied to:** Books, New Book, History, Coverage, Tickers, Accounts (Manage), the
     entries editor, Importers and Import.
   - **Subtitles:**
     - Accounts: "Order, coverage and entries of each account."
     - Tickers: "Yahoo Finance tickers used to price holdings."
     - Importers: "Python scripts that turn a bank file into entries."
     - Import: "Bring a bank file into an account."
     - History: "Every change to this Book. Undo removes the latest."
     - Books and others: none.
   - **Dashboard pages are untouched.**
3. **Shared table style (`styles.scss`)**
   - `.data-table`: full width; 52px rows; header `title-small` on-surface-variant; a 1px
     outline-variant row divider; `.num` cells right-aligned with tabular numbers;
     `.nowrap` cells.
   - Used by the Accounts, Importers, Tickers and History tables. It replaces their per-page
     table styles where those duplicate it.
4. **Accounts (Manage)**
   - **Reordering:** CDK drag and drop (`@angular/cdk/drag-drop`, already installed) on the
     rows, with a `drag_indicator` handle in the first column. Dropping calls the existing
     reorder save. The up and down buttons are removed.
   - **Row actions:** icon buttons with `matTooltip`, using the same text as their
     `aria-label`:
     - Entries (`list`, link);
     - Coverage (`event_available`, opens Declare coverage);
     - Confirm coverage (`verified`, only when `assumed`);
     - Edit (`edit`);
     - ⋮ menu (`more_vert`, `mat-menu`) holding Close/Reopen and Delete.
   - **Status:** a chip-like badge, "Active" or "Closed", with "Closed" muted. The "(at last
     entry)" detail moves to the badge's tooltip.
   - **Account id:** no wrap.
   - **Entries:** a number with grouping.
   - **Gaps:** "—" when 0, else the count in `--pf-warning-text` with a `warning` icon.
5. **Importers**
   - **The list:** a `.data-table` with these columns:
     - Name;
     - Target: the account id, or "Routing · N values";
     - actions: Edit (`edit`) and Delete (`delete`), with tooltips.

     A "No importers yet" empty state includes a short explanation and the New importer
     button.
   - **The editor:** it replaces the table while open, with a "Back to importers" text
     button. The existing unsaved-changes confirmation still applies. All editor behaviour
     (try, routes, save, 422 placement, stale reload) is unchanged.
6. **Import**
   - **Layout:** a card with:
     1. the importer as a `mat-select` in a `mat-form-field`;
     2. a **drop zone**, a dashed outlined box that accepts a dropped file (`dragover`/`drop`,
        highlighted while dragging over) or a click/Enter/Space to open the hidden file input.
        It shows the file name and size with a Change button.
     3. the From and To dates as `matInput type="date"` in `mat-form-field`s (no datepicker
        module needed).
   - **Per-account preview:** a header with stat tiles (rows, replaced, opening and closing
     balance), then the rows table using `.data-table`.
   - All preview, confirm, debounce, opening-balance and ticker behaviour is unchanged.

## Constraints

- No new npm dependencies.
- Keep every existing behaviour, and the tests that pin it. Update selectors only where the
  markup has to change.
- Keep accessibility:
  - every icon button has an `aria-label` and a tooltip;
  - the drop zone is keyboard operable, with `role="button"` and a label;
  - the drag handle has an `aria-label`, and keyboard users keep a way to reorder (the ⋮ menu
    gains "Move up" and "Move down" items).
- Work in both light and dark themes, using `--mat-sys-*` tokens only.
- UTF-8 files.

## Left to the builder

Exact spacing values beyond those given, component file split, and spec structure.

## Craft rules (from the frontend-design guidance)

The identity stays as it is: Material 3 tokens, Roboto, the validated chart palette. The user
asked for polish, not a rebrand, and the dashboard is already approved. These rules apply to
every task:

- **No template chrome:**
  - no all-caps labels or eyebrow text above headings;
  - no middle-dot meta strings. Write "Routing, 2 values" and "data.csv (1.2 KB)", not
    "Routing · 2 values" / "data.csv · 1.2 KB";
  - no "→" appended to buttons;
  - no decorative gradients or shadows. Cards use the existing surface-container tokens.
- **Motion only answers an action:** the group arrow rotating, the drop zone highlighting while
  something is dragged over it. Respect `prefers-reduced-motion: reduce` (no transition).
- **Visible keyboard focus** on every interactive element, including the drop zone, the drag
  handle and the side-menu items (`:focus-visible` outline using `--mat-sys-primary`).
- **Copy:** sentence case and plain verbs; a button says what happens ("Import 61 entries",
  "Save importer"). Empty states invite the next action ("No importers yet. Create one to turn
  a bank file into entries.").
- **Errors** say what went wrong and how to fix it, without apologising.
- **Responsive down to 360px wide:**
  - tables scroll horizontally inside their container rather than squeezing;
  - the side menu becomes the existing drawer.
- **One memorable element:** the Import drop zone, a generous, calm target that clearly shows
  "drop here", then the chosen file. Everything else stays quiet and consistent.

## Modern Material components (added 2026-11-29)

The user wants every page to use the current Angular Material 22 components, so the app feels
up to date. For tables the user chose option **A**: every hand-built table becomes `mat-table`.
The alternatives were `mat-table` only where sorting helps, or keeping the hand-built tables.

1. **Buttons.** Use only the unified API: `matButton="filled|tonal|outlined|elevated"`,
   `matButton` (text), `matIconButton` and `matFab`. No `mat-button`, `mat-flat-button`,
   `mat-icon-button` and so on remain.
2. **Tables.** Books, History, Tickers, Coverage, Accounts (Manage), Importers (the list and the
   editor's routes and try-rows tables) and the Import preview all use `mat-table`
   (`MatTableModule`).
   - Their look comes from `mat.table-overrides(...)` in `styles.scss`: header `title-small`,
     52px rows, outline-variant dividers. `.table-scroll` stays for narrow screens.
   - **Sorting:** `MatSort` headers where the order is the user's choice:
     - Books: name and created;
     - History: # and date;
     - Tickers: name and ISIN;
     - Importers: name.
   - **No sorting** on Accounts, whose order is the user's own and is set by drag. Coverage,
     the Import preview and the editor tables have no sorting either.
   - `.data-table` is removed once nothing uses it.
3. **Accounts on `mat-table`.**
   - `cdkDropList` goes on the `mat-table` and `cdkDrag` on `mat-row`, with the handle and
     `cdkDragPreviewContainer="parent"`.
   - The preview cells take their widths from the **placeholder's** cells, through
     `event.source.getPlaceholderElement()`. CDK emits `started` after moving the source row to
     `<body>`, so the source row can't be used.
   - Status is a `mat-chip` (Active or Closed, not clickable).
   - The closed detail and the gap day count are also given as visually hidden text, not only in
     tooltips.
4. **Form controls.** Every remaining native `<select>`, `<input>` and `<textarea>` becomes a
   Material control in a `mat-form-field` (`appearance="outline"`,
   `subscriptSizing="dynamic"`).
   - **Where:**
     - the importer editor: name, target account, route values and route accounts;
     - the entries editor: dates, balance, description and trade fields;
     - the inline inputs in Tickers and Books.
   - **Exceptions:** only the hidden file inputs behind the drop zone and the "Choose file"
     buttons stay native.
   - **The importer source** is a `textarea matInput` with `cdkTextareaAutosize` (minimum 12
     rows), and stays monospace.
   - **The "One account / Routing table" switch** is a `mat-button-toggle-group`.
5. **Dates.** Every date field uses `mat-datepicker` with a toggle:
   - Import From/To;
   - the entries editor's Covered from/to (entry dates inside the AG Grid are the exception);
   - any dialog still using a native date.

   Pages or dialogs that need one provide the day-first adapter (`provideDayFirstDateAdapter()` in
   `shared/day-first-date-adapter.ts`), as Transactions does, with `MAT_DATE_LOCALE` staying
   `en-GB` (app.config). Values sent to the API keep their current   formats.
6. **Side menu through supported overrides.**
   - Use `mat.list-overrides(...)` and `mat.sidenav-overrides(...)` where an override token
     exists, instead of CSS aimed at MDC internals.
   - **Alignment:** the Dashboard and Manage group rows (leading icon plus trailing meta) line
     up with Books, with padding-left 0 like the other items that have a leading icon.
   - **The arrow:** keep the icon-font fix, and add `font-weight: normal; white-space: nowrap`.
   - **The pill shape:** set it through `--mat-list-active-indicator-shape` or the overrides
     mixin. Remove the ineffective `--mat-list-list-item-container-shape` line.
7. **Review minors folded in:**
   - **Drop zone:**
     - its accessible name contains its visible text: "Drop a bank file here or choose one",
       and with a file chosen, "Change bank file, <name> chosen";
     - a file dropped anywhere else on the Import page is ignored (document-level
       `dragover`/`drop` `preventDefault` while the page is open).
   - **Import button:** with 0 rows it reads "Save empty import" (a range-only import).
   - **Importers:** the header "New importer" is hidden while the list is empty, since the empty
     state has its own.
   - **App spec:** the narrow-drawer flake is fixed by waiting for the drawer animation.
   - **CLAUDE.md "Frontend":** mention the shared `.page`, `.page-header`, `.page-subtitle` and
     `.table-scroll` classes, and the overrides approach.
