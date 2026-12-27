import { httpResource } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, computed, inject, linkedSignal, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatButtonToggleModule } from '@angular/material/button-toggle';
import { MatCardModule } from '@angular/material/card';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatSelectModule } from '@angular/material/select';
import { RouterLink } from '@angular/router';

import { AccountStats, AccountsTable, CoverageTable, EntriesTable, PlotlyFigure } from '../../core/models';
import { BookService } from '../../core/book.service';
import { ChartCardComponent } from '../../shared/chart-card.component';
import { CoverageLegendComponent } from '../../shared/coverage-legend.component';
import { CoverageTimelineComponent } from '../../shared/coverage-timeline.component';
import { errorMessage } from '../../shared/errors';
import { ExchangeRatesComponent } from '../../shared/exchange-rates.component';
import { formatGbp, formatIsoDate, moneyFormat } from '../../shared/format';
import { BalancesGridComponent } from './balances-grid.component';
import { AccountsTableComponent } from './accounts-table.component';
import { EntriesTableComponent } from './entries-table.component';

@Component({
  selector: 'app-accounts-page',
  imports: [
    BalancesGridComponent,
    AccountsTableComponent,
    ChartCardComponent,
    CoverageLegendComponent,
    CoverageTimelineComponent,
    EntriesTableComponent,
    ExchangeRatesComponent,
    MatButtonModule,
    MatButtonToggleModule,
    MatCardModule,
    MatFormFieldModule,
    MatIconModule,
    MatProgressSpinnerModule,
    MatSelectModule,
    RouterLink,
  ],
  templateUrl: './accounts.page.html',
  styleUrl: './accounts.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class AccountsPage {
  private readonly workbook = inject(BookService);

  protected readonly table = httpResource<AccountsTable>(() => this.workbook.url('accounts'));
  protected readonly tableError = computed(() => errorMessage(this.table.error()));

  protected readonly accountIds = computed(() =>
    (this.workbook.meta()?.accounts ?? []).map((a) => a.id).sort((a, b) => a.localeCompare(b)),
  );

  /**
   * The account the detail section shows; set by clicking a table row or with
   * the picker. Starts on the largest balance, and keeps the user's choice
   * while it still exists.
   */
  protected readonly account = linkedSignal<AccountStats[] | undefined, string | undefined>({
    source: () => this.table.value()?.accounts,
    computation: (rows, previous) => {
      if (previous?.value && rows?.some((r) => r.id === previous.value)) {
        return previous.value;
      }
      const pounds = (r: AccountStats) => r.balance_gbp ?? -Infinity;
      return rows?.reduce<AccountStats | undefined>((best, r) => (!best || pounds(r) > pounds(best) ? r : best), undefined)?.id;
    },
  });
  protected readonly selected = computed(() =>
    this.table.value()?.accounts.find((a) => a.id === this.account()),
  );

  /** The entries editor for the shown account; only on the latest version. */
  protected readonly editEntriesLink = computed(() => {
    const meta = this.workbook.meta();
    const uid = meta?.accounts.find((a) => a.id === this.account())?.uid;
    return meta && uid && this.workbook.isLatest()
      ? ['/books', meta.book_id, 'manage', 'accounts', uid, 'entries']
      : null;
  });

  /** The balance line: a 7-day average, or the daily balance. */
  protected readonly smooth = signal(true);

  private request(path: string, params: Record<string, string | number> = {}) {
    const account = this.account();
    return account === undefined ? undefined : this.workbook.request(path, { account, ...params });
  }

  protected readonly accountLine = httpResource<PlotlyFigure>(() =>
    this.request('charts/account-line', { window: this.smooth() ? 7 : 1 }),
  );
  protected readonly flows = httpResource<PlotlyFigure>(() => this.request('charts/account-flows'));
  protected readonly activity = httpResource<PlotlyFigure>(() => this.request('charts/account-activity'));
  protected readonly hasCoverage = computed(() => this.account() !== undefined);
  protected readonly coverage = httpResource<CoverageTable>(() => this.workbook.url('coverage'));
  /** The shown account's coverage, for the legend. */
  protected readonly selectedCoverage = computed(() => {
    const accounts = this.coverage.value()?.accounts.filter((a) => a.id === this.account());
    return accounts?.length ? accounts : null;
  });
  protected readonly entries = httpResource<EntriesTable>(() => this.request('entries'));
  protected readonly entriesError = computed(() => errorMessage(this.entries.error()));

  protected readonly gbp = formatGbp;
  /** The shown account's own currency. */
  protected readonly money = computed(() => moneyFormat(this.selected()?.balance_currency ?? 'GBP'));
  protected readonly date = formatIsoDate;
  protected readonly flagText = {
    gaps: 'Has gaps',
    behind: 'Behind',
    gaps_behind: 'Has gaps, behind',
  } as const;
}
