import { ChangeDetectionStrategy, Component, computed, inject, input } from '@angular/core';

import { AccountCoverage } from '../core/models';
import { ThemeService } from '../core/theme.service';
import { coverageStatusColors } from './chart-theme';

interface LegendItem {
  label: string;
  color: string;
}

/**
 * Legend for the coverage timeline's status marks: gaps and accounts that are behind, when there
 * are any. Blocks are in each account's chart colour and the rows are labelled, so they need none.
 */
@Component({
  selector: 'app-coverage-legend',
  template: `
    <ul class="legend" aria-label="Coverage legend">
      @for (item of items(); track item.label) {
        <li class="legend-item">
          <span class="swatch" [style.background-color]="item.color" aria-hidden="true"></span>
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
  `,
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class CoverageLegendComponent {
  readonly accounts = input.required<AccountCoverage[]>();

  private readonly theme = inject(ThemeService);

  protected readonly items = computed<LegendItem[]>(() => {
    const mode = this.theme.mode();
    const accounts = this.accounts();
    const items: LegendItem[] = [];
    const status = coverageStatusColors(mode);
    if (accounts.some((a) => a.gaps.length > 0)) {
      items.push({ label: 'Gap', color: status.gap });
    }
    if (accounts.some((a) => a.behind)) {
      items.push({ label: 'Behind', color: status.behind });
    }
    return items;
  });
}
