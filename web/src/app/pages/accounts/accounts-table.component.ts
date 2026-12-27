import { ChangeDetectionStrategy, Component, computed, effect, inject, input, output, signal } from '@angular/core';
import { AgGridAngular } from 'ag-grid-angular';
import type {
  CellClassRules,
  ColDef,
  ColGroupDef,
  GridApi,
  GridReadyEvent,
  ICellRendererParams,
  RowSelectionOptions,
  SelectionChangedEvent,
  ValueFormatterParams,
} from 'ag-grid-community';

import { AccountStats, DatedValue } from '../../core/models';
import { ThemeService } from '../../core/theme.service';
import { formatGbp, formatIsoDate, formatPercent, moneyFormat } from '../../shared/format';
import { gridTheme } from '../../shared/grid-theme';
import { sparklineElement } from '../../shared/sparkline';

type Params<T = unknown> = ValueFormatterParams<AccountStats, T>;

const ROW_HEIGHT = 42;
const HEADER_HEIGHT = 48;
const MAX_HEIGHT = 520;

const dash = '—';
/** Amounts are in the row's own currency. */
const rowFormat = (row: AccountStats | undefined) => moneyFormat(row?.balance_currency ?? 'GBP');
const money = (p: Params) => (typeof p.value === 'number' ? rowFormat(p.data).whole(p.value) : dash);
const signedMoney = (p: Params) => (typeof p.value === 'number' ? rowFormat(p.data).signedWhole(p.value) : dash);
const isoDate = (p: Params) => (typeof p.value === 'string' ? formatIsoDate(p.value) : dash);
const text = (p: Params) => (p.value === null || p.value === undefined || p.value === '' ? dash : String(p.value));

/** Sign colours; the +/− in the text carries the meaning too. */
const gainLoss: CellClassRules<AccountStats> = {
  gain: (p) => typeof p.value === 'number' && p.value >= 0.5,
  loss: (p) => typeof p.value === 'number' && p.value <= -0.5,
};

/** A value with the date it happened, e.g. "£340 on 12 Jan 2020". */
function dated(field: 'lowest' | 'highest' | 'largest_increase' | 'largest_decrease', signed = false): ColDef<AccountStats> {
  return {
    colId: field,
    valueGetter: (p) => p.data?.[field]?.value ?? null,
    valueFormatter: (p) => {
      const point: DatedValue | null | undefined = p.data?.[field];
      if (!point) return dash;
      const value = signed ? rowFormat(p.data).signedWhole(point.value) : rowFormat(p.data).whole(point.value);
      return `${value} on ${formatIsoDate(point.date)}`;
    },
    type: 'rightAligned',
    cellClass: 'amount',
    cellClassRules: signed ? gainLoss : undefined,
    minWidth: 190,
  };
}

const FLAG_TEXT = { gaps: 'Has gaps', behind: 'Behind', gaps_behind: 'Has gaps, behind' } as const;

/** "N (D days)" for an account's gaps; just "0" when it has none. */
export function gapsText(row: AccountStats): string {
  if (row.gaps === 0) {
    return '0';
  }
  return `${row.gaps} (${row.gap_days} ${row.gap_days === 1 ? 'day' : 'days'})`;
}

/** The coverage flag: a warning icon with what is wrong, or a dash. */
export function flagCell(p: ICellRendererParams<AccountStats>): HTMLElement | string {
  const flag = p.data?.flag;
  if (!flag) {
    return dash;
  }
  const cell = document.createElement('span');
  cell.className = 'updated stale';
  const icon = document.createElement('span');
  icon.className = 'material-symbols-outlined';
  icon.setAttribute('aria-hidden', 'true');
  icon.textContent = 'warning';
  cell.append(icon, FLAG_TEXT[flag]);
  return cell;
}

/** The table's columns; "In pounds" only when an account is in another currency. */
export function accountColumns(foreign: boolean): (ColDef<AccountStats> | ColGroupDef<AccountStats>)[] {
  return foreign
    ? COLUMNS
    : COLUMNS.map((c) =>
        'children' in c
          ? { ...c, children: c.children.filter((k) => !('field' in k && k.field === 'balance_gbp')) }
          : c,
      );
}

const COLUMNS: (ColDef<AccountStats> | ColGroupDef<AccountStats>)[] = [
  { headerName: 'Account', field: 'id', pinned: 'left', minWidth: 170, cellClass: 'account' },
  {
    headerName: 'Details',
    children: [
      { headerName: 'Bank', field: 'bank', valueFormatter: text, minWidth: 130 },
      { headerName: 'Type', field: 'type', minWidth: 120 },
      {
        headerName: 'Number',
        field: 'account_number',
        valueFormatter: (p) => (p.value ? `••••${p.value}` : dash),
        width: 110,
      },
      { headerName: 'Currency', field: 'currency', width: 105 },
      { headerName: 'Status', field: 'status', width: 100 },
    ],
  },
  {
    headerName: 'Balance',
    children: [
      {
        headerName: 'Current',
        field: 'balance',
        valueFormatter: money,
        // By value in pounds, so accounts in different currencies rank together.
        comparator: (_a, _b, x, y) => (x.data?.balance_gbp ?? -Number.MAX_VALUE) - (y.data?.balance_gbp ?? -Number.MAX_VALUE),
        type: 'rightAligned',
        cellClass: 'amount',
        sort: 'desc',
        minWidth: 120,
      },
      {
        headerName: 'In pounds',
        field: 'balance_gbp',
        headerTooltip: 'The current balance at the latest exchange rate',
        valueFormatter: (p) => (typeof p.value === 'number' ? formatGbp(p.value) : dash),
        type: 'rightAligned',
        cellClass: 'amount',
        minWidth: 120,
      },
      {
        headerName: 'Share',
        field: 'share_of_assets',
        headerTooltip: 'Share of all positive balances',
        valueFormatter: (p) => (typeof p.value === 'number' ? formatPercent(p.value) : dash),
        type: 'rightAligned',
        cellClass: 'amount',
        width: 95,
      },
      {
        headerName: 'Last 12 months',
        field: 'trend',
        cellRenderer: (p: ICellRendererParams<AccountStats>) => sparklineElement(p.data?.trend ?? []),
        cellClass: 'trend',
        cellDataType: false,
        sortable: false,
        width: 145,
      },
      { headerName: '12-month average', field: 'average_12m', valueFormatter: money, type: 'rightAligned', cellClass: 'amount', minWidth: 150 },
    ],
  },
  {
    headerName: 'Change',
    children: [
      { headerName: '1 month', field: 'change_1m', valueFormatter: signedMoney, type: 'rightAligned', cellClass: 'amount', cellClassRules: gainLoss, minWidth: 115 },
      { headerName: '12 months', field: 'change_12m', valueFormatter: signedMoney, type: 'rightAligned', cellClass: 'amount', cellClassRules: gainLoss, minWidth: 120 },
      { headerName: 'Year to date', field: 'change_ytd', valueFormatter: signedMoney, type: 'rightAligned', cellClass: 'amount', cellClassRules: gainLoss, minWidth: 125 },
    ],
  },
  {
    headerName: 'Range',
    children: [
      { headerName: 'Lowest', ...dated('lowest') },
      { headerName: 'Highest', ...dated('highest') },
      { headerName: 'Largest increase', headerTooltip: 'Largest rise between two consecutive entries', ...dated('largest_increase', true) },
      { headerName: 'Largest decrease', headerTooltip: 'Largest fall between two consecutive entries', ...dated('largest_decrease', true) },
    ],
  },
  {
    headerName: 'Activity',
    children: [
      { headerName: 'First entry', field: 'first_entry', valueFormatter: isoDate, minWidth: 125 },
      { headerName: 'Last entry', field: 'last_entry', valueFormatter: isoDate, minWidth: 125 },
      { headerName: 'Covered to', field: 'covered_through', valueFormatter: isoDate, minWidth: 130 },
      {
        headerName: 'Gaps',
        valueGetter: (p) => p.data?.gap_days ?? 0,
        valueFormatter: (p) => (p.data ? gapsText(p.data) : dash),
        headerTooltip: 'Periods with no data between the first and last covered dates: count (total days)',
        type: 'rightAligned',
        cellClass: 'amount',
        minWidth: 120,
      },
      {
        headerName: 'Flag',
        field: 'flag',
        headerTooltip: 'Has gaps, or is not covered up to this version’s date',
        cellRenderer: flagCell,
        minWidth: 175,
      },
      { headerName: 'Entries', field: 'entries', type: 'rightAligned', cellClass: 'amount', width: 100 },
      {
        headerName: 'Per month',
        field: 'entries_per_month',
        valueFormatter: (p) => (typeof p.value === 'number' ? p.value.toFixed(1) : dash),
        type: 'rightAligned',
        cellClass: 'amount',
        width: 110,
      },
      {
        headerName: 'Age',
        field: 'age_years',
        valueFormatter: (p) => (typeof p.value === 'number' ? `${p.value.toFixed(1)} y` : dash),
        type: 'rightAligned',
        cellClass: 'amount',
        width: 90,
      },
      { headerName: 'Closed', field: 'closed_date', valueFormatter: isoDate, minWidth: 120 },
    ],
  },
];

/**
 * One row per account with its facts. Clicking a row emits its id; the
 * `selected` input highlights the matching row (none for "total").
 */
@Component({
  selector: 'app-accounts-table',
  imports: [AgGridAngular],
  template: `
    <ag-grid-angular
      [style.height.px]="height()"
      [theme]="theme()"
      [rowData]="rows()"
      [columnDefs]="columns()"
      [defaultColDef]="defaultColDef"
      [rowSelection]="rowSelection"
      [getRowId]="getRowId"
      [rowHeight]="rowHeight"
      [tooltipShowDelay]="300"
      (gridReady)="onGridReady($event)"
      (rowDataUpdated)="syncSelection()"
      (selectionChanged)="onSelectionChanged($event)"
    />
  `,
  styles: `
    :host { display: block; }
    :host ::ng-deep .amount { font-variant-numeric: tabular-nums; }
    :host ::ng-deep .account { font-weight: 500; }
    :host ::ng-deep .gain { color: var(--pf-gain-text); }
    :host ::ng-deep .loss { color: var(--pf-loss-text); }
    :host ::ng-deep .trend { display: flex; align-items: center; color: var(--mat-sys-primary); }
    :host ::ng-deep .sparkline-zero { stroke: var(--mat-sys-outline-variant); stroke-width: 1; }
    :host ::ng-deep .updated { display: inline-flex; align-items: center; gap: 4px; }
    :host ::ng-deep .updated.stale { color: var(--pf-warning-text); font-weight: 500; }
    :host ::ng-deep .updated .material-symbols-outlined { font-size: 18px; }
  `,
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class AccountsTableComponent {
  readonly rows = input.required<AccountStats[]>();
  /** Selected account id; any id not in the table (e.g. "total") selects nothing. */
  readonly selected = input<string | null>(null);
  readonly selectedChange = output<string>();

  protected readonly theme = gridTheme(inject(ThemeService));
  private readonly foreign = computed(() => this.rows().some((r) => r.balance_currency !== 'GBP'));
  protected readonly columns = computed(() => accountColumns(this.foreign()));
  protected readonly rowHeight = ROW_HEIGHT;
  protected readonly defaultColDef: ColDef<AccountStats> = { sortable: true, resizable: true };
  protected readonly rowSelection: RowSelectionOptions<AccountStats> = {
    mode: 'singleRow',
    checkboxes: false,
    enableClickSelection: true,
  };
  protected readonly getRowId = (p: { data: AccountStats }) => p.data.id;

  /** Fit all rows up to a cap, so the charts below stay in view. Two header rows (groups + columns). */
  protected readonly height = computed(() =>
    Math.min(MAX_HEIGHT, 2 * HEADER_HEIGHT + this.rows().length * ROW_HEIGHT + 4),
  );

  private readonly api = signal<GridApi<AccountStats> | null>(null);

  constructor() {
    effect(() => {
      this.selected();
      this.api();
      this.syncSelection();
    });
  }

  protected onGridReady(event: GridReadyEvent<AccountStats>): void {
    this.api.set(event.api);
  }

  protected onSelectionChanged(event: SelectionChangedEvent<AccountStats>): void {
    // Ignore changes made by syncSelection(); only react to the user.
    if (event.source === 'api') {
      return;
    }
    const row = event.api.getSelectedRows()[0];
    if (row) {
      this.selectedChange.emit(row.id);
    }
  }

  protected syncSelection(): void {
    const api = this.api();
    if (!api) {
      return;
    }
    const selected = this.selected();
    api.forEachNode((node) => {
      const shouldSelect = node.data?.id === selected;
      if (node.isSelected() !== shouldSelect) {
        node.setSelected(shouldSelect, false, 'api');
      }
    });
  }
}
