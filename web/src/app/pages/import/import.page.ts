import { DatePipe, DecimalPipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import {
  ChangeDetectionStrategy,
  Component,
  DOCUMENT,
  DestroyRef,
  computed,
  inject,
  signal,
} from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { DateTextCheck } from '../../shared/date-text-check.directive';
import { MatDatepickerModule } from '@angular/material/datepicker';
import { MatCardModule } from '@angular/material/card';
import { MatDialog } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatTableModule } from '@angular/material/table';
import { MatInputModule } from '@angular/material/input';
import { MatSelectModule } from '@angular/material/select';
import { MatSnackBar } from '@angular/material/snack-bar';
import { ActivatedRoute, Router } from '@angular/router';

import { ApiService } from '../../core/api.service';
import { BookService } from '../../core/book.service';
import { FieldError, ImportPreview, ImportersList, STALE_MESSAGE } from '../../core/models';
import { routeParam } from '../../core/route-param';
import { ConfirmDialog } from '../../shared/confirm-dialog.component';
import { provideDayFirstDateAdapter } from '../../shared/day-first-date-adapter';
import { parseIsoDate, toIsoDate } from '../../shared/dates';
import { errorMessage } from '../../shared/errors';

const DEBOUNCE_MS = 400;
export const ROW_LIMIT = 200;

const CASH_COLUMNS = ['date', 'description', 'amount', 'balance'];
const TRADE_COLUMNS = [
  'date',
  'description',
  'type',
  'isin',
  'shares',
  'price',
  'amount',
  'balance',
];

@Component({
  selector: 'app-import-page',
  imports: [
    DatePipe,
    DateTextCheck,
    DecimalPipe,
    MatButtonModule,
    MatCardModule,
    MatDatepickerModule,
    MatFormFieldModule,
    MatIconModule,
    MatInputModule,
    MatSelectModule,
    MatTableModule,
  ],
  providers: [provideDayFirstDateAdapter()],
  templateUrl: './import.page.html',
  styleUrl: './import.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ImportPage {
  private readonly api = inject(ApiService);
  private readonly books = inject(BookService);
  private readonly dialog = inject(MatDialog);
  private readonly snackBar = inject(MatSnackBar);
  private readonly router = inject(Router);

  protected readonly bookId = routeParam(inject(ActivatedRoute), 'bookId');
  protected readonly rowLimit = ROW_LIMIT;

  /** Undefined while loading. */
  protected readonly list = signal<ImportersList | undefined>(undefined);
  protected readonly importerUid = signal('');
  protected readonly file = signal<File | null>(null);
  protected readonly start = signal('');
  protected readonly end = signal('');
  protected readonly startBad = signal(false);
  protected readonly endBad = signal(false);
  protected readonly openings = signal<Record<string, string>>({});
  protected readonly tickers = signal<Record<string, string>>({});

  protected readonly result = signal<ImportPreview | null>(null);
  protected readonly previewing = signal(false);
  protected readonly confirming = signal(false);
  protected readonly error = signal<string | null>(null);
  protected readonly stale = signal(false);
  protected readonly problems = signal<string[]>([]);
  /** True while an input change waits for the debounce, so the shown preview is out of date. */
  protected readonly pending = signal(false);
  protected readonly over = signal(false);

  private timer: ReturnType<typeof setTimeout> | undefined;
  private again = false;
  private readonly shownRows = new WeakMap<object, unknown[]>();

  protected readonly sorted = computed(() =>
    [...(this.list()?.importers ?? [])].sort((a, b) =>
      a.name.localeCompare(b.name, undefined, { sensitivity: 'base' }),
    ),
  );
  protected readonly errors = computed(() => [
    ...(this.result()?.errors ?? []),
    ...this.problems(),
  ]);
  protected readonly confirmLabel = computed(() => {
    const n = (this.result()?.accounts ?? []).reduce((sum, a) => sum + a.row_count, 0);
    if (n === 0) {
      return 'Save empty import';
    }
    return `Import ${n} ${n === 1 ? 'entry' : 'entries'}`;
  });
  protected readonly canConfirm = computed(() => {
    const result = this.result();
    return (
      !!result &&
      !this.previewing() &&
      !this.pending() &&
      !this.confirming() &&
      !this.startBad() &&
      !this.endBad() &&
      this.errors().length === 0 &&
      result.accounts.length > 0 &&
      !result.accounts.some((a) => a.needs_opening_balance)
    );
  });

  constructor() {
    this.loadList(false);
    // A file dropped outside the zone would make the browser open it and leave the page.
    const doc = inject(DOCUMENT);
    const stop = (event: Event) => event.preventDefault();
    doc.addEventListener('dragover', stop);
    doc.addEventListener('drop', stop);
    inject(DestroyRef).onDestroy(() => {
      clearTimeout(this.timer);
      doc.removeEventListener('dragover', stop);
      doc.removeEventListener('drop', stop);
    });
  }

  private loadList(thenPreview: boolean): void {
    this.api.importers(this.bookId).subscribe({
      next: (list) => {
        this.list.set(list);
        if (thenPreview) {
          this.run();
        }
      },
      error: (e: unknown) => {
        this.list.set({ base_update: null, importers: [] });
        this.error.set(errorMessage(e) ?? 'Could not load importers.');
      },
    });
  }

  protected chooseImporter(uid: string): void {
    this.importerUid.set(uid);
    this.resetInputs();
    this.run();
  }

  protected chooseFile(event: Event): void {
    const input = event.target as HTMLInputElement;
    const chosen = input.files?.[0] ?? null;
    input.value = '';
    this.setFile(chosen);
  }

  protected readonly zoneLabel = computed(() => {
    const chosen = this.file();
    return chosen
      ? `Change bank file, ${chosen.name} chosen`
      : 'Drop a bank file here or choose one';
  });

  protected dragLeave(event: DragEvent): void {
    const zone = event.currentTarget as HTMLElement;
    if (event.relatedTarget instanceof Node && zone.contains(event.relatedTarget)) {
      return;
    }
    this.over.set(false);
  }

  protected dragOver(event: DragEvent): void {
    event.preventDefault();
    this.over.set(true);
  }

  protected dropFile(event: DragEvent): void {
    event.preventDefault();
    this.over.set(false);
    const dropped = event.dataTransfer?.files?.[0];
    if (dropped) {
      this.setFile(dropped);
    }
  }

  protected sizeLabel(bytes: number): string {
    if (bytes < 1024) {
      return `${bytes} B`;
    }
    return bytes < 1024 * 1024
      ? `${(bytes / 1024).toFixed(1)} KB`
      : `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  }

  private setFile(file: File | null): void {
    this.file.set(file);
    this.resetInputs();
    this.run();
  }

  private resetInputs(): void {
    this.start.set('');
    this.end.set('');
    this.openings.set({});
    this.tickers.set({});
  }

  protected setStart(value: string): void {
    this.start.set(value);
    this.schedule();
  }

  /** The picker's value: the local date of the ISO string, so it never shifts by time zone. */
  protected readonly startDate = computed(() => (this.start() ? parseIsoDate(this.start()) : null));
  protected readonly endDate = computed(() => (this.end() ? parseIsoDate(this.end()) : null));

  protected setStartDate(date: Date | null): void {
    if (date === null && this.startBad()) {
      return; // unreadable text: keep the last range and wait for a fix
    }
    this.setStart(date ? toIsoDate(date) : '');
  }

  protected setEndDate(date: Date | null): void {
    if (date === null && this.endBad()) {
      return;
    }
    this.setEnd(date ? toIsoDate(date) : '');
  }

  protected setEnd(value: string): void {
    this.end.set(value);
    this.schedule();
  }

  protected setOpening(uid: string, value: string): void {
    this.openings.update((o) => ({ ...o, [uid]: value }));
    this.schedule();
  }

  protected setTicker(isin: string, value: string): void {
    this.tickers.update((t) => ({ ...t, [isin]: value }));
    this.schedule();
  }

  private schedule(): void {
    clearTimeout(this.timer);
    this.pending.set(true);
    this.timer = setTimeout(() => {
      this.timer = undefined;
      this.run();
    }, DEBOUNCE_MS);
  }

  private form(): FormData | null {
    const file = this.file();
    const importer = this.importerUid();
    if (!file || !importer) {
      return null;
    }
    const form = new FormData();
    form.append('file', file);
    form.append('importer_uid', importer);
    const base = this.list()?.base_update;
    if (base !== null && base !== undefined) {
      form.append('base_update', String(base));
    }
    if (this.start()) {
      form.append('start', this.start());
    }
    if (this.end()) {
      form.append('end', this.end());
    }
    const openings: Record<string, number> = {};
    for (const [uid, text] of Object.entries(this.openings())) {
      if (text.trim() !== '' && Number.isFinite(Number(text))) {
        openings[uid] = Number(text);
      }
    }
    if (Object.keys(openings).length) {
      form.append('opening_balances', JSON.stringify(openings));
    }
    const tickers: Record<string, string> = {};
    for (const [isin, name] of Object.entries(this.tickers())) {
      if (name.trim()) {
        tickers[isin] = name.trim();
      }
    }
    if (Object.keys(tickers).length) {
      form.append('tickers', JSON.stringify(tickers));
    }
    return form;
  }

  /** Previews now; while one is in flight the newest inputs wait for it, then run. */
  private run(): void {
    clearTimeout(this.timer);
    this.timer = undefined;
    this.pending.set(false);
    const form = this.form();
    if (!form) {
      this.result.set(null);
      return;
    }
    if (this.previewing()) {
      this.again = true;
      return;
    }
    this.previewing.set(true);
    this.error.set(null);
    this.stale.set(false);
    this.problems.set([]);
    this.api.previewImport(this.bookId, form).subscribe({
      next: (result) => {
        this.previewing.set(false);
        if (this.rerun()) {
          return;
        }
        this.result.set(result);
        if (this.timer === undefined) {
          this.start.set(result.start ?? '');
          this.end.set(result.end ?? '');
        }
      },
      error: (e: unknown) => {
        this.previewing.set(false);
        if (this.rerun()) {
          return;
        }
        this.result.set(null);
        this.fail(e, 'Could not preview the import.');
      },
    });
  }

  private rerun(): boolean {
    if (!this.again) {
      return false;
    }
    this.again = false;
    this.run();
    return true;
  }

  protected hasTrades(rows: { trade: unknown }[]): boolean {
    return rows.some((r) => r.trade !== null);
  }

  /** The shown rows; the same array for the same input, so the table doesn't re-render. */
  protected visibleRows<T extends object>(rows: T[]): T[] {
    let shown = this.shownRows.get(rows) as T[] | undefined;
    if (!shown) {
      shown = rows.slice(0, ROW_LIMIT);
      this.shownRows.set(rows, shown);
    }
    return shown;
  }

  protected rowColumns(rows: { trade: unknown }[]): string[] {
    return this.hasTrades(rows) ? TRADE_COLUMNS : CASH_COLUMNS;
  }

  protected confirm(): void {
    const result = this.result();
    if (!result || !this.canConfirm()) {
      return;
    }
    if (!result.overlaps) {
      this.send(false);
      return;
    }
    const messages = result.accounts
      .map((a) => a.overlap_message)
      .filter((m): m is string => !!m)
      .join('\n');
    this.dialog
      .open(ConfirmDialog, {
        data: {
          title: 'Replace existing entries?',
          message: messages || 'The import overlaps existing coverage or entries.',
          confirmLabel: 'Import',
        },
      })
      .afterClosed()
      .subscribe((confirmed) => {
        if (confirmed === true) {
          this.send(true);
        }
      });
  }

  private send(confirm: boolean): void {
    const form = this.form();
    if (!form) {
      return;
    }
    form.append('confirm', confirm ? 'true' : 'false');
    this.confirming.set(true);
    this.error.set(null);
    this.stale.set(false);
    this.problems.set([]);
    this.api.confirmImport(this.bookId, form).subscribe({
      next: (info) => {
        this.confirming.set(false);
        this.books.afterSave(this.bookId).subscribe({
          complete: () => {
            this.snackBar.open(info.summary, 'Dismiss', { duration: 6000 });
            void this.router.navigate(['/books', this.bookId, 'history']);
          },
        });
      },
      error: (e: unknown) => {
        this.confirming.set(false);
        this.fail(e, 'Could not import.');
      },
    });
  }

  private fail(error: unknown, fallback: string): void {
    if (error instanceof HttpErrorResponse) {
      const detail = (error.error as { detail?: unknown } | null)?.detail;
      if (error.status === 422 && Array.isArray(detail)) {
        this.problems.set(
          (detail as FieldError[]).flatMap((p) => p.msg.split('\n').filter((l) => l.trim())),
        );
        return;
      }
      if (error.status === 409 && detail === STALE_MESSAGE) {
        this.stale.set(true);
        this.error.set('This Book changed since the preview.');
        return;
      }
    }
    this.error.set(errorMessage(error) ?? fallback);
  }

  /** The Reload button of a stale error: fresh base_update, then a new preview. */
  protected reloadStale(): void {
    this.error.set(null);
    this.stale.set(false);
    this.loadList(true);
  }
}
