import { httpResource } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { MatCardModule } from '@angular/material/card';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatTableModule } from '@angular/material/table';

import { BookService } from '../../core/book.service';
import { CoverageTable, PlotlyFigure } from '../../core/models';
import { ChartCardComponent } from '../../shared/chart-card.component';
import { CoverageLegendComponent } from '../../shared/coverage-legend.component';
import { errorMessage } from '../../shared/errors';
import { formatDmy } from '../../shared/format';

@Component({
  selector: 'app-coverage-page',
  imports: [
    ChartCardComponent,
    CoverageLegendComponent,
    MatCardModule,
    MatIconModule,
    MatProgressSpinnerModule,
    MatTableModule,
  ],
  template: `
    <header class="page-header">
      <h1>Coverage</h1>
    </header>
    <app-chart-card title="Coverage" [figureResource]="chart" [height]="chartHeight()" />
    @if (table.value(); as t) {
      <app-coverage-legend [accounts]="t.accounts" />
    }

    <mat-card appearance="outlined" class="table-card">
      <p class="note">
        Gaps are periods with no data between an account’s first and last covered dates.
      </p>
      @if (error(); as message) {
        <p class="message" role="alert"><mat-icon>error</mat-icon>{{ message }}</p>
      } @else if (table.value(); as t) {
        <div class="table-scroll">
          <table mat-table [dataSource]="t.accounts">
            <ng-container matColumnDef="id">
              <th mat-header-cell *matHeaderCellDef>Account</th>
              <td mat-cell *matCellDef="let a">{{ a.id }}</td>
            </ng-container>
            <ng-container matColumnDef="from">
              <th mat-header-cell *matHeaderCellDef>Covered from</th>
              <td mat-cell *matCellDef="let a">{{ a.covered_from ? dmy(a.covered_from) : '—' }}</td>
            </ng-container>
            <ng-container matColumnDef="to">
              <th mat-header-cell *matHeaderCellDef>Covered to</th>
              <td mat-cell *matCellDef="let a">
                {{ a.covered_through ? dmy(a.covered_through) : '—' }}
              </td>
            </ng-container>
            <ng-container matColumnDef="gaps">
              <th mat-header-cell *matHeaderCellDef>Gaps</th>
              <td mat-cell *matCellDef="let a">
                @for (g of a.gaps; track g.start) {
                  <div>
                    {{ dmy(g.start) }} – {{ dmy(g.end) }} ({{ g.days }}
                    {{ g.days === 1 ? 'day' : 'days' }})
                  </div>
                } @empty {
                  —
                }
              </td>
            </ng-container>
            <ng-container matColumnDef="assumed">
              <th mat-header-cell *matHeaderCellDef>Assumed</th>
              <td mat-cell *matCellDef="let a">{{ a.assumed ? 'Yes' : 'No' }}</td>
            </ng-container>
            <tr mat-header-row *matHeaderRowDef="columns"></tr>
            <tr mat-row *matRowDef="let a; columns: columns"></tr>
          </table>
        </div>
      } @else {
        <div class="loading"><mat-spinner diameter="32" /></div>
      }
    </mat-card>
  `,
  styles: `
    :host {
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    .table-card {
      padding: 16px;
      margin-top: 8px;
      overflow-x: auto;
    }
    .note {
      margin: 0 0 12px;
      font: var(--mat-sys-body-medium);
      color: var(--mat-sys-on-surface-variant);
    }
    .loading {
      display: flex;
      justify-content: center;
      padding: 24px;
    }
    .message {
      display: flex;
      align-items: center;
      gap: 8px;
      color: var(--mat-sys-on-surface-variant);
    }
    .message mat-icon {
      color: var(--mat-sys-error);
    }
  `,
  host: { class: 'page' },
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class CoveragePage {
  private readonly book = inject(BookService);

  protected readonly table = httpResource<CoverageTable>(() => this.book.url('coverage'));
  protected readonly columns = ['id', 'from', 'to', 'gaps', 'assumed'];
  protected readonly error = computed(() => errorMessage(this.table.error()));
  protected readonly chart = httpResource<PlotlyFigure>(() => this.book.url('charts/coverage'));
  /** One row per account; the server sizes the figure the same way. */
  protected readonly chartHeight = computed(() =>
    Math.max(160, 40 * (this.table.value()?.accounts.length ?? 0) + 80),
  );

  protected readonly dmy = formatDmy;
}
