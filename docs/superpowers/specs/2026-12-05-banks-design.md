# Banks: records, colours and the Overview Banks table

## Intent

Today a bank is only the text on an account. Its chart colour comes from `bank_colors.json`, a
local, git-ignored file that can't be edited from the app, isn't part of a Book, and doesn't
survive a backup. The user wants to choose each bank's colour in the app. They want to be asked for
the colour when an account introduces a new bank. They want every account of a bank drawn in a
shade of that bank's colour. They also want an Overview "Banks" table that summarises each bank
and is where colours are changed.

## Goals

- Banks are records of the Book, with a name and a colour. They are versioned like other rows,
  undoable, and included in backups.
- Renaming a bank keeps its colour and renames it on every account.
- Adding an account with a new bank asks for the bank's colour in the same form.
- An Overview "Banks" table shows, per bank: colour, name, number of accounts (closed ones in
  brackets), balance, change vs a year ago, first entry, and number of transactions. On the
  latest version the colour and the name can be edited there.
- Charts coloured by bank use the Book's colours. Charts that draw accounts individually use a
  shade of the account's bank colour.
- `bank_colors.json` is retired.

## Non-goals

- Importing colours from `bank_colors.json`. The user chose to start every bank from a palette
  colour.
- Bank fields beyond name and colour (logos, sort codes, notes).
- A workbook "Colour" column. Workbook-created Books get palette colours.
- Changing importers. They route rows to accounts, not banks.

## Anti-goals

- A colour the user picked is silently replaced. Today a bank whose colour duplicates a larger
  bank's falls back to the palette. That rule goes.
- Past versions change. Viewing an old version shows the banks' names and colours as they were
  then.
- Older backups stop restoring.

## Approaches

The user picked **B**.

- **A. A colour list keyed by bank name.** A versioned `bank_colors` table (name -> colour), like
  tickers. Small. A bank stays the text on the account, so renaming a bank on an account makes a
  new bank with no colour.
- **B. Banks become records (chosen).** A `banks` table with its own uid. Accounts point at a
  bank uid. Renames keep the colour and apply to every account. The dashboard pipeline still reads
  bank names: a version maps each account's bank uid to its name when building the sheets. So the
  change is limited to storage, editing, seeding, the migration, the backup upgrade, figures'
  colour lookup and the UI.

## Decisions taken with the user

1. Banks are records (B).
2. `bank_colors.json` is ignored: no import. Every bank starts from a palette colour.
3. Shades are used wherever accounts are drawn individually:
   - the by-account view of `charts/balances-by-bank`;
   - account tiles inside a bank in the treemap and the pie.

   Charts that show banks as a whole use the bank's colour.
4. Any colour can be picked: a colour picker, with the eight palette colours as quick choices.
5. Two banks may share a colour. The Banks table shows a small warning on both rows.
6. Every bank always appears in charts with its own colour. "Other banks" folding goes, and so
   does the eight-group limit.
7. Table columns as above. Rows are ordered by the existing bank ranking (peak month-end size
   over the whole history). Holdings is its own row. Values are as of the viewed version:
   - "vs a year ago" works like the headline `delta_1y`, per bank. It is null ("–") when the bank
     had no accounts with data a year before the version's last date.
   - "first entry" is the bank's earliest entry date. There is no opened date.
   - "transactions" counts recorded entries.
8. Colours and names are edited in the table on the latest version only. Past versions show it
   read-only.
9. A Book created from a workbook gets palette colours.

## Design

### Storage

New versioned table `banks` (migration `0004_banks.py`), like `tickers`:

| column | |
|---|---|
| `id` | row id |
| `book_id` | FK, cascade |
| `bank_uid` | UUID, stable across versions |
| `name` | text, trimmed, not blank |
| `color` | text, `#rrggbb` lowercase |
| `holdings` | boolean, default false: the Holdings row |
| `valid_from`, `valid_to` | update seqs |

`accounts.bank` (text) is replaced by `accounts.bank_uid` (UUID, nullable: an account may have no
bank). `content.AccountRecord.bank` becomes `bank_uid`. `BookContent.banks: list[BankRecord]`
(`bank_uid`, `name`, `color`, `holdings`) and `BookRows.banks` follow the existing patterns
(`load_content`, `load_rows`, `_insert_content`, `Closures.banks`, undo).

Invariants, checked by every write (`_save` and the seed):

- Bank names are unique in the Book among open rows, compared case-insensitively after trimming.
  "Holdings" is reserved for the Holdings row. "No bank" is reserved too.
- Every open account's `bank_uid` is null or names an open bank.
- **A bank with no open account is closed in the same update.** This happens when the last
  account leaves it, by edit or delete. So there is no "delete bank" action, and a bank never sits
  unused. "Open" means the account row is current, whatever its status: a Closed account keeps its
  bank, which is what "3 (1 closed)" counts. The Holdings row is never closed this way.
- **Accounts can't join the Holdings row** (my call). An account's `bank_uid` may never be the
  Holdings row's uid (422 on `account.bank_uid`). `GET banks` lists it flagged `holdings: true`,
  and the account form leaves it out. Only its colour can be edited. It colours the Holdings
  pseudo-account that `data.create_accounts` builds from trades.
- **The Holdings row:** a Book with at least one update has exactly one open Holdings row. Its
  default colour is `#b8860b` (today's `HOLDINGS_BRAND`). The first update that finds none adds
  one: seed, the first hand edit, the first import, the first bank change. A shared helper adds it
  to that update's Change. Undoing that update removes it, and the next update adds it again. It is
  shown only when the version has a Holdings account.
- **Accounts with no bank** form a "No bank" group. Its colour is the neutral `OTHER` (`#898781`),
  and it can't be edited. The table shows it as a row with a non-editable swatch, only when such
  accounts exist.

Default colour for a new bank (the seed, and the suggestion in the new-bank form): the first
`CATEGORICAL` colour not used by an open bank. If all eight are used, take
`CATEGORICAL[count % 8]`, where count is the number of open non-Holdings banks.

### Seeding

`books/seed.py`:
- creates one bank per distinct non-blank `Bank` value in the Accounts sheet, in order of first
  appearance, with default colours. Values that differ only in case or surrounding spaces are one
  bank, named by the first spelling seen after trimming (my call: workbooks that load today keep
  loading, and the uniqueness rule holds);
- creates the Holdings row;
- sets each account's `bank_uid`.

A workbook bank named "Holdings" or "No bank" is a validation error naming the Excel row.

The workbook format is unchanged. `books/sheets.content_to_sheets` writes the bank's name into the
`Bank` column, so the pipeline (`data.py`, schemas) is unchanged.

### Migration of existing Books (`0004`)

For each Book:

1. Create one bank per distinct non-blank `accounts.bank` value across all its account rows
   (open, closed and undone-proof: every row in the table), case-sensitively as stored.
2. Give them palette colours in order of first appearance (lowest `valid_from`, then `position`).
3. Set each bank's `valid_from` to the lowest `valid_from` of the account rows naming it.
   `valid_to` is null if any of those rows is open. Otherwise it is the highest `valid_to`.
4. Set `accounts.bank_uid` from the name, then drop `accounts.bank`.
5. Add the Holdings row with `valid_from` = the Book's lowest non-undone update seq (none for a
   Book without updates).

Accepted imprecision: if two stored names differ only in case, they become two banks. Uniqueness
is enforced from then on, for writes only.

The row-building logic is a pure function (`books/banks.py`), so it can also be used by the
backup upgrade:

```
banks_from_accounts(account_rows: list[dict], update_seqs: list[int]) -> (bank_rows, account_rows)
```

- `account_rows` are dicts with `bank` and `valid_from`/`valid_to`/`position`.
- `update_seqs` are the non-undone seqs.
- It returns the new `banks` rows (without `id`) and the account rows with `bank_uid` in place of
  `bank`.

### Backups

- `UPGRADES["0003"]` converts a 0003 backup's tables with `banks_from_accounts`. The new rows get
  ids `1..n`.
- `test_backed_up_columns_are_pinned_to_head` is updated to `0004`, with the `banks` table.
- `TABLES` gains `banks`.
- Restore of a 0003 backup is tested.

### Editing API (under `/api/books/{book}`, like tickers; all writes take `base_update`, return 201 `UpdateInfo`)

**Banks**
- `GET banks`: open banks (uid, name, color, holdings, number of open accounts) and `base_update`.
- `PATCH banks/{bank_uid}` `{base_update, name?, color?}`:
  - kind `bank change`;
  - summaries "Renamed bank Northbank to North Bank" and "Changed the colour of Northbank";
  - name validation as above. Holdings can't be renamed: a 422 on `name`.
  - `color` must match `^#[0-9a-fA-F]{6}$` and is stored lowercase.
  - Unknown uid: 422 on the path.

**Accounts** (`POST accounts`, `PATCH accounts/{uid}`). `AccountIn.bank` (text) is replaced by:
- `bank_uid` (optional): an existing open bank; or
- `new_bank: {name, color}` (optional): creates the bank in the same update.

Rules:
- Giving both is a 422.
- Neither means no bank.
- A `new_bank` whose name matches an existing bank (case-insensitively) is a 422 on
  `account.new_bank.name` with "There is already a bank called X." The UI offers it from the list
  instead.
- The account's old bank is closed if no other open account uses it.
- `GET accounts` returns `bank_uid` and `bank` (the name) per account.

`api/edit_routes._save` keeps its flow: preview build, then `expected_latest`.

### Dashboard API

`GET .../versions/{n}/banks` (new, `api/routes.py`, figures in `personal_finance/bank_stats.py`)
lists every open bank in the version's content, including banks whose accounts have no entries
yet (my call: so every bank's colour and name can be edited from the Overview). Those get zeros,
null `delta_1y` and `first_entry`, and come last, by name. Rows, in rank order:
- `bank_uid` (null for "No bank"; the Holdings row carries the Holdings bank's uid);
- `name`, `color`, `editable`;
- `accounts`, `closed_accounts`;
- `balance`, `delta_1y` (nullable);
- `first_entry` (date);
- `transactions`;
- `duplicate_color` (bool).

Holdings counts the Holdings pseudo-account: 1 account, its valuation balance, and its trade rows
as transactions.

### Figures

- `figures/bank_colors.py`:
  - `bank_groups(accounts, colors: dict[str, str])` takes the version's bank name -> colour (plus
    Holdings and No bank). The file loading, the fold and the dedup rule go.
  - `BankGroups` keeps `group_of`, `brand` (rank order), and adds `shade: dict[account_id, colour]`.
  - Callers get `colors` from the built version (`Version` carries `bank_colors`).
- **Shades** (`shade(color, index, count) -> str`, pure):
  - keep the colour's hue and saturation (HLS);
  - account 0 (first in the bank by account `position`) is the bank colour itself;
  - the others step lightness alternately lighter and darker, by at least 0.10 per step, clamped
    to [0.22, 0.82];
  - deterministic, with no two accounts of one bank equal.

  Where used:
  - the by-account view of `balances-by-bank` (replacing `palette`);
  - account tiles under a bank in `balance_pie_chart` (the treemap uses the same builder).
- The frontend's `themedData()` keeps lifting explicit colours to 3:1 contrast, and a bank colour
  equal to a palette slot still swaps to that slot's dark step in dark mode. Shades are rebuilt
  on the frontend after theming (revised after the final review: server shades collapsed once
  lifted): each shaded trace carries `meta.shade = [bank colour, index, count]` (treemaps carry
  `meta.shades`, one entry or null per tile), and `shadeOnSurface` (`shared/contrast.ts`) steps
  the themed bank colour's lightness within the band that keeps 3:1 on the surface, spreading
  evenly when the band is narrow, so siblings stay distinct on screen in both themes. The
  server's `shade` colour remains as the unthemed fallback.
- `CLAUDE.md`'s "Never add a ninth palette colour or generated hues" becomes: the categorical
  palette stays eight validated colours; bank colours are user-chosen and shades are generated
  only from them.
- `tests/test_bank_colors.py` is rewritten for the new rules.
- `bank_colors.json`, `bank_colors.example.json` and the mentions in `paths.py`, `.gitignore` docs
  and `CLAUDE.md` are removed. `.gitignore` can keep the entry harmlessly; the builder removes it.

### UI

**Overview: "Banks" card.** It goes below the coverage line, above the charts, as a `mat-table`
fed by `versions/{n}/banks`:
- Columns: swatch, bank, accounts ("3 (1 closed)"), balance, vs a year ago (arrow and colour like
  the KPI; "–" when null), first entry (`MMM y`), transactions. Numbers are right-aligned.
- With `duplicate_color`, a small warning icon next to the swatch, with a tooltip ("Same colour as
  Westgate Bank").
- **Editing (latest version and `editable` only):**
  - The swatch is a button that opens a small dialog: the eight palette colours as quick choices,
    plus a native `<input type="color">`. Save sends `PATCH banks/{uid}`, then
    `BookService.afterSave`.
  - The name renames inline, like the Books list rename (Enter or blur saves, Escape cancels).
  - 409 stale and 422 messages show like the other editors.
- On past versions the swatches and names are plain.

**Manage > Accounts form.** The Bank text field becomes a `mat-select`:
- "No bank";
- the open banks (with swatches);
- "New bank…", which reveals a name field and the colour chooser above, pre-set to the default
  colour.

The 422 for a duplicate name shows on the name field. The accounts table shows the bank name with
its swatch.

### Docs

Update `CLAUDE.md`:
- Styling section;
- workbook seeding note (banks);
- Editing endpoints;
- Overview description;
- Backups (0004 upgrade).

Update `docs/improvements.md` if it mentions bank colours.

## Testing

- **Pure:**
  - `banks_from_accounts`: order, colours, `valid_from`/`valid_to`, blank names, an undone first
    update;
  - default colour choice: gaps, more than eight;
  - `shade`: account 0 equals the bank colour, distinct, within the clamp, deterministic;
  - name rules: case-insensitive duplicates, reserved names.
- **Seed:** banks and Holdings created, the colours, a workbook "Holdings" bank rejected.
- **Repository and undo:**
  - banks are versioned;
  - undo of a rename restores the old name;
  - undo of the first update removes Holdings, and the next update re-adds it;
  - a past version shows the old name and colour.
- **Edits:**
  - new account with `new_bank` creates it, and the duplicate name is a 422;
  - moving the last account out closes the bank, and undo brings it back;
  - deleting the last account of a bank closes it;
  - rename and colour change, and invalid colour, Holdings rename and stale are rejected.
- **Migration:** a database at `0003` with Books (two banks, a blank bank, an undone update, a
  closed-out bank) upgrades to `0004`. Every version's content is equal to before, except banks
  as records. Dashboard `accounts` responses are unchanged.
- **Backups:** a 0003 backup (written with the 0003 table shapes) restores into 0004 with the same
  banks as the migration would create. The pin test is updated.
- **Dashboard:** `versions/{n}/banks` numbers on a fictional Book (closed account, bank with no
  balance a year ago, Holdings, No bank, duplicate colours). Charts use stored colours and shades;
  no "Other banks".
- **Frontend (Vitest):**
  - Banks table renders the rows and the "–";
  - colour dialog quick choice and picker send `PATCH`;
  - inline rename;
  - read-only on a past version;
  - account form "New bank…" sends `new_bank`, and an existing bank sends `bank_uid`.
- Fictional names only.

## Left to the builder

- Exact HLS step sizes within the stated constraints, and the dialog layout.
- Whether the migration's data step uses SQL or Python over fetched rows (Python reusing
  `banks_from_accounts` is preferred).
- Component and file names beyond those given.
