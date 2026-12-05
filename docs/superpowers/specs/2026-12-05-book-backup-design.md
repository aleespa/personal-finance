# Book backup and restore

## Intent

A Book lives only in the local Postgres volume. If that volume is lost, so is every Book.
The user wants to download a Book as one file and restore it later, getting back exactly
the Book they backed up. The file is a backup, not something to read or edit.

"Exactly" means everything the app shows or uses: the full history (undone updates
included), every past version, undo, importers and their scripts, the bank files stored
with imports, coverage blocks with their age (vintage), and timestamps.

## Goals

- Download a backup of one Book from the Books list.
- Restore a backup from the Books list as a new Book.
- Lossless round trip: a restored Book is the same as the original in every version,
  and backing up the restored Book gives the same data as the original backup.
- A damaged or foreign file is rejected with a clear message and leaves nothing behind.

## Non-goals

- Editing the backup, or a human-friendly format (that is the separate "export this
  version as a workbook" idea in the Books spec).
- Backing up all Books at once, scheduled backups, or backups stored by the app.
- Merging a backup into an existing Book, or replacing one in place.

## Anti-goals

- A restore that looks fine but differs: lost undone updates, renumbered updates,
  shifted coverage vintage, changed float values or dropped stored files.
- A half-restored Book after a failure.

## Approaches

Three were considered; the user picked **A**.

- **A. Zip of the Book's table rows (chosen).** One JSON file per table with every row
  (open, closed, undone), stored files beside them, and a manifest. Restore inserts them in
  one transaction with new row ids. Exact and simple, and easy to test by comparison. Ties the
  format to the schema, handled by recording the schema revision and upgrading old backups
  when the schema changes.
- **B. Replay the history.** Store each update as a Change and replay it through
  `apply_update`, undoing where the original was undone. Reuses the save path, but closures
  still need row-id mapping, original timestamps need special handling, and it is more code
  for the same result.
- **C. Database dump outside the app** (`pg_dump` or the Docker volume). Almost no code,
  but it saves all Books at once, has no button in the app, and needs a matching Postgres setup
  to restore.

## Design

### File format

A zip (deflate) named `<Book name> <YYYY-MM-DD>.pfbook.zip` (the date is the export date;
characters invalid in file names are replaced with `_`). Contents:

```
manifest.json
updates.json
accounts.json
entries.json
tickers.json
blocks.json
importers.json
files/<seq>          one per update that stored a file, the raw uploaded bytes
```

`manifest.json`:

```json
{
  "format": "personal-finance-book-backup",
  "format_version": 1,
  "schema_revision": "0003",
  "exported_at": "2026-12-05T10:00:00+00:00",
  "book": {"id": "...", "name": "...", "created_at": "..."},
  "files": {"updates.json": "<sha256>", "files/7": "<sha256>", ...}
}
```

- `schema_revision` is the Alembic head the exporting app ran (`0003` today).
- `files` lists every other file in the zip with its SHA-256, so corruption is detected.

Each table file is a JSON array of row objects, one per database row of that Book,
ordered by row id, with every column except `book_id`:

- `id` is kept as the row's id in the backup (used only to resolve references inside the
  file; restore assigns new ids).
- `updates` rows carry `seq`, `kind`, `summary`, `created_at`, `as_of`, `undone_at`,
  `file_name`, `importer_row` (an importers `id` from the same file, or null); `file_bytes`
  is not in JSON, it is `files/<seq>`.
- Versioned rows keep `valid_from` and `valid_to` (update `seq`s, unchanged).
- `blocks.origin_update` is a `seq`, unchanged.
- UUIDs (`account_uid`, `importer_uid`) are kept as strings, unchanged.
- `entries.raw` and `importers.routes` are nested JSON as stored.

Encoding, chosen so values come back identical:

- Timestamps with time zone (`created_at`, `undone_at`, `exported_at`): ISO 8601 with offset.
- Naive datetimes (`entries.date`): ISO 8601 without offset, microseconds kept.
- Dates: `YYYY-MM-DD`.
- Floats: Python `json` (shortest repr, exact round trip). NaN/Infinity are written as
  JSON `NaN`/`Infinity` (Python's default) so nothing is lost if one was ever stored.

### Export

`GET /api/books/{book}/backup` returns the zip (`application/zip`, `Content-Disposition`
attachment with the file name above, RFC 5987-encoded like `updates/{seq}/file`).
404 for an unknown Book. It reads all rows in one read-only transaction (repeatable read)
so a concurrent save can't produce an inconsistent backup.

Repository: `BookRepository.export_rows(book_id) -> BackupData` (book row plus every row of
every table, `file_bytes` included). A separate pure module `personal_finance/books/backup.py`
turns `BackupData` into zip bytes (`write_backup`) and zip bytes back into `BackupData`
(`read_backup`), with the checks below. The API layer only wires them.

### Restore

`POST /api/books/restore` (multipart `file`) returns 201 `BookInfo` of the new Book.

1. `read_backup` checks, before touching the database, and raises `BackupInvalid` (a 422 with
   a one-line `detail`) on the first failure:
   - it is a zip and has `manifest.json` with `format` = `personal-finance-book-backup`
     ("This file is not a Book backup.");
   - `format_version` is 1 ("This backup was made by a newer version of the app." for higher);
   - `schema_revision` is in the migration history (an unknown one gets the "newer version"
     message);
   - every file in `files` is present, readable (zip CRC and compression) and its SHA-256
     matches ("The backup is damaged: <name>.");
   - consistency: update `seq`s unique; every `valid_from`, non-null `valid_to` and
     `origin_update` names a `seq` in `updates`, with `valid_to > valid_from`;
     `files/<seq>` exists exactly for updates with a `file_name`.
   - `importer_row` is **not** checked against the file. Undo deletes the rows an update
     added, and `updates.importer_row` has no foreign key. So "add importer, import with it,
     undo the import, undo the importer" leaves an undone import whose `importer_row` names a
     deleted row. That is a real state, not damage. Export writes the id as stored. Restore maps
     ids found in the file and writes **null** for the rest: row ids are renumbered anyway, so a
     dangling id means nothing after a restore. `importer_row` is never read today; it is only
     written by `api/import_routes.py`. (My call.)
2. The repository inserts everything in one transaction (`BookRepository.restore(data)`):
   a new `books` row, then updates, accounts, entries, tickers, blocks, importers, with new
   row ids. `importer_row` is rewritten through the old-id -> new-id map of importers
   (insert importers before updates, or insert updates with null and fix them after; builder's
   choice). On any error the transaction rolls back.
3. The new Book:
   - gets a **new id** (restoring twice, or restoring while the original still exists, gives
     separate Books and never clashes with cached versions keyed by Book id);
   - keeps the backup's **name** as is (names aren't unique) and its **`created_at`**;
   - keeps every `seq`, timestamp, uid and value.
4. The restored latest version is not built during restore: an exact copy of a Book that
   built before builds the same, and a Book whose latest version didn't build (or that has no
   updates) must still restore. Opening it goes through the normal version loading.

Schema changes later: every migration moves the head, so restore accepts any revision in the
migration history and runs the upgrade steps from it to head (a revision without a step passes rows
unchanged). A migration that changes a backed-up table adds a step in `backup.py` from the previous
revision's JSON shape to the new one. A test pins the head revision and the backed-up columns, so a
new migration fails it until someone has checked this.

### UI (Books list, `pages/books`)

- Each Book row gets a "Download backup" icon button (`matIconButton`, icon `download`,
  `aria-label="Download backup"`) next to Rename and Delete. It is a plain link to the
  backup URL (`download` attribute), so the browser handles the file.
- The page header (and the empty state) gets a "Restore from backup" button next to
  "New empty Book": it opens a file picker (`accept=".zip"`), uploads the file, shows
  progress on the button, then navigates to the restored Book. A 422 shows its `detail`
  in the page's existing error style; the list is unchanged.
- `core/api.service.ts` gets `restoreBook(file)`.

### Docs

Update `CLAUDE.md` (API conventions and the Books list in Frontend) and the Books spec's
open question list (backup done; workbook export still open).

## Testing

- **Round trip (the main test)**, on a Book made from `data/demo_data.xlsx` and then given:
  hand edits, an undone update followed by a new one, an importer, an import with a stored
  file, an importer edit, declared and removed coverage, a ticker change, and "add an
  importer, import with it, undo the import, undo the importer" (dangling `importer_row`). Back up,
  restore, then check:
  - `list_updates` equal (seq, kind, summary, created_at, as_of, undone, file_name);
  - `load_content(book, seq)` equal for every non-undone seq (blocks' vintage included);
  - `load_rows` equal apart from row ids, and `update_file` equal for every file;
  - backing up the restored Book gives the same table rows (after mapping row ids, with a
    dangling `importer_row` expected as null) and identical `files/`.
- Restored Book behaves: undo of the latest update works and gives the same content as
  undoing on the original; a new hand edit saves.
- Rejections, each leaving the Book count unchanged: not a zip; zip without manifest;
  wrong `format`; `format_version` 2; unknown/newer `schema_revision`; checksum mismatch;
  missing `files/<seq>`; `valid_to` naming a missing seq.
- Edge cases: an empty Book (no updates); a Book whose only update is undone; entries with
  a time of day and microseconds; `raw` with nested values; a float like `0.1 + 0.2`.
- API: 404 for backup of an unknown Book; content type and file name header; 201 restore.
- Frontend (Vitest): the download link points at the backup URL; restore uploads, navigates
  to the new Book, and shows a 422 `detail`.
- Fictional data only.

## Left to the builder

- Module and function names beyond those given, and how the repository maps ids.
- Whether `export_rows` streams large `file_bytes` or loads them in memory (memory is fine for
  a personal Book).
- Exact button placement and spacing within the existing Books page layout.
