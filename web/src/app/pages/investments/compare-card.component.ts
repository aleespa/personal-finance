import { httpResource } from '@angular/common/http';
import {
  ChangeDetectionStrategy,
  Component,
  computed,
  inject,
  input,
  linkedSignal,
  signal,
} from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatButtonToggleModule } from '@angular/material/button-toggle';
import { MatChipsModule } from '@angular/material/chips';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { MatMenuModule } from '@angular/material/menu';

import { BookService } from '../../core/book.service';
import { ComparePeriod, PlotlyFigure, Position } from '../../core/models';
import { ThemeService } from '../../core/theme.service';
import { BANK_PALETTE, themedColor } from '../../shared/chart-theme';
import { ChartCardComponent } from '../../shared/chart-card.component';
import { BENCHMARK_KEY, MAX_COMPARE_LINES, defaultComparison } from './investments';

/**
 * Holdings' prices indexed to 100 over a period, with an optional benchmark ticker
 * (remembered in this browser). Starts with the four largest holdings.
 */
@Component({
  selector: 'app-compare-card',
  imports: [
    ChartCardComponent,
    MatButtonModule,
    MatButtonToggleModule,
    MatChipsModule,
    MatFormFieldModule,
    MatIconModule,
    MatInputModule,
    MatMenuModule,
  ],
  template: `
    <app-chart-card title="Compare performance" [figureResource]="chart" [height]="440">
      <mat-button-toggle-group
        controls
        hideSingleSelectionIndicator
        aria-label="Period"
        [value]="period()"
        (change)="period.set($event.value)"
      >
        @for (p of periods; track p.value) {
          <mat-button-toggle [value]="p.value">{{ p.label }}</mat-button-toggle>
        }
      </mat-button-toggle-group>

      <div toolbar class="toolbar">
        <mat-chip-set aria-label="Holdings compared">
          @for (line of lines(); track line.ticker) {
            <!-- The last holding can't be removed: the chart needs one. -->
            <mat-chip [removable]="tickers().length > 1" (removed)="remove(line.ticker)">
              <span class="dot" [style.background]="line.color" aria-hidden="true"></span>
              {{ line.name }}
              @if (tickers().length > 1) {
                <button matChipRemove [attr.aria-label]="'Remove ' + line.name">
                  <mat-icon>cancel</mat-icon>
                </button>
              }
            </mat-chip>
          }
          @if (benchmark(); as b) {
            <mat-chip class="benchmark" [removable]="true" (removed)="setBenchmark('')">
              <span class="dash" aria-hidden="true"></span>
              {{ b }} (benchmark)
              <button matChipRemove [attr.aria-label]="'Remove benchmark ' + b">
                <mat-icon>cancel</mat-icon>
              </button>
            </mat-chip>
          }
        </mat-chip-set>
        <button
          matButton
          type="button"
          [matMenuTriggerFor]="add"
          [disabled]="full() || !addable().length"
        >
          <mat-icon>add</mat-icon>
          Add holding
        </button>
        <mat-menu #add="matMenu">
          @for (p of addable(); track p.isin) {
            <button mat-menu-item type="button" (click)="addTicker(p.ticker!)">
              {{ p.name }}{{ p.status === 'closed' ? ' (closed)' : '' }}
            </button>
          }
        </mat-menu>
        <mat-form-field appearance="outline" subscriptSizing="dynamic" class="bench-field">
          <mat-label>Benchmark ticker</mat-label>
          <input
            matInput
            placeholder="e.g. a world index fund"
            [value]="benchmark()"
            [disabled]="full() && !benchmark()"
            (change)="setBenchmark($any($event.target).value)"
          />
        </mat-form-field>
        <span class="hint"
          >{{ lineCount() }} of {{ max }} lines · prices in each ticker's own currency</span
        >
      </div>
    </app-chart-card>
  `,
  styles: `
    :host {
      display: block;
    }
    .toolbar {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px 12px;
      margin: 4px 0 12px;
    }
    .dot {
      width: 10px;
      height: 10px;
      border-radius: 50%;
      margin-right: 6px;
      display: inline-block;
    }
    .dash {
      width: 14px;
      height: 0;
      border-top: 2px dashed var(--mat-sys-on-surface);
      margin-right: 6px;
      display: inline-block;
    }
    .bench-field {
      width: 200px;
    }
    .hint {
      font: var(--mat-sys-body-small);
      color: var(--mat-sys-on-surface-variant);
    }
  `,
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class CompareCardComponent {
  private readonly books = inject(BookService);
  private readonly theme = inject(ThemeService);

  readonly positions = input.required<readonly Position[]>();
  /** The ticker drawn thicker: the holding in the details panel. */
  readonly highlight = input<string | null>(null);

  protected readonly max = MAX_COMPARE_LINES;
  protected readonly periods: { value: ComparePeriod; label: string }[] = [
    { value: '1m', label: '1M' },
    { value: '6m', label: '6M' },
    { value: 'ytd', label: 'YTD' },
    { value: '1y', label: '1Y' },
    { value: 'since', label: 'Since bought' },
  ];

  protected readonly period = signal<ComparePeriod>('1y');
  protected readonly tickers = linkedSignal(() => defaultComparison(this.positions()));
  protected readonly benchmark = signal(localStorage.getItem(BENCHMARK_KEY) ?? '');

  protected readonly lineCount = computed(() => this.tickers().length + (this.benchmark() ? 1 : 0));
  protected readonly full = computed(() => this.lineCount() >= MAX_COMPARE_LINES);

  /** The chips, in the server's colour order (the categorical palette, by position). */
  protected readonly lines = computed(() => {
    const byTicker = new Map(this.positions().map((p) => [p.ticker, p]));
    const mode = this.theme.mode();
    return this.tickers().map((ticker, i) => ({
      ticker,
      name: byTicker.get(ticker)?.name ?? ticker,
      color: themedColor(BANK_PALETTE[i % BANK_PALETTE.length], mode),
    }));
  });

  protected readonly addable = computed(() => {
    const chosen = new Set(this.tickers());
    return this.positions().filter((p) => p.ticker && !chosen.has(p.ticker));
  });

  protected readonly chart = httpResource<PlotlyFigure>(() => {
    const tickers = this.tickers();
    if (!tickers.length) return undefined;
    const params: Record<string, string | string[]> = { ticker: tickers, period: this.period() };
    if (this.benchmark()) params['benchmark'] = this.benchmark();
    const highlight = this.highlight();
    if (highlight && tickers.includes(highlight)) params['highlight'] = highlight;
    return this.books.request('charts/holdings-compare', params);
  });

  protected remove(ticker: string): void {
    this.tickers.update((list) => list.filter((t) => t !== ticker));
  }

  protected addTicker(ticker: string): void {
    if (!this.full()) this.tickers.update((list) => [...list, ticker]);
  }

  protected setBenchmark(value: string): void {
    const ticker = value.trim();
    this.benchmark.set(ticker);
    if (ticker) localStorage.setItem(BENCHMARK_KEY, ticker);
    else localStorage.removeItem(BENCHMARK_KEY);
  }
}
