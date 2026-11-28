import { ChangeDetectionStrategy, Component, computed, inject, input } from '@angular/core';

import { AccountCoverage } from '../core/models';
import { ThemeService } from '../core/theme.service';
import { coverageStatusColors, sequentialColor } from './chart-theme';
import { formatDmy } from './format';

interface LegendItem {
  label: string;
  color: string;
  /** Hatched swatch, like assumed blocks in the chart. */
  hatched?: boolean;
}

/**
 * Legend for the coverage charts: one swatch per update date (newest first,
 * coloured by its rank among the dates shown, as the chart does), then gaps,
 * accounts that are behind and assumed blocks when there are any.
 */
@Component({
  selector: 'app-coverage-legend',
  template: `
    <ul class="legend" aria-label="Coverage legend">
      @for (item of items(); track item.label) {
        <li class="legend-item">
          <span class="swatch" [class.hatched]="item.hatched" [style.background-color]="item.color" aria-hidden="true"></span>
          {{ item.label }}
        </li>
      }
    </ul>
  `,
  styles: `
    .legend {
      display: flex; flex-wrap: wrap; gap: 4px 16px; margin: 8px 0 0; padding: 0;
      list-style: none; font: var(--mat-sys-body-small); color: var(--mat-sys-on-surface-variant);
    }
    .legend-item { display: inline-flex; align-items: center; gap: 6px; }
    .swatch { width: 14px; height: 14px; border-radius: 2px; flex: none; }
    .swatch.hatched {
      background-image: repeating-linear-gradient(45deg, var(--mat-sys-surface) 0 2px, transparent 2px 5px);
    }
  `,
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class CoverageLegendComponent {
  readonly accounts = input.required<AccountCoverage[]>();
  readonly endDate = input.required<string>();

  private readonly theme = inject(ThemeService);

  protected readonly items = computed<LegendItem[]>(() => {
    const mode = this.theme.mode();
    const accounts = this.accounts();
    const blocks = accounts.flatMap((a) => a.blocks);
    const known = [...new Set(blocks.map((b) => b.vintage).filter((v): v is string => v !== null))].sort();
    const rank = (i: number) => (known.length > 1 ? i / (known.length - 1) : 1);

    const items: LegendItem[] = known
      .map((vintage, i) => ({ label: formatDmy(vintage), color: sequentialColor(rank(i), mode) }))
      .reverse();
    if (blocks.some((b) => b.vintage === null)) {
      items.push({ label: 'Unknown date', color: sequentialColor(0, mode) });
    }
    const status = coverageStatusColors(mode);
    if (accounts.some((a) => a.gaps.length > 0)) {
      items.push({ label: 'Gap', color: status.gap });
    }
    if (accounts.some((a) => a.covered_through !== null && a.covered_through < this.endDate())) {
      items.push({ label: 'Behind', color: status.behind });
    }
    if (blocks.some((b) => b.assumed)) {
      items.push({ label: 'Assumed (from entries)', color: sequentialColor(1, mode), hatched: true });
    }
    return items;
  });
}
