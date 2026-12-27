import { httpResource } from '@angular/common/http';
import {
  ChangeDetectionStrategy,
  Component,
  computed,
  inject,
  linkedSignal,
} from '@angular/core';
import { provideDayFirstDateAdapter } from '../../shared/day-first-date-adapter';
import { MatDatepickerModule } from '@angular/material/datepicker';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressBarModule } from '@angular/material/progress-bar';
import { MatSelectModule } from '@angular/material/select';
import { AgGridAngular } from 'ag-grid-angular';
import { ColDef } from 'ag-grid-community';

import { BalancesTable } from '../../core/models';
import { ThemeService } from '../../core/theme.service';
import { BookService } from '../../core/book.service';
import { parseIsoDate, toIsoDate } from '../../shared/dates';
import { errorMessage } from '../../shared/errors';
import { formatGbpPence } from '../../shared/format';
import { gridTheme } from '../../shared/grid-theme';
import { valueOf } from '../../shared/resource';

type Row = BalancesTable['rows'][number];

@Component({
  selector: 'app-balances-grid',
  imports: [
    AgGridAngular,
    MatDatepickerModule,
    MatFormFieldModule,
    MatIconModule,
    MatProgressBarModule,
    MatSelectModule,
  ],
  providers: [provideDayFirstDateAdapter()],
  templateUrl: './balances-grid.component.html',
  styleUrl: './balances-grid.component.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class BalancesGridComponent {
  private readonly workbook = inject(BookService);
  private readonly theme = inject(ThemeService);

  private readonly meta = this.workbook.meta;
  protected readonly minDate = computed(() => parseIsoDate(this.meta()?.date_min ?? '2000-01-01'));
  protected readonly maxDate = computed(() => parseIsoDate(this.meta()?.date_max ?? '2000-01-01'));
  protected readonly accounts = computed(() => this.meta()?.accounts ?? []);

  protected readonly start = linkedSignal<Date | null>(() => this.minDate());
  protected readonly end = linkedSignal<Date | null>(() => this.maxDate());
  protected readonly selected = linkedSignal<string[]>(() =>
    this.accounts()
      .filter((a) => a.status === 'Active')
      .map((a) => a.id),
  );

  protected readonly table = httpResource<BalancesTable>(() => {
    const start = this.start();
    const end = this.end();
    const accounts = this.selected();
    // The range picker sets the start before the end; wait for both. With no
    // accounts selected the server would fall back to all active ones.
    if (!start || !end || accounts.length === 0) {
      return undefined;
    }
    return this.workbook.request('balances', {
      start: toIsoDate(start),
      end: toIsoDate(end),
      accounts,
    });
  });
  protected readonly error = computed(() => errorMessage(this.table.error()));

  /** The latest table, kept while the next one loads. */
  private readonly shown = linkedSignal<BalancesTable | undefined, BalancesTable | undefined>({
    source: () => valueOf(this.table),
    computation: (next, previous) => next ?? previous?.value,
  });
  protected readonly rows = computed<Row[]>(() =>
    this.selected().length === 0 ? [] : (this.shown()?.rows ?? []),
  );
  protected readonly columns = computed<ColDef<Row>[]>(() => {
    const accounts = (this.shown()?.columns ?? []).filter((c) => c !== 'date');
    const money = (colId: string, headerName: string, value: (row: Row | undefined) => unknown): ColDef<Row> => ({
      colId,
      headerName,
      valueGetter: (p) => value(p.data),
      valueFormatter: (p) => (typeof p.value === 'number' ? formatGbpPence(p.value) : ''),
      type: 'rightAligned',
      cellClass: 'amount',
      flex: 1,
      minWidth: 130,
    });
    return [
      { colId: 'date', headerName: 'Date', valueGetter: (p) => p.data?.['date'], pinned: 'left', width: 130 },
      // The sum of the accounts shown; an account without a balance yet counts as 0.
      {
        ...money('total', 'Total', (row) =>
          row ? accounts.reduce((sum, a) => sum + (typeof row[a] === 'number' ? row[a] : 0), 0) : null,
        ),
        pinned: 'left',
        cellClass: 'amount total',
      },
      // Account ids can contain dots, which `field` would treat as a path.
      ...accounts.map((column) => money(column, column, (row) => row?.[column])),
    ];
  });

  protected readonly gridTheme = gridTheme(this.theme);
  protected readonly defaultColDef: ColDef<Row> = { sortable: true, resizable: true };
  protected readonly loading = computed(() => this.table.isLoading());
  protected readonly noAccounts = computed(() => this.selected().length === 0);
}
