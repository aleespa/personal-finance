# Books: importers (Python scripts) for bank and broker files

Date: 2026-11-29. Phase 4 of `2026-11-28-books-design.md`, which this design replaces for:
- **Recipes:** the "Recipe" concept, "Import a bank file", and the `recipes` and `imports` API
  shape.
- **Phase 5:** it merges into this phase.

It builds on `2026-11-28-books-coverage-design.md` ("Effect on Phase 4") and on the strict
layouts in `2026-11-29-books-strict-layout-design.md`.

## Why

Bank exports differ in ways a form can't describe without growing into a language:
- an `.xls` that is really an HTML table in latin-1;
- a card export with title rows, where charges are positive;
- one CSV covering several accounts;
- a CSV that has to be filtered (completed rows only) and has fees;
- a broker export with one row per action.

The user finds a recipe form too complicated, and wants the simplest thing: a short Python
script per file format, kept inside the app, that follows a fixed structure.

Five example scripts were written against real files of these kinds. Each is 10–25 lines,
and each returned rows in the strict layouts with no balance-chain breaks. They are not in
the repo, since they're specific to real banks.

## Goals

- **An importer is a named Python script stored in the Book.**
  - It is edited in the app, and every save is an update with History and undo.
  - Each importer has a fixed structure: one `parse(file)` function that returns a pandas
    table in a fixed layout.
- **Importing a file uses one importer and a declared date range.** The new rows replace
  whatever the Book has for that account in that range, and the range becomes covered.
- **The app does everything that is the same for every bank,** so scripts never need to:
  - check the rows;
  - order and number them;
  - work out balances from amounts;
  - route rows to accounts;
  - replace on overlap and extend coverage;
  - show the preview;
  - undo.
- **Broker files** go through the same flow and produce the investment layout.
- **No new dependencies,** for the server or the web app. Scripts use the standard library,
  pandas and the app's helper module.

## Non-goals

- **Protection against a malicious script.** Scripts are the user's own, in a local,
  single-user app. The separate process guards against mistakes (a hang, a crash, an
  `exit`), not attacks.
- **Generating scripts** in the app, by a model or by a wizard.
- **Sharing importers between Books.** Copying the source by hand is enough.
- **Automatic or scheduled imports.**
- **Re-running an import** after an importer change. Undo, then import again.
- **Currency conversion.** Amounts are GBP, as today.
- **Using the workbook as an update.** That remains separate future work.

## Anti-goals

- The app guessing anything about a file: columns, header row, date format, sign or order.
  All of that is in the script.
- A script changing the Book directly. A script only returns rows; the app decides what is
  saved.
- An import that saves part of a file, or that saves without the user seeing the preview.
- Row-by-row duplicate matching. Replace on overlap is the only rule.

## Approaches considered

1. **A recipe form or JSON recipe** (the earlier Books design). The user rejected it as too
   complicated. It needs a built-in option for every quirk.
2. **A small scripting language or restricted Python.** It is safer, but it fights normal
   pandas code and needs its own rules for what's allowed. It isn't simpler.
3. **Plain Python scripts (chosen).** Each script is shortest for its quirks, and the
   contract is the layout the workbook already uses.

For running a script, the user chose a **separate Python process with a time limit**. A
script can't hang or crash the server, and it costs about a second per run. The alternatives
were running the script inside the server (a hang can't be stopped; a crash takes the app
down) and the restricted subset above.

## The importer

An importer belongs to a Book and is versioned like accounts: a new row on each change, with
`valid_from` / `valid_to`. It has:

| Field | Meaning |
|---|---|
| `importer_uid` | Stable id |
| `name` | Unique in the Book, for example "Card export" |
| `source` | The Python source |
| `target` | Where rows go: one account (`account_uid`), or a **routing map** `{value of the Account column → account_uid}` |

Saving, renaming or deleting an importer is an update of kind `importer change`, with a
summary such as "Saved importer Card export".

### Where scripts live

The user's decision is that an importer's source is stored **in the database**, in the Book's
`importers` table, and not as files on disk. This gives four things:

1. **History and undo.** Every saved version is a row, so History shows the change and undo
   restores the previous source.
2. **Traceable imports.** Each import records the exact importer row it ran, so the source
   that produced a set of entries can always be found.
3. **The repo stays generic.** Scripts are specific to real banks, and they never touch the
   repo or the working tree.
4. **Backups.** The scripts are backed up with the database (the Postgres volume).

The cost is that scripts are edited only in the app's editor, not in an external editor or
with git.

### Checks when an importer is saved

All of these are done without running the script; failures give a 422 with `loc` and
`msg`, as in the other editors:

- **The source parses** (`ast.parse`). A syntax error is reported with its line.
- **The source defines a top-level `def parse(file)`** with exactly one parameter.
- **Imports are limited** to the standard library (`sys.stdlib_module_names`), `pandas`, and
  the helper module `pf_import`. Any other import is rejected with
  `Line N: 'module' can't be imported; importers can use the standard library, pandas and pf_import.`
- **The target is valid:**
  - its accounts exist and are open in the Book;
  - a routing map has at least one value and no blank value.

Deleting an account that an importer targets is refused while the importer exists
(`NeedsConfirmation`-style 409 naming the importer). Deleting the importer first is the way
out.

## The script contract

```python
import pandas as pd
from pf_import import ImportFile, clean, dates, money

def parse(file: ImportFile) -> pd.DataFrame:
    table = file.html_table(header="Date", encoding="latin-1")
    rows = pd.DataFrame({
        "Date": dates(table["Date"], "%d/%m/%Y"),
        "Description": clean(table["Description"]),
        "Amount": money(table["Money in"]) - money(table["Money Out"]),
        "Balance": money(table["Balance"]),
    })
    return rows.iloc[::-1]  # oldest first
```

**What `parse` returns:** a `pd.DataFrame`, **oldest first**. Within a day, the order of
the rows is the order of the entries.

**Columns for a cash account** (any type but Investment):

| Column | Rule |
|---|---|
| `Date` | required; datetime values (a time of day is kept on the entry), no time zone |
| `Amount` | signed number: money in positive, out negative |
| `Balance` | number: the balance after the row |
| `Description` | optional text |
| `Reference` | optional text, stored as the entry's external id |
| `Account` | required when the target is a routing map, otherwise not allowed; text matched against the map |
| any other column | kept on the entry as extra data (snake_case), as in the workbook |

At least one of `Amount` and `Balance` is required.

**Columns for an Investment account:** the investment layout of the strict-layout design,
with `Date`, `Type`, `ISIN`, `Name`, `Shares`, `Price`, `Amount` (unsigned) and, optionally,
`Balance`.
- The same rules apply: only Buy/Sell rows are trades; Sell shares are stored negative; the
  Type gives the sign.
- `Reference`, `Account` and extra columns are handled as for cash accounts.
- A routing map can send rows to accounts of either kind. Each account's rows are checked
  against its own layout.

**Validation** reuses the workbook rules and messages. The "Excel row" becomes the **row
number in the script's output**, counting from 1. The checks are:
- columns and types;
- values of `Type`;
- trade fields on Buy/Sell rows;
- `Amount` ≥ 0 in the investment layout;
- unmapped `Account` values (see "Routing");
- rows not oldest first;
- a `Date` with a time zone.

**The helper module `pf_import`**, in the repo at `personal_finance/imports/pf_import.py` and
importable from scripts as `pf_import`. Its contents are fixed, and grow only when a real file
needs it:
- `ImportFile` has `name` and `data` (bytes), plus `text(encoding)`, `csv(encoding, **pandas
  options)`, `excel(sheet, header=None)` and `html_table(header, encoding)`. The Excel and
  HTML readers start the table at the row whose cells include `header`. The HTML reader uses
  the standard library's `html.parser`.
- `money(series)` turns text such as `£1,234.56` into a number; a blank becomes 0.
  `(12.30)`, `12.30-` and a Unicode minus are negative. It raises on text it can't be sure of,
  such as `1.234,56` or `12.30 DR`, rather than return a wrong amount.
- `dates(series, fmt)` needs an explicit format (`"%d/%m/%Y"`, `"ISO8601"`). It never
  guesses, because guessing read `2026-08-16` day-first in the trial.
- `clean(series)` collapses tabs and runs of spaces.

## Running a script

- **How it runs:** the server writes the uploaded file and the script source into a new
  temporary folder. It runs `sys.executable -I -m personal_finance.imports.runner <folder>`
  with that folder as the working directory and a **30-second** limit; the process is killed
  when the time runs out.
- **What the runner does:**
  1. Puts the helper module on `sys.path`.
  2. Compiles the source with the file name `importer`, so tracebacks show the script's own
     line numbers.
  3. Calls `parse(ImportFile(name, data))`.
  4. Writes the result as JSON (`orient="split"`, ISO dates) to a file in the folder.
- **What the server reports:**
  - **an exception:** its type, message and the script lines from the traceback, shown in
    the preview as the script's error;
  - **a timeout:** "The importer took longer than 30 seconds.";
  - **a result that isn't a DataFrame:** "parse must return a pandas DataFrame (got <type>).".
  The temporary folder is deleted afterwards.
- **Determinism:** the script is assumed to be deterministic. Confirming an import runs it
  again (see "Import flow").

## Import flow

1. **Choose** a file and an importer on the **Import** page (Manage → Import, latest version
   only).
2. **Preview.** `POST /api/books/{book}/imports/preview` (multipart) takes the file, the
   `importer_uid`, `base_update`, and optionally `start`, `end`, `opening_balances` and
   `tickers`. It runs the script, validates the rows, routes them and computes the result.
   Nothing is saved. For each account the preview shows:
   - **Rows:** the parsed rows, with dates, amounts, balances and descriptions, and trade
     details for trades.
   - **Range:**
     - If `start`/`end` aren't given, they default to the first and last dates in the output.
     - The **same range applies to every account that has rows**. Accounts in a routing map
       with no rows in the file are left untouched.
     - Rows outside a given range are an error, naming their rows.
   - **Replaced:** the number of existing entries in the range that will be removed.
   - **Coverage overlap:** the dates already covered, using the wording of Declare coverage.
   - **Balances:**
     - If the rows have `Balance`, it is used as written.
     - If they also have `Amount`, the balance chain is checked: each row's balance must
       equal the previous balance plus its amount, within 0.005, using signed amounts for
       investment rows. Breaks are errors naming the rows.
     - Without `Balance`, balances are worked out from the **opening balance** plus the
       running sum of amounts. The opening balance is the account's balance at the end of the
       day before `start`, if that day is covered: the balance of the last entry on or before
       that day, or 0 if the day is covered and the account has no entry up to it. Otherwise
       the preview asks for it, as a number per account in `opening_balances`; it never
       assumes 0. An `opening_balances` value always wins over the computed one.
   - **After the range:** the balance of the account's first entry after `end`, if any,
     next to the import's closing balance. This is information only; later entries are never
     changed.
   - **Tickers:** traded ISINs with no ticker in the Book, with an optional Yahoo ticker field
     for each. Blank means no ticker, and prices fall back as today.
   - **Errors:** a preview with any error can't be confirmed.
3. **Confirm.** `POST /api/books/{book}/imports` sends the same multipart plus
   `confirm: true`. The server repeats the preview from scratch, checks that `base_update` is
   still the latest (`StaleUpdate` 409 otherwise), and saves **one update** of kind `import`:
   - **For each account with rows:**
     - the entries in the range are closed;
     - the new entries are added, numbered per date in file order;
     - the range is added as coverage, with the blocks it overlaps trimmed as in
       `place_block`.
   - **Tickers** entered in the preview are added.
   - **The uploaded file** is stored in the update (`file_name`, `file_bytes`), along with
     the importer row that was used.
   - **Summary:** for example
     `Import Card export: Card 163 entries (12 replaced), 01 Aug–28 Nov 2026`, with
     multi-account files listing each account.
   - **Overlap:** if coverage overlaps, confirming with overlap is the explicit choice.
     Without `confirm`, a preview that overlaps can't be saved, as Declare coverage requires
     today.
4. **Undo** removes the import like any other update, restoring the replaced entries and
   coverage.

## The UI

- **Manage → Importers:** a list (name, target, last changed) and an editor with:
  - name and target: one account, or a routing table of value → account;
  - a plain monospace `<textarea>` for the source (no code-editor library);
  - **Try with a file:** runs the unsaved source on a chosen file through
    `POST /api/books/{book}/importers/try` (multipart: source, file). It shows the first 50
    rows, the column list and any error, and saves nothing. Unmapped `Account` values found
    while trying are listed, so the routing table can be filled in.
  - **Save**, as an `importer change` update.
  A new importer starts from a template with the `parse` skeleton and the helper imports.
- **Manage → Import:** importer, file, range fields (filled in from the first preview),
  opening balances and tickers when asked, the per-account preview, and **Confirm**. It is
  disabled while there are errors.
- **History:** imports show the file name, with a link to download the original file
  (`updates/{seq}/file`, which exists already).

## Data and API

- **Database:** table `importers` (versioned rows: `book_id`, `importer_uid`, `name`,
  `source`, `target` JSON, `valid_from`, `valid_to`), added in migration `0003_importers.py`.
  The repository loads and saves it like accounts, and `BookRows` / `BookContent` carry it.
  Update kinds gain `importer change` and `import`.
- **Endpoints,** under `/api/books/{book}`:
  - `GET importers`
  - `POST importers`
  - `PATCH importers/{uid}`
  - `DELETE importers/{uid}`
  - `POST importers/try`
  - `POST imports/preview`
  - `POST imports`
  Writes return 201 `UpdateInfo` and take `base_update`. The 409 and 422 conventions are as
  in the editors.
- **Pure functions** (as for edits): `books/edit_importers.py` (save, delete) and
  `books/imports.py` (`plan_import(rows, account rows from the script, range, opening
  balances, tickers) -> Change`, plus the preview facts). Only the route runs the script.

## Tests and fixtures

- **Fictional fixtures** for each kind of export, generated in tests:
  - an HTML `.xls` statement;
  - a card `.xlsx` with title rows;
  - a CSV covering several accounts;
  - a CSV with products and states;
  - a broker CSV.
  Each has an example importer in the tests.
- **No real bank names, file names or column contents** in the repo, beyond generic headers
  such as `Date` and `Amount`.
- **Unit tests:**
  - the helpers;
  - the save checks: syntax, `parse` signature, imports;
  - the runner: result, exception with line, timeout (a `while True` script with a short
    limit set by the test), and a non-DataFrame result;
  - output validation;
  - balance computation and opening balance;
  - chain check;
  - routing;
  - replace on overlap;
  - undo restoring replaced entries;
  - tickers.
- **API tests:** try, preview, confirm, stale update, and confirm with errors refused.

## Docs

- **`CLAUDE.md`:** importers, the import flow, the runner.
- **Books design:** the Recipe section, "Import a bank file", the API and the phases point to
  this document. Phase 5 is merged into Phase 4.
- **The coverage design's "Effect on Phase 4":** a pointer here.

## Left to the builder

- Table and JSON shapes beyond the fields above.
- How the preview's rows are paged or truncated in the UI. Counts are always complete.
- The exact runner protocol: file names in the temporary folder, and JSON details.
- The template text of a new importer.
