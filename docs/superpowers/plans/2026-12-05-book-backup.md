# Book backup and restore Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Download a Book as a `.pfbook.zip` backup and restore it as a new, identical Book.

**Architecture:** A pure module `personal_finance/books/backup.py` converts between a `BackupData` value (the Book row, every row of every table, stored files) and zip bytes, with all validity checks. `BookRepository` gains `export_rows` (read everything in one repeatable-read transaction) and `restore` (insert everything in one transaction with new row ids). Two endpoints in `api/books_routes.py` wire them; the Books list page gets a download link per Book and a "Restore from backup" button.

**Tech Stack:** Python 3.13, SQLAlchemy Core, FastAPI, `zipfile`/`json`/`hashlib` (stdlib), Alembic `ScriptDirectory`; Angular 22 + Material, Vitest.

**Spec:** `docs/superpowers/specs/2026-12-05-book-backup-design.md`

## Global Constraints

- Zip file name: `<Book name> <YYYY-MM-DD>.pfbook.zip` (export date; characters invalid in file names replaced with `_`).
- Zip contents: `manifest.json`, `updates.json`, `accounts.json`, `entries.json`, `tickers.json`, `blocks.json`, `importers.json`, `files/<seq>`.
- Manifest: `format` = `"personal-finance-book-backup"`, `format_version` = `1`, `schema_revision` (Alembic head, `"0003"` today), `exported_at`, `book` `{id, name, created_at}`, `files` `{<zip name>: <sha256 hex>}` for every entry except `manifest.json`.
- 422 messages, exact: `"This file is not a Book backup."`, `"This backup was made by a newer version of the app."`, `"The backup is damaged: <name>."` (`<name>` is the zip entry, e.g. `entries.json` or `files/7`).
- Restore: new Book id; keeps name, `created_at`, every `seq`, timestamp, uid and value; rolls back fully on error; never builds a version.
- `importer_row` that names an importers `id` in the file is mapped to the new id; any other value restores as null. `importer_row` is not a consistency check.
- Fictional names only in tests and docs. Run Python tests from the repo root with Postgres up.

## Review Focus

1. **A Book name with `/`, `:`, quotes or non-ASCII** (e.g. `Caja/Ahorro "2026" ñ`): download still works, with `_` in the ASCII fallback name and the real name in `filename*`. Test in Task 3.
2. **A zip with an extra or path-like entry** (`../evil`, `notes.txt`) not listed in the manifest: rejected as damaged, nothing is ever written to disk. Test in Task 1.
3. **Restoring while the original exists, or restoring twice**: separate Books; undoing on the copy leaves the original untouched. Test in Task 3.
4. **Choosing the same file again after a failed restore**: the file input is reset so the second pick still uploads. Test in Task 4.
5. **Uploading a workbook (`.xlsx`, itself a zip) as a backup**: 422 "This file is not a Book backup.", not a 500. Test in Task 1.

---

### Task 1: Backup format (`books/backup.py`)

**Files:**
- Create: `personal_finance/books/backup.py`
- Modify: `personal_finance/db/migrate.py` (add `head_revision`)
- Test: `tests/test_backup.py` (pure, no database)

**Interfaces:**
- Produces:
  - `migrate.head_revision() -> str`: Alembic head via `ScriptDirectory` on the same `script_location` `upgrade` uses.
  - `TABLES: tuple[str, ...] = ("updates", "accounts", "entries", "tickers", "blocks", "importers")` (the backed-up tables from `db/tables.py`, in this order).
  - `@dataclass(frozen=True) class BackupData: book: dict` (`id: UUID`, `name: str`, `created_at: datetime`) `; tables: dict[str, list[dict]]` (table name -> rows, each a dict of every column of that table except `book_id`, and for `updates` also except `file_bytes`, values as Python objects: `UUID`, `date`, `datetime`, `float`, `dict`...) `; files: dict[int, bytes]` (seq -> bytes).
  - `class BackupInvalid(ValueError)`; `str(error)` is the user message.
  - `write_backup(data: BackupData, exported_at: datetime, schema_revision: str) -> bytes`
  - `read_backup(blob: bytes, current_revision: str) -> BackupData`
  - `backup_file_name(name: str, day: date) -> str`
  - `UPGRADES: dict[str, Callable[[dict[str, list[dict]]], dict[str, list[dict]]]] = {}` keyed by the older revision; empty today.

Encoding is driven by `db/tables.py` column types, so new columns are carried without code changes: `DateTime`/`Date` -> `isoformat()` (naive stays naive, aware keeps its offset), `UUID` -> `str`, JSONB and numbers as-is, decoded back by the same types. Rows are written ordered by `id`. JSON via `json.dumps(..., allow_nan=True)` (default) so NaN survives. Reading is entirely in memory (`zipfile.ZipFile(io.BytesIO(blob))`); never `extract`.

- [ ] **Step 1: Write the failing tests** in `tests/test_backup.py`. A helper `sample()` builds a `BackupData` by hand: two updates (seq 1 kind `seed` with a `file_name`, seq 2 undone, `importer_row` = the importer's id), one account, two entries (one `date=datetime(2026, 3, 1, 14, 5, 7, 123456)`, `balance=0.1 + 0.2`, `raw={"a": [1, {"b": None}]}`; one with `balance=float("nan")`), one ticker, one block (`origin_update=1`, `assumed=True`), one importer (`routes={"Card": {"value": "<uuid>"}}`, `valid_to=2`), `files={1: b"\x00xlsx-bytes"}`, `created_at` with `timezone.utc`.
  - `test_round_trip_is_exact`: `read_backup(write_backup(d, now, "0003"), "0003")` equals `d` field by field (compare NaN with `math.isnan`; everything else `assertEqual`), and the types are the same (`datetime` naive stays naive, `UUID` is `UUID`).
  - `test_zip_layout`: names are exactly `manifest.json`, the six `<table>.json`, `files/1`; manifest has `format`, `format_version == 1`, `schema_revision == "0003"`, `book.id`, and `files` with the SHA-256 of every non-manifest entry.
  - `test_not_a_zip`, `test_workbook_is_not_a_backup` (bytes of `data/demo_data.xlsx`), `test_no_manifest`, `test_wrong_format`: each raises `BackupInvalid` with `"This file is not a Book backup."`.
  - `test_newer_format_version` (`format_version` 2) and `test_newer_schema_revision` (`"0099"`): `"This backup was made by a newer version of the app."`.
  - `test_checksum_mismatch` (rewrite `entries.json` with one byte changed, keep manifest): `"The backup is damaged: entries.json."`.
  - `test_missing_file` (drop `files/1` from zip and manifest): `"The backup is damaged: files/1."`; `test_file_without_file_name` (extra `files/2` listed in the manifest for an update with no `file_name`): damaged `files/2`.
  - `test_unlisted_entry`: zip with an extra `../evil` (and separately `notes.txt`) not in manifest: damaged naming that entry.
  - `test_dangling_valid_to`: an account row with `valid_to=9` (no seq 9): `"The backup is damaged: accounts.json."`; same for `origin_update=9` on blocks (`blocks.json`), for `valid_to <= valid_from`, for duplicate update `seq` (`updates.json`), and for a row with a missing or extra column.
  - `test_dangling_importer_row_is_accepted`: `importer_row=999` reads back unchanged (mapping happens on restore).
  - `test_file_name`: `backup_file_name('Caja/Ahorro "2026": ñ', date(2026, 12, 5)) == 'Caja_Ahorro _2026__ ñ 2026-12-05.pfbook.zip'` (replace `\/:*?"<>|` and control characters with `_`).
  - `test_head_revision`: `head_revision() == "0003"`.
  To build tampered zips, write a small helper that reopens the zip and rewrites chosen entries/manifest.

- [ ] **Step 2: Run them to verify they fail**
  Run: `uv run python -m unittest tests.test_backup -v`
  Expected: ImportError on `personal_finance.books.backup`.

- [ ] **Step 3: Implement `backup.py` and `head_revision`.** Check order in `read_backup`: zip + manifest + `format` -> versions -> entry set equals manifest `files` keys (plus `manifest.json`) and all six table files are listed -> checksums -> parse and decode tables (column set must equal the expected set for `schema_revision`; apply `UPGRADES` chain if older) -> consistency. The first failure raises.

- [ ] **Step 4: Run them to verify they pass**
  Run: `uv run python -m unittest tests.test_backup -v`
  Expected: all pass.

- [ ] **Step 5: Commit**
  `git add personal_finance/books/backup.py personal_finance/db/migrate.py tests/test_backup.py && git commit -m "Book backup format: write and read a checked zip"`

---

### Task 2: Repository export and restore

**Files:**
- Modify: `personal_finance/books/repository.py`
- Test: `tests/test_backup_repository.py`

**Interfaces:**
- Consumes: `BackupData`, `TABLES` from Task 1.
- Produces:
  - `BookRepository.export_rows(book_id: UUID) -> BackupData`: one connection with `isolation_level="REPEATABLE READ"`; `BookNotFound` for an unknown Book; every row of each table in `TABLES` for the Book, ordered by `id`, minus `book_id` (and `file_bytes` moved into `files` keyed by `seq`).
  - `BookRepository.restore(data: BackupData) -> BookRow`: one `engine.begin()` transaction: insert a `books` row with `uuid4()`, `data.book["name"]`, `data.book["created_at"]`; insert importers first with `.returning(id, sort_by_parameter_order=True)` to build old id -> new id; then updates (`file_bytes` from `data.files`, `importer_row` mapped or null); then accounts, entries, tickers, blocks (dropping each row's old `id`). Returns `self._book(conn, new_id)`.

- [ ] **Step 1: Write the failing tests** (`reset_database()` in `setUpClass`, a `BookRepository` on the test URL, as in `tests/test_repository.py`). Build a Book with `apply_update` directly from `tests/book_fixtures` content: seed with `file=("seed.xlsx", b"bytes")`, an importer added in update 2, an import update 3 with `importer_row` = that importer's row id and a file, then undo 3 and undo 2 (leaves a dangling `importer_row`), then update 4 that closes an entry.
  - `test_export_contains_every_row`: `export_rows` returns 4 updates (two `undone_at` set), closed rows with `valid_to`, `files == {1: b"bytes", 3: <import bytes>}`.
  - `test_restore_is_identical`: `restore(export_rows(book))` -> new id != original id, same name and `created_at`; `list_updates` equal; `load_content(new, seq) == load_content(old, seq)` for each non-undone seq with `account_uid`s unchanged; `update_file` equal for seq 1 and 3; `load_rows` equal after replacing row ids by their position.
  - `test_dangling_importer_row_restores_as_null`: the restored update 3 has `importer_row` null (read `tables.updates` directly); a non-dangling one (add a fresh importer + import Book) maps to the restored importer's new id.
  - `test_restore_rolls_back`: a `BackupData` whose entries row has `account_uid=None` (NOT NULL violation) raises and `list_books()` count is unchanged.
  - `test_restore_empty_book`: a Book with no updates, and a Book whose only update is undone, each export and restore (`latest_update is None`, the undone update still listed).
  - `test_export_unknown_book`: `BookNotFound`.

- [ ] **Step 2: Run them to verify they fail**
  Run: `uv run python -m unittest tests.test_backup_repository -v`
  Expected: AttributeError `export_rows`.

- [ ] **Step 3: Implement `export_rows` and `restore`.**

- [ ] **Step 4: Run them to verify they pass**, plus `uv run python -m unittest tests.test_repository -v` (unchanged behaviour).

- [ ] **Step 5: Commit** `git commit -m "Repository: export every row of a Book and restore it as a new Book"`

---

### Task 3: API endpoints and the full round trip

**Files:**
- Modify: `personal_finance/api/books_routes.py`, `personal_finance/api/main.py` (handler for `BackupInvalid` -> 422 `{"detail": str(exc)}`), `CLAUDE.md`
- Test: `tests/test_backup_api.py`

**Interfaces:**
- Consumes: Tasks 1-2.
- Produces:
  - `GET /api/books/{book_id}/backup` -> `Response(zip, media_type="application/zip")` with `Content-Disposition` built like `update_file` (ASCII fallback with `_`, `filename*=UTF-8''<quoted>`) from `backup_file_name(book.name, date.today())`; `exported_at=datetime.now(timezone.utc)`, `schema_revision=head_revision()`. 404 via `BookNotFound`.
  - `POST /api/books/restore` (multipart `file: UploadFile`) -> 201 `BookInfo`. Register this route before `/books/{book_id}` patterns are matched (it is a POST, so only `POST /books` and `POST /books/from-workbook` matter; keep it next to them). `read_backup(data, head_revision())` then `repo.restore`.
  - Extract the content-disposition code into one helper `_attachment(file_name: str) -> str` used by both `update_file` and `backup`.

- [ ] **Step 1: Write the failing tests** (TestClient as in `tests/test_import_api.py`, with `offline_prices` setUpModule). One `setUpClass` builds the rich Book through the API: `POST /api/books/from-workbook` with `data/demo_data.xlsx`; an account edit (`PATCH accounts/{uid}`); an entries edit then undo, then another entries edit; `PUT tickers` with one more fictional ticker; add an importer and run `POST imports` with a fixture from `tests/import_fixtures.py` (follow the calls in `tests/test_import_api.py`); edit that importer; declare coverage on an account (`POST accounts/{uid}/coverage` with `confirm`) and remove a later block (`coverage/remove`); then a second importer, an import with it, undo that import and undo the importer (dangling `importer_row`).
  - `test_round_trip`: `GET backup` -> 200, `application/zip`; `POST restore` with it -> 201, a new id, same name. `GET updates` equal; for every non-undone seq, `GET versions/{seq}/accounts`, `.../coverage` and `.../entries?account=` for each account are equal between original and restored; `GET updates/{seq}/file` bytes equal for every update with a file; `GET importers` equal (including `base_update`).
  - `test_backup_of_restored_matches`: back up the restored Book and `read_backup` both zips: `book` equal except `id`; each table equal after replacing `id`s with positions and mapping `importer_row` by position (the dangling one expected null in the second); `files` equal.
  - `test_restored_is_independent` (Review Focus 3): restore twice -> two different ids; undo the latest update on one copy -> the original's `GET updates` unchanged; a new tickers save on the copy returns 201.
  - `test_file_name_header` (Review Focus 1): rename a Book to `Caja/Ahorro "2026" ñ`; header has `filename="Caja_Ahorro _2026_ _ <today>.pfbook.zip"` and `filename*=UTF-8''` with `%C3%B1`.
  - `test_restore_rejects`: posting the workbook -> 422 `{"detail": "This file is not a Book backup."}`; a backup with one byte changed in `entries.json` -> 422 damaged; Book count unchanged after both.
  - `test_backup_unknown_book`: 404.

- [ ] **Step 2: Run them to verify they fail**
  Run: `uv run python -m unittest tests.test_backup_api -v`
  Expected: 404/405 on the new routes.

- [ ] **Step 3: Implement the routes and the handler.**

- [ ] **Step 4: Run them and the whole suite**
  Run: `uv run python -m unittest discover tests`
  Expected: all pass.

- [ ] **Step 5: Update `CLAUDE.md`**: in API conventions add `backup` (GET `/api/books/{book}/backup`) and `restore` (POST `/api/books/restore`) to the Book management list, with one sentence on the format (`books/backup.py`: zip of every row plus stored files, manifest with schema revision and checksums; restore is a new Book with new row ids, dangling `importer_row` becomes null; a migration that changes a backed-up table must add an `UPGRADES` step), and add `BackupInvalid` to the 422 list.

- [ ] **Step 6: Commit** `git commit -m "API: download a Book backup and restore one"`

---

### Task 4: Books page buttons

**Files:**
- Modify: `web/src/app/core/api.service.ts`, `web/src/app/pages/books/books.page.ts`, `.html`, `.scss`, `docs/specs/2026-11-28-books-design.md` (open questions: note backup done in `docs/superpowers/specs/2026-12-05-book-backup-design.md`; workbook export still open), `CLAUDE.md` (Frontend: Books list has download backup and "Restore from backup")
- Test: `web/src/app/pages/books/books.page.spec.ts`

**Interfaces:**
- Consumes: the two endpoints from Task 3.
- Produces: `ApiService.restoreBook(file: File): Observable<BookInfo>` (FormData `file`, POST `/api/books/restore`); `BooksPage.backupUrl(book: BookInfo): string` = `/api/books/${book.id}/backup`; `BooksPage.restore(input: HTMLInputElement)`; `restoring = signal(false)`.

- [ ] **Step 1: Write the failing tests** in `books.page.spec.ts`:
  - `it('links each Book to its backup')`: each `tr.book-row` has `a.backup` with `href` ending `/api/books/a/backup`, a `download` attribute and `aria-label="Download backup"`.
  - `it('restores a backup and opens the new Book')`: dispatch `change` on `input.restore-file` with a `File`; expect one POST to `/api/books/restore` whose body is FormData with `file`; flush a `BookInfo` with `latest_update: 3`; `Router.navigateByUrl` called with `/books/<id>/overview`.
  - `it('shows the reason a restore failed and allows picking the same file again')` (Review Focus 4): flush 422 `{detail: 'This file is not a Book backup.'}`; `.error` shows that text; the input's `value` is `''`; the button is enabled again.
  - `it('offers restore on the empty state')`: with `[]`, a "Restore from backup" button is present.

- [ ] **Step 2: Run them to verify they fail**
  Run: `cd web && fnm exec --using=24 -- npx.cmd ng test --watch=false`
  Expected: the four new tests fail.

- [ ] **Step 3: Implement.** Template: in the actions cell, before Rename, `<a matIconButton class="backup" [href]="backupUrl(book)" download aria-label="Download backup"><mat-icon>download</mat-icon></a>`. In the header and the empty state, before "New empty Book": `<button matButton type="button" class="restore" [disabled]="restoring()" (click)="fileInput.click()"><mat-icon>upload</mat-icon>Restore from backup</button>`, and once on the page a hidden `<input #fileInput type="file" accept=".zip" class="restore-file visually-hidden" (change)="restore(fileInput)">`. `restore` takes the first file, sets `restoring`, clears `error`, calls `restoreBook`, on success navigates with `this.link(book)`, on error sets `errorMessage(error) ?? 'Could not restore.'`; in both cases resets `input.value = ''` and `restoring` to false.

- [ ] **Step 4: Run the tests and the build**
  Run: `cd web && fnm exec --using=24 -- npx.cmd ng test --watch=false && fnm exec --using=24 -- npm.cmd run build`
  Expected: all pass, build succeeds.

- [ ] **Step 5: Check in the running app** (`uv run personal-finance` with a Book from `data/demo_data.xlsx`): download a backup, restore it, open the copy, compare History and Overview with the original, undo on the copy; restore the workbook file and see the message. Both themes, keyboard only (the download link and restore button are reachable with Tab).

- [ ] **Step 6: Commit** `git commit -m "Books page: download a backup and restore one"`
