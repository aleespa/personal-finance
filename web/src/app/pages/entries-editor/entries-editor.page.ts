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
import { MatDialog } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatIconModule } from '@angular/material/icon';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { AgGridAngular } from 'ag-grid-angular';
import type { CellFocusedEvent, ColDef, RowClassRules } from 'ag-grid-community';

import { ApiService } from '../../core/api.service';
import { BookService } from '../../core/book.service';
import {
  AccountEntries,
  EntryIn,
  EntryOut,
  FieldError,
  STALE_MESSAGE,
  TradeIn,
} from '../../core/models';
import { routeParam } from '../../core/route-param';
import { ThemeService } from '../../core/theme.service';
import { ConfirmDialog } from '../../shared/confirm-dialog.component';
import { parseIsoDate, toIsoDate, toNaiveIso } from '../../shared/dates';
import { provideDayFirstDateAdapter } from '../../shared/day-first-date-adapter';
import { errorMessage } from '../../shared/errors';
import {
  formatDmy,
  formatIsoDate,
  moneyFormat,
} from '../../shared/format';
import { gridTheme } from '../../shared/grid-theme';

/** One editable row. Trade fields are blank (''/null) on a plain balance entry. */
interface Row {
  /** Stable client key: `e<id>` for a loaded entry, `n<counter>` for a new one. */
  key: string;
  /** Null for a new entry. */
  id: number | null;
  /** Naive ISO datetime, as loaded or as typed. */
  date: string;
  balance: number | null;
  description: string;
  type: string;
  isin: string;
  name: string;
  shares: number | null;
  price: number | null;
  amount: number | null;
}

type Field = Exclude<keyof Row, 'key' | 'id'>;

/** What the grid shows for a row. */
interface ViewRow extends Row {
  change: number | null;
  edited: boolean;
  selected: boolean;
  /** Messages by column id ('row' for the row as a whole). */
  errors: Record<string, string[]>;
}

const TRADE_FIELDS = ['type', 'isin', 'name', 'shares', 'price', 'amount'] as const;
const FIELDS: readonly Field[] = ['date', 'balance', 'description', ...TRADE_FIELDS];
const TRADE_TYPES = ['Buy', 'Sell'];

const LABELS: Record<string, string> = {
  date: 'Date',
  balance: 'Balance',
  change: 'Change',
  description: 'Description',
  type: 'Buy/sell',
  isin: 'ISIN',
  name: 'Name',
  shares: 'Shares',
  price: 'Price',
  amount: 'Amount',
};

const dash = '—';
const plainNumber = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 6 });

function fromEntry(entry: EntryOut): Row {
  const trade = entry.trade;
  return {
    key: `e${entry.id}`,
    id: entry.id,
    date: entry.date,
    balance: entry.balance,
    description: entry.description ?? '',
    type: trade?.type ?? '',
    isin: trade?.isin ?? '',
    name: trade?.name ?? '',
    shares: trade?.shares ?? null,
    price: trade?.price ?? null,
    amount: trade?.amount ?? null,
  };
}

function hasTrade(row: Row): boolean {
  return TRADE_FIELDS.some((f) => row[f] !== '' && row[f] !== null);
}

function toEntry(row: Row): EntryIn {
  const entry: EntryIn = {
    date: row.date,
    // Blank numbers go as null so the server names the field.
    balance: row.balance as number,
    description: row.description.trim() || null,
    trade: hasTrade(row)
      ? ({
          isin: row.isin.trim(),
          name: row.name,
          type: row.type,
          shares: row.shares,
          price: row.price,
          amount: row.amount,
        } as TradeIn)
      : null,
  };
  return row.id === null ? entry : { id: row.id, ...entry };
}

/** The day part of a naive ISO datetime. */
const day = (date: string) => date.slice(0, 10);

/**
 * Where a row dated `date` goes in a newest-first list: before every row
 * dated on or before it, so it ends up last of its date when saved.
 */
function insertAt(rows: Row[], date: string): number {
  const index = rows.findIndex((r) => r.date <= date);
  return index === -1 ? rows.length : index;
}

/** Edits one account's entries, newest first; saves the whole list as one update. */
@Component({
  selector: 'app-entries-editor-page',
  imports: [
    AgGridAngular,
    DateTextCheck,
    MatButtonModule,
    MatDatepickerModule,
    MatFormFieldModule,
    MatIconModule,
    MatInputModule,
    RouterLink,
  ],
  providers: [provideDayFirstDateAdapter()],
  templateUrl: './entries-editor.page.html',
  styleUrl: './entries-editor.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class EntriesEditorPage {
  private readonly api = inject(ApiService);
  private readonly books = inject(BookService);
  private readonly dialog = inject(MatDialog);

  private readonly route = inject(ActivatedRoute);
  protected readonly bookId = routeParam(this.route, 'bookId');
  private readonly uid = routeParam(this.route, 'uid');

  /** Undefined while loading. */
  protected readonly data = signal<AccountEntries | undefined>(undefined);
  /** Rows as loaded, by key. */
  private readonly loaded = signal<Map<string, Row>>(new Map());
  /** Loaded keys in display order. */
  private readonly loadedOrder = signal<string[]>([]);
  /** The rows being edited, newest first. */
  private readonly rows = signal<Row[]>([]);
  private readonly selectedKey = signal<string | null>(null);
  /** Field errors from the last save, by row key then column. */
  private readonly fieldErrors = signal<Map<string, Record<string, string[]>>>(new Map());
  /** Messages not tied to a row. */
  protected readonly formErrors = signal<string[]>([]);
  protected readonly stale = signal(false);
  protected readonly saving = signal(false);
  /** Typed Yahoo tickers for ISINs the Book doesn't know yet. */
  protected readonly newTickers = signal<Record<string, string>>({});
  /** The "balance from amount" input. */
  protected readonly amount = signal<number | null>(null);
  private counter = 0;
  /** YYYY-MM-DD, or '' for "up to the latest entry". */
  protected readonly coveredTo = signal('');
  protected readonly fromBad = signal(false);
  protected readonly toBad = signal(false);
  protected readonly coveredFrom = signal('');
  /** Messages under the coverage inputs, by field. */
  protected readonly coverageErrors = signal<Record<string, string[]>>({});

  protected readonly coverageLine = computed(() => {
    const blocks = this.data()?.blocks ?? [];
    const through = this.data()?.covered_through;
    if (blocks.length === 0 || !through) {
      return 'Not covered yet';
    }
    const sorted = [...blocks].sort((a, b) => a.start.localeCompare(b.start));
    let gaps = 0;
    let end = sorted[0].end;
    for (const block of sorted.slice(1)) {
      if (block.start > addDay(end)) {
        gaps++;
      }
      if (block.end > end) {
        end = block.end;
      }
    }
    const n = sorted.length;
    return (
      `Covered ${formatDmy(sorted[0].start)} – ${formatDmy(through)}, ${n} ${n === 1 ? 'block' : 'blocks'}` +
      (gaps ? `, ${gaps} ${gaps === 1 ? 'gap' : 'gaps'}` : '')
    );
  });

  /**
   * Investment accounts take trades; another account shows them too when it
   * already has some (kept after a type change).
   */
  protected readonly showTrades = computed(() => {
    const data = this.data();
    return data?.account.type === 'Investment' || (data?.entries.some((e) => e.trade) ?? false);
  });

  /**
   * Loaded rows whose order among the other loaded rows of their date changed,
   * as the server groups them. Rows with a new date count as edited anyway, so
   * they're left out and don't make their neighbours look moved.
   */
  private readonly moved = computed(() => {
    const loaded = this.loaded();
    const position = new Map(this.loadedOrder().map((key, i) => [key, i]));
    const groups = new Map<string, string[]>();
    for (const row of this.rows()) {
      if (loaded.get(row.key)?.date === row.date) {
        groups.set(row.date, [...(groups.get(row.date) ?? []), row.key]);
      }
    }
    const moved = new Set<string>();
    for (const current of groups.values()) {
      const original = [...current].sort((a, b) => position.get(a)! - position.get(b)!);
      current.forEach((key, i) => original[i] !== key && moved.add(key));
    }
    return moved;
  });

  private isEdited(row: Row): boolean {
    const before = this.loaded().get(row.key);
    return !before || this.moved().has(row.key) || FIELDS.some((f) => before[f] !== row[f]);
  }

  protected readonly view = computed<ViewRow[]>(() => {
    const rows = this.rows();
    const errors = this.fieldErrors();
    const selected = this.selectedKey();
    return rows.map((row, i) => {
      const older = rows[i + 1];
      return {
        ...row,
        change:
          older && row.balance !== null && older.balance !== null
            ? row.balance - older.balance
            : null,
        edited: this.isEdited(row),
        selected: row.key === selected,
        errors: errors.get(row.key) ?? {},
      };
    });
  });

  protected readonly counts = computed(() => {
    const view = this.view();
    const added = view.filter((r) => r.id === null).length;
    const changed = view.filter((r) => r.id !== null && r.edited).length;
    const deleted = this.loaded().size - (view.length - added);
    return { added, changed, deleted };
  });

  /** Typed tickers for unknown ISINs, trimmed; blanks left out. */
  private readonly typedTickers = computed(() => {
    const typed = this.newTickers();
    return Object.fromEntries(
      this.unknownIsins()
        .map((isin) => [isin, typed[isin]?.trim() ?? ''])
        .filter(([, yf]) => yf !== ''),
    ) as Record<string, string>;
  });

  private readonly entriesChanged = computed(() => {
    const { added, changed, deleted } = this.counts();
    return added + changed + deleted > 0;
  });

  hasUnsavedChanges(): boolean {
    return (
      this.entriesChanged() ||
      this.coveredTo() !== '' ||
      this.coveredFrom() !== '' ||
      Object.keys(this.typedTickers()).length > 0
    );
  }

  protected readonly summary = computed(() => {
    const { added, changed, deleted } = this.counts();
    const tickers = Object.keys(this.typedTickers()).length;
    const coverage = this.coveredTo() !== '' || this.coveredFrom() !== '';
    const parts = [
      coverage ? 'coverage' : '',
      added ? `${added} added` : '',
      changed ? `${changed} changed` : '',
      deleted ? `${deleted} deleted` : '',
      tickers ? `${tickers} ${tickers === 1 ? 'ticker' : 'tickers'}` : '',
    ].filter(Boolean);
    return parts.length ? `Unsaved: ${parts.join(', ')}` : 'No unsaved changes';
  });

  /** ISINs used by trades that have no ticker yet, in display order. */
  protected readonly unknownIsins = computed(() => {
    const known = this.data()?.tickers ?? {};
    const isins = this.rows()
      .filter(hasTrade)
      .map((r) => r.isin.trim())
      .filter((isin) => isin !== '' && !(isin in known));
    return [...new Set(isins)];
  });

  protected readonly selectedIndex = computed(() => {
    const key = this.selectedKey();
    return key === null ? -1 : this.rows().findIndex((r) => r.key === key);
  });
  protected readonly selectedRow = computed(() => this.rows()[this.selectedIndex()] ?? null);
  protected readonly canMoveUp = computed(() => this.canSwap(this.selectedIndex(), -1));
  protected readonly canMoveDown = computed(() => this.canSwap(this.selectedIndex(), 1));
  /** A Buy or Sell with an amount fills the balance from its own amount. */
  protected readonly selectedTrade = computed(() => {
    const row = this.selectedRow();
    return row !== null && TRADE_TYPES.includes(row.type) && row.amount !== null;
  });

  /** The grid's error messages, in display order, for the list above it. */
  protected readonly errorList = computed(() =>
    this.view().flatMap((row) =>
      Object.entries(row.errors).flatMap(([column, messages]) =>
        messages.map((msg) => {
          const where = column === 'row' ? '' : `, ${LABELS[column] ?? column}`;
          return `${formatIsoDate(day(row.date))}${where}: ${msg}`;
        }),
      ),
    ),
  );

  protected readonly gridTheme = gridTheme(inject(ThemeService));
  protected readonly getRowId = (p: { data: ViewRow }) => p.data.key;
  protected readonly rowClassRules: RowClassRules<ViewRow> = {
    edited: (p) => p.data?.edited === true,
    selected: (p) => p.data?.selected === true,
    'row-error': (p) => (p.data?.errors['row']?.length ?? 0) > 0,
  };
  protected readonly defaultColDef: ColDef<ViewRow> = {
    resizable: true,
    sortable: false,
    flex: 1,
    minWidth: 110,
    cellClassRules: {
      'cell-error': (p) => (p.data?.errors[p.colDef.colId ?? '']?.length ?? 0) > 0,
    },
    tooltipValueGetter: (p) =>
      p.data?.errors[(p.colDef as ColDef | undefined)?.colId ?? '']?.join(' '),
  };

  /** The account's currency; trades are counted in pounds, so an account with trades shows pounds. */
  private readonly currency = computed(() => {
    const data = this.data();
    return !data || data.entries.some((e) => e.trade) ? 'GBP' : data.account.currency;
  });

  protected readonly columns = computed<ColDef<ViewRow>[]>(() => {
    const format = moneyFormat(this.currency());
    const editable = (field: Field, extra: ColDef<ViewRow>): ColDef<ViewRow> => ({
      colId: field,
      headerName: LABELS[field],
      editable: true,
      valueGetter: (p) => p.data?.[field] ?? null,
      valueSetter: (p) => {
        if (p.data) {
          this.update(p.data.key, field, p.newValue);
        }
        return false; // the row data is rebuilt from the signals
      },
      ...extra,
    });
    const money = (field: Field): ColDef<ViewRow> =>
      editable(field, {
        type: 'rightAligned',
        cellClass: 'amount',
        cellEditor: 'agNumberCellEditor',
        valueFormatter: (p) => (typeof p.value === 'number' ? format.exact(p.value) : dash),
      });
    const text = (field: Field, minWidth = 110): ColDef<ViewRow> =>
      editable(field, { cellEditor: 'agTextCellEditor', minWidth });

    const columns: ColDef<ViewRow>[] = [
      editable('date', {
        cellEditor: 'agDateStringCellEditor',
        valueGetter: (p) => (p.data ? day(p.data.date) : null),
        valueFormatter: (p) => (typeof p.value === 'string' ? formatIsoDate(p.value) : dash),
        minWidth: 130,
      }),
      money('balance'),
      {
        colId: 'change',
        headerName: LABELS['change'],
        valueGetter: (p) => p.data?.change ?? null,
        valueFormatter: (p) => (typeof p.value === 'number' ? format.signedExact(p.value) : ''),
        type: 'rightAligned',
        cellClass: 'amount',
        cellClassRules: {
          gain: (p) => typeof p.value === 'number' && p.value > 0,
          loss: (p) => typeof p.value === 'number' && p.value < 0,
        },
      },
      text('description', 180),
    ];
    if (this.showTrades()) {
      const number = (field: Field): ColDef<ViewRow> =>
        editable(field, {
          type: 'rightAligned',
          cellClass: 'amount',
          cellEditor: 'agNumberCellEditor',
          valueFormatter: (p) => (typeof p.value === 'number' ? plainNumber.format(p.value) : ''),
        });
      columns.push(
        editable('type', {
          cellEditor: 'agSelectCellEditor',
          cellEditorParams: { values: ['', ...TRADE_TYPES] },
          minWidth: 100,
        }),
        text('isin', 140),
        text('name', 160),
        number('shares'),
        number('price'),
        money('amount'),
      );
    }
    return columns;
  });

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

  /** Loads the latest entries, dropping any edits. */
  protected reload(): void {
    this.api.getEntries(this.bookId, this.uid).subscribe({
      next: (data) => {
        const rows = data.entries.map(fromEntry).reverse();
        this.data.set(data);
        this.loaded.set(new Map(rows.map((r) => [r.key, r])));
        this.loadedOrder.set(rows.map((r) => r.key));
        this.rows.set(rows);
        this.selectedKey.set(null);
        this.fieldErrors.set(new Map());
        this.formErrors.set([]);
        this.stale.set(false);
        this.newTickers.set({});
        this.amount.set(null);
        this.coveredTo.set('');
        this.coveredFrom.set('');
        this.coverageErrors.set({});
      },
      error: (error: unknown) => {
        this.formErrors.set([errorMessage(error) ?? 'Could not load the entries.']);
      },
    });
  }

  /** Sets one field of a row (the grid's cell edits land here). */
  protected update(key: string, field: string, value: unknown): void {
    const rows = this.rows();
    const index = rows.findIndex((r) => r.key === key);
    if (index === -1 || !FIELDS.includes(field as Field)) {
      return;
    }
    const row = rows[index];
    const next = { ...row };
    switch (field as Field) {
      case 'date': {
        const typed = typeof value === 'string' ? value : '';
        const stored = this.loaded().get(key)?.date;
        if (stored !== undefined && typed === day(stored)) {
          next.date = stored; // back to the loaded day: keep its stored time
        } else if (!/^\d{4}-\d{2}-\d{2}$/.test(typed) || typed === day(row.date)) {
          return; // a blank or unchanged day keeps the date and time
        } else {
          next.date = toNaiveIso(parseIsoDate(typed));
        }
        break;
      }
      case 'balance':
      case 'shares':
      case 'price':
      case 'amount':
        next[field as 'balance'] = toNumber(value);
        break;
      default:
        next[field as 'description'] = value == null ? '' : String(value);
    }
    const others = rows.filter((r) => r.key !== key);
    if (next.date === row.date) {
      others.splice(index, 0, next);
    } else if (next.date === this.loaded().get(key)?.date) {
      // Back on its loaded date: back to its loaded place among that date's rows.
      others.splice(this.loadedPlace(others, next), 0, next);
    } else {
      // A new date moves the entry to the end of that date.
      others.splice(insertAt(others, next.date), 0, next);
    }
    this.rows.set(others);
    this.clearError(key, field);
  }

  /** Where a loaded row returning to its loaded date goes: after the rows that were newer. */
  private loadedPlace(rows: Row[], row: Row): number {
    const order = this.loadedOrder();
    const mine = order.indexOf(row.key);
    const index = rows.findIndex(
      (r) => r.date < row.date || (r.date === row.date && order.indexOf(r.key) > mine),
    );
    return index === -1 ? rows.length : index;
  }

  /** The picker's value for a stored YYYY-MM-DD string (a local date, never shifted). */
  protected asDate(value: string): Date | null {
    return value ? parseIsoDate(value) : null;
  }

  // Stable Date objects: a new one per change detection would rewrite the typed text.
  protected readonly coveredFromDate = computed(() => this.asDate(this.coveredFrom()));
  protected readonly coveredToDate = computed(() => this.asDate(this.coveredTo()));

  /** An unreadable typed date (null) keeps the last good value; saving waits for a fix. */
  protected setCoveredFrom(date: Date | null): void {
    if (date !== null || !this.fromBad()) {
      this.coveredFrom.set(this.iso(date));
    }
  }

  protected setCoveredTo(date: Date | null): void {
    if (date !== null || !this.toBad()) {
      this.coveredTo.set(this.iso(date));
    }
  }

  protected iso(date: Date | null): string {
    return date ? toIsoDate(date) : '';
  }

  protected select(key: string | null): void {
    this.selectedKey.set(key);
  }

  protected onCellFocused(event: CellFocusedEvent<ViewRow>): void {
    if (event.rowPinned == null && typeof event.rowIndex === 'number') {
      this.select(this.rows()[event.rowIndex]?.key ?? null);
    }
  }

  /** Adds an entry dated today with the latest balance, last of its date. */
  protected add(): void {
    const now = new Date();
    const row: Row = {
      key: `n${++this.counter}`,
      id: null,
      date: toNaiveIso(new Date(now.getFullYear(), now.getMonth(), now.getDate())),
      balance: this.rows()[0]?.balance ?? 0,
      description: '',
      type: '',
      isin: '',
      name: '',
      shares: null,
      price: null,
      amount: null,
    };
    const rows = [...this.rows()];
    rows.splice(insertAt(rows, row.date), 0, row);
    this.rows.set(rows);
    this.selectedKey.set(row.key);
  }

  protected deleteSelected(): void {
    const key = this.selectedKey();
    this.rows.set(this.rows().filter((r) => r.key !== key));
    this.selectedKey.set(null);
  }

  private canSwap(index: number, offset: -1 | 1): boolean {
    const rows = this.rows();
    const other = rows[index + offset];
    return index !== -1 && other !== undefined && other.date === rows[index].date;
  }

  /** Moves the selected row up (later in its day) or down, within its date. */
  protected move(offset: -1 | 1): void {
    const index = this.selectedIndex();
    if (!this.canSwap(index, offset)) {
      return;
    }
    const rows = [...this.rows()];
    [rows[index], rows[index + offset]] = [rows[index + offset], rows[index]];
    this.rows.set(rows);
  }

  /** Balance = the previous (older) entry's balance + the amount; a trade uses its own amount. */
  protected balanceFromAmount(): void {
    const row = this.selectedRow();
    if (!row) {
      return;
    }
    let amount = this.amount();
    if (this.selectedTrade()) {
      amount = row.type === 'Buy' ? -(row.amount as number) : (row.amount as number);
    }
    if (amount === null) {
      return;
    }
    const previous = this.rows()[this.selectedIndex() + 1]?.balance ?? 0;
    this.update(row.key, 'balance', Math.round((previous + amount) * 100) / 100);
  }

  protected onAmountInput(event: Event): void {
    this.amount.set(toNumber((event.target as HTMLInputElement).value));
  }

  protected onTickerInput(isin: string, event: Event): void {
    this.newTickers.update((t) => ({ ...t, [isin]: (event.target as HTMLInputElement).value }));
  }

  protected save(): void {
    const data = this.data();
    if (!data || this.saving()) {
      return;
    }
    const sent = [...this.rows()].reverse(); // oldest first
    const typed = this.newTickers();
    const newTickers = Object.fromEntries(
      this.unknownIsins().map((isin) => [isin, typed[isin]?.trim() || null]),
    );
    // With only tickers typed, the entries endpoint would have nothing to save.
    const coverage = {
      ...(this.coveredFrom() && data.blocks.length === 0
        ? { covered_from: this.coveredFrom() }
        : {}),
      ...(this.coveredTo() ? { covered_to: this.coveredTo() } : {}),
    };
    const request =
      this.entriesChanged() || Object.keys(coverage).length > 0
        ? this.api.saveEntries(
            this.bookId,
            this.uid,
            data.base_update,
            sent.map(toEntry),
            newTickers,
            coverage,
          )
        : this.api.saveTickers(this.bookId, data.base_update, this.typedTickers());
    this.saving.set(true);
    this.fieldErrors.set(new Map());
    this.formErrors.set([]);
    this.coverageErrors.set({});
    this.stale.set(false);
    request.subscribe({
      next: () => {
        this.saving.set(false);
        this.afterSave();
      },
      error: (error: unknown) => {
        this.saving.set(false);
        this.fail(error, sent);
      },
    });
  }

  /**
   * The Reload button of a stale error: show the latest version, then its
   * entries. Reloading drops the edits, so it asks first when there are some.
   */
  protected reloadStale(): void {
    if (!this.hasUnsavedChanges()) {
      this.afterSave();
      return;
    }
    this.dialog
      .open(ConfirmDialog, {
        data: {
          title: 'Reload and lose your edits?',
          message: 'The latest entries replace your unsaved changes.',
          confirmLabel: 'Reload',
        },
      })
      .afterClosed()
      .subscribe((confirmed) => {
        if (confirmed === true) {
          this.afterSave();
        }
      });
  }

  private afterSave(): void {
    this.books.afterSave(this.bookId).subscribe({ complete: () => this.reload() });
  }

  private fail(error: unknown, sent: Row[]): void {
    if (!(error instanceof HttpErrorResponse)) {
      this.formErrors.set([errorMessage(error) ?? 'Could not save.']);
      return;
    }
    const detail = (error.error as { detail?: unknown } | null)?.detail;
    if (error.status === 409 && detail === STALE_MESSAGE) {
      this.stale.set(true);
    }
    if (error.status !== 422 || !Array.isArray(detail)) {
      this.formErrors.set([errorMessage(error) ?? 'Could not save.']);
      return;
    }
    const byRow = new Map<string, Record<string, string[]>>();
    const form: string[] = [];
    const coverage: Record<string, string[]> = {};
    for (const { loc, msg } of detail as FieldError[]) {
      if (loc[1] === 'covered_to' || loc[1] === 'covered_from') {
        (coverage[loc[1]] ??= []).push(msg);
        continue;
      }
      const row = loc[1] === 'entries' && typeof loc[2] === 'number' ? sent[loc[2]] : undefined;
      if (!row) {
        const ticker = (loc[1] === 'new_tickers' || loc[1] === 'tickers') && loc[2] !== undefined;
        form.push(ticker ? `${loc[2]}: ${msg}` : msg);
        continue;
      }
      const column = errorColumn(loc.slice(3));
      const errors = byRow.get(row.key) ?? {};
      errors[column] = [...(errors[column] ?? []), msg];
      byRow.set(row.key, errors);
    }
    this.fieldErrors.set(byRow);
    this.formErrors.set(form);
    this.coverageErrors.set(coverage);
  }

  private clearError(key: string, field: string): void {
    const errors = this.fieldErrors().get(key);
    if (!errors?.[field]) {
      return;
    }
    const { [field]: _, ...rest } = errors;
    const next = new Map(this.fieldErrors());
    next.set(key, rest);
    this.fieldErrors.set(next);
  }
}

/** The day after an ISO date. */
function addDay(value: string): string {
  const date = parseIsoDate(value);
  date.setDate(date.getDate() + 1);
  return toIsoDate(date);
}

/** The column a 422 location (after the row index) points at. */
function errorColumn(rest: (string | number)[]): string {
  const [field, sub] = rest;
  if (field === 'trade') {
    return typeof sub === 'string' && sub in LABELS ? sub : 'type';
  }
  return typeof field === 'string' && field in LABELS ? field : 'row';
}

function toNumber(value: unknown): number | null {
  if (typeof value === 'number') {
    return Number.isFinite(value) ? value : null;
  }
  if (typeof value === 'string' && value.trim() !== '') {
    const parsed = Number(value);
    return Number.isFinite(parsed) ? parsed : null;
  }
  return null;
}
