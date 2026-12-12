import { httpResource } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, computed, inject, input, model } from '@angular/core';
import { MatCardModule } from '@angular/material/card';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatSelectModule } from '@angular/material/select';
import { MatTableModule } from '@angular/material/table';

import { BookService } from '../../core/book.service';
import { PlotlyFigure, Position } from '../../core/models';
import { ChartCardComponent } from '../../shared/chart-card.component';
import { formatGbpPence, formatIsoDate, formatSignedGbpPence } from '../../shared/format';
import { priceFlagText } from './investments';

const shares = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 4 });

/** One holding: where it's held, its price against the average cost paid, its trades. */
@Component({
  selector: 'app-holding-details',
  imports: [ChartCardComponent, MatCardModule, MatFormFieldModule, MatSelectModule, MatTableModule],
  template: `
    <mat-card appearance="outlined">
      <div class="header">
        <div class="pick">
          <h2>Holding details</h2>
          <mat-form-field appearance="outline" subscriptSizing="dynamic">
            <mat-label>Investment</mat-label>
            <mat-select [value]="selected()" (selectionChange)="selected.set($event.value)">
              <mat-optgroup label="Current">
                @for (p of current(); track p.isin) {
                  <mat-option [value]="p.isin">{{ p.name }}</mat-option>
                }
              </mat-optgroup>
              @if (closed().length) {
                <mat-optgroup label="Closed">
                  @for (p of closed(); track p.isin) {
                    <mat-option [value]="p.isin">{{ p.name }}</mat-option>
                  }
                </mat-optgroup>
              }
            </mat-select>
          </mat-form-field>
          @if (position(); as p) {
            <p class="sub">
              {{ p.ticker ?? 'No ticker' }} · {{ p.isin }}
              @if (p.price !== null) {
                · price {{ gbp(p.price) }}. {{ priceText() }}
              } @else {
                · sold out, last trade {{ date(p.last_trade) }}
              }
            </p>
          }
        </div>
        @if (position(); as p) {
          <dl class="facts">
            @for (a of p.accounts; track a.account) {
              <div>
                <dt>Held in {{ a.account }}</dt>
                <dd>
                  {{ shares(a.shares) }} shares ·
                  {{ a.market_value === null ? gbp(a.cost_basis) + ' cost' : gbp(a.market_value) }}
                </dd>
              </div>
            }
            <div>
              <dt>Profit from sales</dt>
              <dd [class.up]="p.realized > 0" [class.down]="p.realized < 0">
                {{ hasSales() ? signedGbp(p.realized) : gbp(0) }}
                @if (!hasSales()) {
                  <span class="muted">(never sold)</span>
                }
              </dd>
            </div>
            <div>
              <dt>Dividends received</dt>
              <dd>{{ gbp(p.dividends) }}</dd>
            </div>
          </dl>
        }
      </div>

      @if (position(); as p) {
        <div class="body">
          <app-chart-card
            title="Price per share vs what you paid on average"
            [figureResource]="chart"
            [height]="340"
          />
          <div class="trades">
            <h3>Trades</h3>
            <div class="table-scroll">
              <table mat-table [dataSource]="p.trades" aria-label="Trades">
                <ng-container matColumnDef="date">
                  <th mat-header-cell *matHeaderCellDef>Date</th>
                  <td mat-cell *matCellDef="let t">{{ date(t.date) }}</td>
                </ng-container>
                <ng-container matColumnDef="account">
                  <th mat-header-cell *matHeaderCellDef>Account</th>
                  <td mat-cell *matCellDef="let t">{{ t.account }}</td>
                </ng-container>
                <ng-container matColumnDef="type">
                  <th mat-header-cell *matHeaderCellDef>Type</th>
                  <td mat-cell *matCellDef="let t">{{ t.type }}</td>
                </ng-container>
                <ng-container matColumnDef="shares">
                  <th mat-header-cell *matHeaderCellDef class="num">Shares</th>
                  <td mat-cell *matCellDef="let t" class="num">{{ shares(t.shares) }}</td>
                </ng-container>
                <ng-container matColumnDef="price">
                  <th mat-header-cell *matHeaderCellDef class="num">Price</th>
                  <td mat-cell *matCellDef="let t" class="num">{{ gbp(t.price) }}</td>
                </ng-container>
                <ng-container matColumnDef="amount">
                  <th mat-header-cell *matHeaderCellDef class="num">Amount</th>
                  <td mat-cell *matCellDef="let t" class="num">{{ gbp(t.amount) }}</td>
                </ng-container>
                <tr mat-header-row *matHeaderRowDef="tradeColumns"></tr>
                <tr mat-row *matRowDef="let t; columns: tradeColumns"></tr>
              </table>
            </div>
          </div>
        </div>
      }
    </mat-card>
  `,
  styles: `
    :host {
      display: block;
    }
    mat-card {
      padding: 16px;
    }
    .header {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      gap: 16px;
    }
    .pick {
      display: flex;
      flex-direction: column;
      gap: 12px;
      min-width: 0;
    }
    h2 {
      margin: 0;
      font: var(--mat-sys-title-large);
    }
    h3 {
      margin: 0 0 8px;
      font: var(--mat-sys-title-medium);
    }
    mat-form-field {
      width: min(420px, 100%);
    }
    .sub {
      margin: 0;
      font: var(--mat-sys-body-medium);
      color: var(--mat-sys-on-surface-variant);
    }
    .facts {
      display: flex;
      flex-wrap: wrap;
      gap: 24px;
      margin: 0;
      align-self: flex-end;
    }
    dt {
      font: var(--mat-sys-label-large);
      color: var(--mat-sys-on-surface-variant);
    }
    dd {
      margin: 4px 0 0;
      font: var(--mat-sys-title-small);
    }
    .muted {
      font: var(--mat-sys-body-small);
      color: var(--mat-sys-on-surface-variant);
    }
    .up {
      color: var(--pf-gain-text);
    }
    .down {
      color: var(--pf-loss-text);
    }
    .body {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(420px, 1fr));
      gap: 16px;
      margin-top: 16px;
    }
    .trades {
      min-width: 0;
    }
    .num {
      text-align: right;
    }
    td,
    th {
      white-space: nowrap;
    }
    @media (max-width: 600px) {
      .body {
        grid-template-columns: minmax(0, 1fr);
      }
    }
  `,
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class HoldingDetailsComponent {
  private readonly books = inject(BookService);

  readonly positions = input.required<readonly Position[]>();
  readonly asOf = input.required<string>();
  /** The ISIN shown, shared with the holdings table. */
  readonly selected = model<string | null>(null);

  protected readonly current = computed(() =>
    this.positions().filter((p) => p.status === 'current'),
  );
  protected readonly closed = computed(() => this.positions().filter((p) => p.status === 'closed'));
  protected readonly position = computed(() =>
    this.positions().find((p) => p.isin === this.selected()),
  );
  protected readonly hasSales = computed(
    () => !!this.position()?.trades.some((t) => t.type === 'Sell'),
  );
  protected readonly priceText = computed(() => {
    const p = this.position();
    return p ? priceFlagText(p, this.asOf()) : '';
  });

  protected readonly chart = httpResource<PlotlyFigure>(() => {
    const isin = this.selected();
    return isin ? this.books.request('charts/holding-price', { isin }) : undefined;
  });

  protected readonly tradeColumns = ['date', 'account', 'type', 'shares', 'price', 'amount'];
  protected readonly gbp = formatGbpPence;
  protected readonly signedGbp = formatSignedGbpPence;
  protected readonly date = formatIsoDate;
  protected readonly shares = (value: number) => shares.format(value);
}
