import { ChangeDetectionStrategy, Component, computed, input, model, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatButtonToggleModule } from '@angular/material/button-toggle';
import { MatIconModule } from '@angular/material/icon';
import { MatSortModule, Sort } from '@angular/material/sort';
import { MatTableModule } from '@angular/material/table';
import { MatTooltipModule } from '@angular/material/tooltip';

import { Position, PositionTrade, TickerReturn } from '../../core/models';
import { formatGbpPence, formatIsoDate, formatSignedGbpPence, formatSignedPercent } from '../../shared/format';
import { sparklineGeometry } from '../../shared/sparkline';
import { sortRows } from '../../shared/table-sort';
import { PriceFlag, positionsCsv, priceFlag, priceFlagText } from './investments';

export type HoldingsView = 'current' | 'closed' | 'all';

const shares = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 4 });
const percent = new Intl.NumberFormat('en-GB', {
  style: 'percent',
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});
const monthYear = new Intl.DateTimeFormat('en-GB', { month: 'short', year: 'numeric' });

interface Row {
  position: Position;
  flag: PriceFlag;
  flagText: string;
  returns: TickerReturn | undefined;
  spark: string;
}

/**
 * Every holding with its figures, one row per asset across accounts. Clicking a row (or
 * Enter on it) selects it for the details panel below.
 */
@Component({
  selector: 'app-holdings-table',
  imports: [
    MatButtonModule,
    MatButtonToggleModule,
    MatIconModule,
    MatSortModule,
    MatTableModule,
    MatTooltipModule,
  ],
  templateUrl: './holdings-table.component.html',
  styleUrl: './holdings-table.component.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class HoldingsTableComponent {
  readonly positions = input.required<readonly Position[]>();
  /** Returns by ticker; undefined while loading or when prices couldn't be fetched. */
  readonly returns = input<Record<string, TickerReturn> | undefined>(undefined);
  readonly returnsUnavailable = input(false);
  readonly asOf = input.required<string>();
  /** The ISIN shown in the details panel. */
  readonly selected = model<string | null>(null);

  protected readonly view = signal<HoldingsView>('current');
  private readonly sort = signal<Sort>({ active: '', direction: '' });

  protected readonly counts = computed(() => {
    const all = this.positions();
    return {
      current: all.filter((p) => p.status === 'current').length,
      closed: all.filter((p) => p.status === 'closed').length,
    };
  });

  protected readonly columns = computed(() => {
    const base = [
      'name',
      'shares',
      'avg_cost',
      'price',
      'cost_basis',
      'market_value',
      'unrealized',
      'weight',
      'return_1y',
      'volatility',
    ];
    const extra = this.view() === 'current' ? [] : ['realized'];
    return [...base, ...extra, 'dividends_12m', 'first_bought'];
  });

  private readonly rows = computed<Row[]>(() => {
    const view = this.view();
    const returns = this.returns() ?? {};
    const asOf = this.asOf();
    return this.positions()
      .filter((p) => view === 'all' || p.status === view)
      .map((position) => {
        const r = position.ticker ? returns[position.ticker] : undefined;
        return {
          position,
          flag: priceFlag(position, asOf),
          flagText: priceFlagText(position, asOf),
          returns: r,
          spark: r ? sparklineGeometry(r.spark, 72, 22).points : '',
        };
      });
  });

  protected readonly sorted = computed(() =>
    sortRows(this.rows(), this.sort(), {
      name: (r) => r.position.name,
      shares: (r) => r.position.shares,
      avg_cost: (r) => r.position.avg_cost ?? -Infinity,
      price: (r) => r.position.price ?? -Infinity,
      cost_basis: (r) => r.position.cost_basis,
      market_value: (r) => r.position.market_value ?? -Infinity,
      unrealized: (r) => r.position.unrealized_pct ?? -Infinity,
      weight: (r) => r.position.weight ?? -Infinity,
      return_1y: (r) => r.returns?.return_1y ?? -Infinity,
      volatility: (r) => r.returns?.volatility_1y ?? -Infinity,
      realized: (r) => r.position.realized,
      dividends_12m: (r) => r.position.dividends_12m,
      first_bought: (r) => r.position.first_bought,
    }),
  );

  /** The footer: totals of the rows shown. */
  protected readonly totals = computed(() => {
    const rows = this.rows().map((r) => r.position);
    const value = rows.reduce((s, p) => s + (p.market_value ?? 0), 0);
    const cost = rows.reduce((s, p) => s + p.cost_basis, 0);
    // Only holdings with a market price have a gain.
    const priced = rows.filter((p) => p.unrealized !== null);
    const gain = priced.reduce((s, p) => s + p.unrealized!, 0);
    const pricedCost = priced.reduce((s, p) => s + p.cost_basis, 0);
    return {
      count: rows.length,
      cost,
      value,
      unrealized: priced.length
        ? { value: gain, pct: pricedCost > 0 ? gain / pricedCost : null }
        : null,
      realized: rows.reduce((s, p) => s + p.realized, 0),
      dividends: rows.reduce((s, p) => s + p.dividends_12m, 0),
      anyCurrent: rows.some((p) => p.status === 'current'),
    };
  });

  protected setSort(sort: Sort): void {
    this.sort.set(sort);
  }

  protected select(row: Row): void {
    this.selected.set(row.position.isin);
  }

  protected exportCsv(): void {
    const csv = positionsCsv(
      this.sorted().map((r) => r.position),
      this.returns() ?? {},
    );
    const link = document.createElement('a');
    link.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }));
    link.download = `holdings ${this.asOf()}.csv`;
    link.click();
    URL.revokeObjectURL(link.href);
  }

  protected readonly isSell = (trade: PositionTrade) => trade.type === 'Sell';
  protected readonly gbp = formatGbpPence;
  protected readonly signedGbp = formatSignedGbpPence;
  protected readonly shares = (value: number) => shares.format(value);
  protected readonly percent = (value: number) => percent.format(value);
  protected readonly signedPercent = formatSignedPercent;
  protected readonly date = formatIsoDate;
  protected readonly month = (value: string) => {
    const [year, month] = value.split('-').map(Number);
    return monthYear.format(new Date(year, month - 1, 1));
  };
}
