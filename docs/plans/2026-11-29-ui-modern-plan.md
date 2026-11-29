# Modern Material components: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development. Steps use checkbox (`- [ ]`) syntax.

**Goal:** Every page uses current Angular Material 22 components, as "Modern Material
components" in `docs/specs/2026-11-29-ui-polish-design.md` describes.

**Architecture:** Shared Material overrides go in `web/src/styles.scss`. Each page swaps its
hand-built tables and controls for Material ones and keeps its behaviour. Its specs change only
their selectors.

**Tech Stack:** Angular 22, Angular Material/CDK 22.2.2, Vitest.

**Spec:** `docs/specs/2026-11-29-ui-polish-design.md`, including its "Craft rules" and "Modern
Material components" sections.

## Global Constraints

- **Dependencies:** no new npm dependencies.
- **Styling:** `--mat-sys-*` tokens and Material override mixins only; both themes; UTF-8 files.
- **Behaviour:** existing behaviour is unchanged. Specs change only their selectors, or the
  interaction a Material control needs (opening a mat-select, setting datepicker inputs). Each
  change is explained in the report.
- **Craft rules apply:**
  - no all-caps and no middle dots;
  - visible focus;
  - reduced motion respected;
  - works at 360px.
- **Tests:** from `web/`, `fnm exec --using=24 -- npx.cmd ng test --watch=false`; build with
  `fnm exec --using=24 -- npm.cmd run build`.
- **Commits:** on branch `ui-polish`. Never push or amend. Every commit ends with the trailers
  `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` and
  `Claude-Session: https://claude.ai/code/session_01WsobNAEqVStoBB4EPZ7ek7`.

## Review Focus

1. **Accounts drag on mat-table:** the preview widths come from the placeholder. Test DOM shaped
   as CDK builds it: the source row in `<body>`, the placeholder and the preview in the table
   body.
2. **Dates through the datepicker:** the API still receives the same strings as before: ISO
   `YYYY-MM-DD` for Import, naive ISO datetimes for entries.
3. **Sorting:** it never reorders data the user owns (no sort on Accounts), and each page's
   default order matches today's.

### Task M1: Shell, buttons, overrides, small fixes

- **Files:**
  - `web/src/app/app.{html,scss,spec.ts}`;
  - `web/src/styles.scss`;
  - `web/src/app/pages/new-book/new-book.page.html`;
  - any file with the older button attributes (grep for them);
  - `CLAUDE.md`.
- **Covers** spec items 1 and 6, the narrow-drawer flake, and the CLAUDE.md note.
- **Tests:**
  - the group rows line up with Books (padding-left 0);
  - no older button attributes remain (a source grep in the report).
- **Commit:** `Material button API and side menu through overrides`.

### Task M2: Tables on mat-table (all pages except Accounts)

- **Files:** the Books, History, Tickers, Coverage, Importers and Import pages, plus
  `styles.scss` (`mat.table-overrides`).
- **Covers** spec item 2, and from item 7 the Importers empty-state button and the `.routes`
  width.
- **Tests:**
  - each page renders a mat-table with the same columns and rows as before;
  - sort headers appear where the spec lists them, with the default order unchanged;
  - clicking a sort header reorders the rows.
- **Commit:** `Tables on mat-table with sorting where it helps`.

### Task M3: Accounts on mat-table with drag

- **Files:** `web/src/app/pages/manage-accounts/*`.
- **Covers** spec item 3.
- **Tests:**
  - the preview widths come from the placeholder (DOM shaped as CDK builds it);
  - status is a mat-chip;
  - the visually hidden closed and gap text is present;
  - every existing Accounts spec still passes.
- **Commit:** `Accounts on mat-table: drag, chip status, accessible details`.

### Task M4: Material form controls and datepickers

- **Files:** the importers, entries-editor, tickers, books and import pages, and the
  manage-accounts dialogs if they have native dates.
- **Covers** spec items 4 and 5, plus the Import drop-zone and label minors from item 7.
- **Tests:**
  - the controls are Material (mat-select, matInput, mat-datepicker-toggle,
    mat-button-toggle-group);
  - the API payloads are unchanged (date strings);
  - the drop-zone name, the document-level drop prevention and the "Save empty import" label.
- **Commit:** `Material form controls and datepickers`.
