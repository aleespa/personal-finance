import { DatePipe } from '@angular/common';
import { httpResource } from '@angular/common/http';
import {
  ChangeDetectionStrategy,
  Component,
  computed,
  inject,
  linkedSignal,
  signal,
} from '@angular/core';
import { MatCardModule } from '@angular/material/card';
import { MatCheckboxModule } from '@angular/material/checkbox';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatSelectModule } from '@angular/material/select';
import { RouterLink } from '@angular/router';

import { PlotlyFigure, Summary } from '../../core/models';
import { BookService } from '../../core/book.service';
import { BanksCardComponent } from './banks-card.component';
import { ChartCardComponent } from '../../shared/chart-card.component';
import { errorMessage } from '../../shared/errors';
import { formatGbp, formatInteger, formatSignedGbp } from '../../shared/format';

@Component({
  selector: 'app-overview-page',
  imports: [
    BanksCardComponent,
    ChartCardComponent,
    DatePipe,
    MatCardModule,
    MatCheckboxModule,
    MatFormFieldModule,
    MatIconModule,
    MatProgressSpinnerModule,
    MatSelectModule,
    RouterLink,
  ],
  templateUrl: './overview.page.html',
  styleUrl: './overview.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class OverviewPage {
  private readonly workbook = inject(BookService);

  protected readonly months = computed(() => this.workbook.meta()?.months ?? []);
  protected readonly years = computed(() => this.workbook.meta()?.years ?? []);
  protected readonly month = linkedSignal(() => this.months()[0]);
  protected readonly year = linkedSignal(() => this.years()[0]);

  protected readonly summary = httpResource<Summary>(() => this.workbook.url('summary'));
  protected readonly summaryError = computed(() => errorMessage(this.summary.error()));

  /** The coverage sentence; null when every account is fully covered. */
  protected readonly coverageLine = computed(() => {
    const s = this.summary.value();
    if (!s) {
      return undefined;
    }
    const gaps = s.accounts_with_gaps;
    const behind = s.accounts_behind;
    if (gaps + behind === 0) {
      return null;
    }
    const parts: string[] = [];
    if (gaps > 0) {
      parts.push(`${gaps} ${gaps === 1 ? 'account has' : 'accounts have'} gaps`);
    }
    if (behind > 0) {
      const noun = gaps > 0 ? '' : behind === 1 ? 'account ' : 'accounts ';
      parts.push(`${behind} ${noun}${behind === 1 ? 'is' : 'are'} behind`);
    }
    return parts.join(', ');
  });
  protected readonly bookId = computed(() => this.workbook.meta()?.book_id);

  protected readonly treemap = httpResource<PlotlyFigure>(() =>
    this.workbook.request('charts/balance-treemap', { month: this.month() }),
  );

  /** Cumulative: every year's running total from January, one line per year. */
  protected readonly cumulative = signal(false);
  protected readonly monthlyTitle = computed(() =>
    this.cumulative()
      ? 'Cumulative change in total balance, by year'
      : 'Monthly change in total balance',
  );
  protected readonly monthlyDiff = httpResource<PlotlyFigure>(() =>
    this.cumulative()
      ? this.workbook.request('charts/monthly-cumulative')
      : this.workbook.request('charts/monthly-diff', { year: this.year() }),
  );

  protected readonly totalLine = httpResource<PlotlyFigure>(() =>
    this.workbook.request('charts/account-line', { account: 'total' }),
  );

  protected readonly gbp = formatGbp;
  protected readonly signedGbp = formatSignedGbp;
  protected readonly int = formatInteger;
}
