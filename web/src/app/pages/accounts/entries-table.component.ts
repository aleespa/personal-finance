import { ChangeDetectionStrategy, Component, computed, inject, input } from '@angular/core';
import { AgGridAngular } from 'ag-grid-angular';
import type { CellClassRules, ColDef } from 'ag-grid-community';

import { EntriesTable, EntryColumn } from '../../core/models';
import { ThemeService } from '../../core/theme.service';
import { formatGbpPence, formatIsoDate } from '../../shared/format';
import { gridTheme } from '../../shared/grid-theme';

type Row = EntriesTable['rows'][number];

const dash = '—';
const signedPence = new Intl.NumberFormat('en-GB', {
  style: 'currency',
  currency: 'GBP',
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
  signDisplay: 'exceptZero',
});
const number = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 4 });

const gainLoss: CellClassRules<Row> = {
  gain: (p) => typeof p.value === 'number' && p.value > 0,
  loss: (p) => typeof p.value === 'number' && p.value < 0,
};

/** A column formatted by the kind the server gives it. */
export function entryColumn(column: EntryColumn): ColDef<Row> {
  const base: ColDef<Row> = {
    colId: column.field,
    headerName: column.header,
    // Field names are plain keys; a valueGetter avoids `field` treating dots as paths.
    valueGetter: (p) => p.data?.[column.field] ?? null,
    flex: 1,
    minWidth: 120,
  };
  const numeric = (format: (v: number) => string): ColDef<Row> => ({
    ...base,
    type: 'rightAligned',
    cellClass: 'amount',
    valueFormatter: (p) => (typeof p.value === 'number' ? format(p.value) : dash),
  });

  switch (column.kind) {
    case 'date':
      return { ...base, valueFormatter: (p) => (typeof p.value === 'string' ? formatIsoDate(p.value) : dash) };
    case 'money':
      return numeric(formatGbpPence);
    case 'signed_money':
      return { ...numeric((v) => signedPence.format(v)), cellClassRules: gainLoss };
    case 'number':
      return numeric((v) => number.format(v));
    default:
      return { ...base, valueFormatter: (p) => (p.value === null ? dash : String(p.value)), minWidth: 160 };
  }
}

/** An account's entries (or Holdings' trades), newest first. */
@Component({
  selector: 'app-entries-table',
  imports: [AgGridAngular],
  template: `
    <ag-grid-angular
      class="grid"
      [theme]="theme()"
      [rowData]="table().rows"
      [columnDefs]="columns()"
      [defaultColDef]="defaultColDef"
    />
  `,
  styles: `
    :host { display: block; }
    .grid { display: block; height: 420px; }
    :host ::ng-deep .amount { font-variant-numeric: tabular-nums; }
    :host ::ng-deep .gain { color: var(--pf-gain-text); }
    :host ::ng-deep .loss { color: var(--pf-loss-text); }
  `,
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class EntriesTableComponent {
  readonly table = input.required<EntriesTable>();

  protected readonly theme = gridTheme(inject(ThemeService));
  protected readonly columns = computed(() => this.table().columns.map(entryColumn));
  protected readonly defaultColDef: ColDef<Row> = { sortable: true, resizable: true };
}
