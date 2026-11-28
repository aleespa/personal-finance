import { httpResource } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { MatCardModule } from '@angular/material/card';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';

import { BookService } from '../../core/book.service';
import { CoverageTable, PlotlyFigure } from '../../core/models';
import { ChartCardComponent } from '../../shared/chart-card.component';
import { CoverageLegendComponent } from '../../shared/coverage-legend.component';
import { errorMessage } from '../../shared/errors';
import { formatDmy } from '../../shared/format';

@Component({
  selector: 'app-coverage-page',
  imports: [ChartCardComponent, CoverageLegendComponent, MatCardModule, MatIconModule, MatProgressSpinnerModule],
  template: `
    <h1>Coverage</h1>
    <app-chart-card title="Coverage" [figureResource]="chart" [height]="chartHeight()" />
    @if (table.value(); as t) {
      <app-coverage-legend [accounts]="t.accounts" [endDate]="t.end_date" />
    }

    <mat-card appearance="outlined" class="table-card">
      <p class="note">Gaps are periods with no data between an account’s first and last covered dates.</p>
      @if (error(); as message) {
        <p class="message" role="alert"><mat-icon>error</mat-icon>{{ message }}</p>
      } @else if (table.value(); as t) {
        <table>
          <thead>
            <tr>
              <th>Account</th>
              <th>Covered from</th>
              <th>Covered to</th>
              <th>Gaps</th>
              <th>Assumed</th>
            </tr>
          </thead>
          <tbody>
            @for (a of t.accounts; track a.uid) {
              <tr>
                <td>{{ a.id }}</td>
                <td>{{ a.covered_from ? dmy(a.covered_from) : '—' }}</td>
                <td>{{ a.covered_through ? dmy(a.covered_through) : '—' }}</td>
                <td>
                  @for (g of a.gaps; track g.start) {
                    <div>{{ dmy(g.start) }} – {{ dmy(g.end) }} ({{ g.days }} {{ g.days === 1 ? 'day' : 'days' }})</div>
                  } @empty {
                    —
                  }
                </td>
                <td>{{ a.assumed ? 'Yes' : 'No' }}</td>
              </tr>
            }
          </tbody>
        </table>
      } @else {
        <div class="loading"><mat-spinner diameter="32" /></div>
      }
    </mat-card>
  `,
  styles: `
    :host { display: flex; flex-direction: column; gap: 8px; }
    h1 { font: var(--mat-sys-headline-small); margin: 0 0 8px; }
    .table-card { padding: 16px; margin-top: 8px; overflow-x: auto; }
    .note { margin: 0 0 12px; font: var(--mat-sys-body-medium); color: var(--mat-sys-on-surface-variant); }
    table { width: 100%; border-collapse: collapse; font: var(--mat-sys-body-medium); }
    th, td { text-align: left; padding: 8px 12px; border-bottom: 1px solid var(--mat-sys-outline-variant); vertical-align: top; }
    th { font: var(--mat-sys-label-large); color: var(--mat-sys-on-surface-variant); }
    .loading { display: flex; justify-content: center; padding: 24px; }
    .message { display: flex; align-items: center; gap: 8px; color: var(--mat-sys-on-surface-variant); }
    .message mat-icon { color: var(--mat-sys-error); }
  `,
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class CoveragePage {
  private readonly book = inject(BookService);

  protected readonly table = httpResource<CoverageTable>(() => this.book.url('coverage'));
  protected readonly error = computed(() => errorMessage(this.table.error()));
  protected readonly chart = httpResource<PlotlyFigure>(() => this.book.url('charts/coverage'));
  /** One row per account; the server sizes the figure the same way. */
  protected readonly chartHeight = computed(() =>
    Math.max(160, 40 * (this.table.value()?.accounts.length ?? 0) + 80),
  );

  protected readonly dmy = formatDmy;
}
