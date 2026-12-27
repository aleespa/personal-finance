import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { MatIconModule } from '@angular/material/icon';

import { BookService } from '../core/book.service';

/** The rates the totals in pounds use, and any warning about them; nothing when every account is in pounds. */
@Component({
  selector: 'app-exchange-rates',
  imports: [MatIconModule],
  template: `
    @if (rates(); as r) {
      @if (r.rates.length) {
        <p class="line">
          <mat-icon>currency_exchange</mat-icon>
          <span
            >Totals are in pounds, at each day's exchange rate. Latest:
            {{ r.rates.join(', ') }}.</span
          >
        </p>
      }
      @for (warning of r.warnings; track warning) {
        <p class="line warn" role="status">
          <mat-icon>warning</mat-icon><span>{{ warning }}</span>
        </p>
      }
    }
  `,
  styles: `
    .line {
      display: flex;
      align-items: center;
      gap: 8px;
      margin: 0 0 16px;
      font: var(--mat-sys-body-medium);
      color: var(--mat-sys-on-surface-variant);
    }
    mat-icon {
      flex: none;
    }
    .warn mat-icon {
      color: var(--pf-warning-text);
    }
  `,
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ExchangeRatesComponent {
  private readonly workbook = inject(BookService);
  protected readonly rates = computed(() => this.workbook.meta()?.exchange_rates);
}
