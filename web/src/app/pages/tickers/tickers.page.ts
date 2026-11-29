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
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { MatSortModule, Sort } from '@angular/material/sort';
import { MatTableModule } from '@angular/material/table';
import { ActivatedRoute } from '@angular/router';

import { ApiService } from '../../core/api.service';
import { BookService } from '../../core/book.service';
import { STALE_MESSAGE, TickerRow, TickersList } from '../../core/models';
import { routeParam } from '../../core/route-param';
import { errorMessage } from '../../shared/errors';
import { sortRows } from '../../shared/table-sort';

@Component({
  selector: 'app-tickers-page',
  imports: [
    MatButtonModule,
    MatFormFieldModule,
    MatIconModule,
    MatInputModule,
    MatSortModule,
    MatTableModule,
  ],
  templateUrl: './tickers.page.html',
  styleUrl: './tickers.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class TickersPage {
  private readonly api = inject(ApiService);
  private readonly books = inject(BookService);

  protected readonly bookId = routeParam(inject(ActivatedRoute), 'bookId');
  /** Undefined while loading. */
  protected readonly list = signal<TickersList | undefined>(undefined);
  /** Edited values by ISIN; an ISIN is absent until it is edited. */
  protected readonly edits = signal<Record<string, string>>({});
  protected readonly error = signal<string | null>(null);
  protected readonly stale = signal(false);
  protected readonly saving = signal(false);
  protected readonly columns = ['isin', 'name', 'held', 'ticker'];
  protected readonly sort = signal<Sort>({ active: '', direction: '' });
  protected readonly rows = computed(() =>
    sortRows(this.list()?.tickers ?? [], this.sort(), {
      isin: (t) => t.isin,
      name: (t) => t.name ?? '',
    }),
  );

  /** ISIN -> new ticker (null to remove), for the rows that differ from the loaded ones. */
  private readonly changes = computed(() => {
    const changes: Record<string, string | null> = {};
    for (const row of this.list()?.tickers ?? []) {
      const edited = this.edits()[row.isin];
      if (edited === undefined) {
        continue;
      }
      const value = edited.trim() || null;
      if (value !== (row.yf_name?.trim() || null)) {
        changes[row.isin] = value;
      }
    }
    return changes;
  });
  protected readonly dirty = computed(() => Object.keys(this.changes()).length > 0);

  constructor() {
    this.reload();
    // Closing or reloading the tab with edits asks the browser to confirm.
    const window = inject(DOCUMENT).defaultView;
    const onBeforeUnload = (event: BeforeUnloadEvent) => {
      if (this.hasUnsavedChanges()) {
        event.preventDefault();
        event.returnValue = '';
      }
    };
    window?.addEventListener('beforeunload', onBeforeUnload);
    inject(DestroyRef).onDestroy(() => window?.removeEventListener('beforeunload', onBeforeUnload));
  }

  /** Any ticker differs from its loaded value, both trimmed. */
  hasUnsavedChanges(): boolean {
    return this.dirty();
  }

  protected reload(): void {
    this.api.getTickers(this.bookId).subscribe({
      next: (list) => {
        this.edits.set({});
        this.list.set(list);
      },
      error: (error: unknown) => {
        this.list.set({ base_update: null, tickers: [] });
        this.error.set(errorMessage(error) ?? 'Could not load tickers.');
      },
    });
  }

  protected value(row: TickerRow): string {
    return this.edits()[row.isin] ?? row.yf_name ?? '';
  }

  protected edit(row: TickerRow, value: string): void {
    this.edits.update((edits) => ({ ...edits, [row.isin]: value }));
  }

  protected missing(row: TickerRow): boolean {
    return row.held && !this.value(row).trim();
  }

  protected save(): void {
    if (!this.dirty() || this.saving()) {
      return;
    }
    this.error.set(null);
    this.stale.set(false);
    this.saving.set(true);
    this.api.saveTickers(this.bookId, this.list()?.base_update ?? null, this.changes()).subscribe({
      next: () => {
        this.saving.set(false);
        this.saved();
      },
      error: (error: unknown) => {
        this.saving.set(false);
        if (error instanceof HttpErrorResponse && error.status === 409 && isStale(error)) {
          this.error.set(STALE_MESSAGE);
          this.stale.set(true);
        } else {
          this.error.set(errorMessage(error) ?? 'Could not save.');
        }
      },
    });
  }

  /** The Reload button of a stale error. */
  protected reloadStale(): void {
    this.error.set(null);
    this.stale.set(false);
    this.saved();
  }

  /** After a successful write (or a Reload): show the latest version, then refresh the list. */
  private saved(): void {
    this.books.afterSave(this.bookId).subscribe({ complete: () => this.reload() });
  }
}

function isStale(error: HttpErrorResponse): boolean {
  return (error.error as { detail?: unknown } | null)?.detail === STALE_MESSAGE;
}
