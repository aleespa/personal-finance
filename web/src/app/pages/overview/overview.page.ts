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
import { MatDatepickerModule } from '@angular/material/datepicker';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatSelectModule } from '@angular/material/select';
import { RouterLink } from '@angular/router';

import { PlotlyFigure, Summary } from '../../core/models';
import { BookService } from '../../core/book.service';
import { ChartCardComponent } from '../../shared/chart-card.component';
import { DateTextCheck } from '../../shared/date-text-check.directive';
import { parseIsoDate, toIsoDate } from '../../shared/dates';
import { provideDayFirstDateAdapter } from '../../shared/day-first-date-adapter';
import { errorMessage } from '../../shared/errors';
import { ExchangeRatesComponent } from '../../shared/exchange-rates.component';
import { formatGbp, formatInteger, formatSignedGbp, unpricedNote } from '../../shared/format';
import { valueOf } from '../../shared/resource';

@Component({
  selector: 'app-overview-page',
  imports: [
    ChartCardComponent,
    DateTextCheck,
    ExchangeRatesComponent,
    MatCardModule,
    MatCheckboxModule,
    MatDatepickerModule,
    MatFormFieldModule,
    MatIconModule,
    MatInputModule,
    MatProgressSpinnerModule,
    MatSelectModule,
    RouterLink,
  ],
  providers: [provideDayFirstDateAdapter()],
  templateUrl: './overview.page.html',
  styleUrl: './overview.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class OverviewPage {
  private readonly workbook = inject(BookService);

  protected readonly years = computed(() => this.workbook.meta()?.years ?? []);
  protected readonly year = linkedSignal(() => this.years()[0]);

  protected readonly summary = httpResource<Summary>(() => this.workbook.url('summary'));
  protected readonly summaryError = computed(() => errorMessage(this.summary.error()));

  /** The coverage sentence; null when every account is fully covered. */
  protected readonly coverageLine = computed(() => {
    const s = valueOf(this.summary);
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

  /** The treemap's day (ISO); the version's last day until one is picked. */
  protected readonly minDate = computed(() => this.dateOf(this.workbook.meta()?.date_min));
  protected readonly maxDate = computed(() => this.dateOf(this.workbook.meta()?.date_max));
  protected readonly day = linkedSignal(() => this.workbook.meta()?.date_max);
  /** A Date per day, not per change detection, so typed text doesn't snap back. */
  protected readonly dayDate = computed(() => this.dateOf(this.day()));
  protected readonly dayBad = signal(false);
  protected setDay(value: Date | null): void {
    if (value) {
      this.day.set(toIsoDate(value));
    }
  }
  protected readonly treemap = httpResource<PlotlyFigure>(() => {
    const day = this.day();
    return this.workbook.request('charts/balance-treemap', day ? { date: day } : {});
  });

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

  /** Balances: the total line ('none', smoothed over `window` days) or month-end by bank or account. */
  protected readonly view = signal<'none' | 'bank' | 'account'>('none');
  protected readonly window = signal(7);
  protected readonly windows = [
    { days: 1, label: 'Daily' },
    { days: 7, label: '7-day' },
    { days: 30, label: '30-day' },
    { days: 90, label: '90-day' },
  ];
  protected readonly balancesTitle = computed(() => {
    const view = this.view();
    if (view !== 'none') {
      return `Month-end balances by ${view}`;
    }
    const days = this.window();
    return days === 1 ? 'Balances (daily)' : `Balances (${days}-day average)`;
  });
  protected readonly balances = httpResource<PlotlyFigure>(() => {
    const view = this.view();
    return view === 'none'
      ? this.workbook.request('charts/account-line', { account: 'total', window: this.window() })
      : this.workbook.request('charts/balances-by-bank', { view });
  });

  private dateOf(iso: string | undefined): Date | null {
    return iso ? parseIsoDate(iso) : null;
  }

  protected readonly gbp = formatGbp;
  protected readonly signedGbp = formatSignedGbp;
  protected readonly unpricedNote = unpricedNote;
  protected readonly int = formatInteger;
}
