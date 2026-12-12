import { httpResource } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, computed, inject, linkedSignal } from '@angular/core';
import { MatCardModule } from '@angular/material/card';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';

import { BookService } from '../../core/book.service';
import { InvestmentReturns, Investments, PlotlyFigure } from '../../core/models';
import { ChartCardComponent } from '../../shared/chart-card.component';
import { errorMessage } from '../../shared/errors';
import { formatGbpPence, formatIsoDate, formatSignedGbpPence } from '../../shared/format';
import { CompareCardComponent } from './compare-card.component';
import { HoldingDetailsComponent } from './holding-details.component';
import { HoldingsTableComponent } from './holdings-table.component';

const signedPercent = new Intl.NumberFormat('en-GB', {
  style: 'percent',
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
  signDisplay: 'exceptZero',
});

@Component({
  selector: 'app-investments-page',
  imports: [
    ChartCardComponent,
    CompareCardComponent,
    HoldingDetailsComponent,
    HoldingsTableComponent,
    MatCardModule,
    MatProgressSpinnerModule,
  ],
  templateUrl: './investments.page.html',
  styleUrl: './investments.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class InvestmentsPage {
  private readonly books = inject(BookService);

  protected readonly investments = httpResource<Investments>(() =>
    this.books.request('investments'),
  );
  protected readonly error = computed(() => errorMessage(this.investments.error()));
  protected readonly positions = computed(() => this.investments.value()?.positions ?? []);

  /** Market data for the table's 1Y columns; slower, so it loads on its own. */
  protected readonly returns = httpResource<InvestmentReturns>(() =>
    this.investments.hasValue() ? this.books.request('investments/returns') : undefined,
  );
  protected readonly returnsUnavailable = computed(() => !!this.returns.error());

  /** The holding in the details panel: kept while it exists, else the largest. */
  protected readonly selected = linkedSignal<string[], string | null>({
    source: () => this.positions().map((p) => p.isin),
    computation: (isins, previous) =>
      previous?.value && isins.includes(previous.value) ? previous.value : (isins[0] ?? null),
  });
  protected readonly selectedTicker = computed(
    () => this.positions().find((p) => p.isin === this.selected())?.ticker ?? null,
  );

  protected readonly portfolio = httpResource<PlotlyFigure>(() =>
    this.books.request('charts/portfolio-value'),
  );
  protected readonly correlation = httpResource<PlotlyFigure>(() =>
    this.books.request('charts/holdings-correlation'),
  );

  protected readonly gbp = formatGbpPence;
  protected readonly signedGbp = formatSignedGbpPence;
  protected readonly date = formatIsoDate;
  protected readonly signedPercent = (value: number) => signedPercent.format(value);
}
