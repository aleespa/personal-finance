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

import { AccountStats, AccountsTable, EntriesTable, PlotlyFigure } from '../../core/models';
import { BookService } from '../../core/book.service';
import { ChartCardComponent } from '../../shared/chart-card.component';
import { errorMessage } from '../../shared/errors';
import { formatGbp, formatIsoDate, formatSignedGbp } from '../../shared/format';
import { AccountsTableComponent } from './accounts-table.component';
import { EntriesTableComponent } from './entries-table.component';

/** How many stale account names to list before "and N more". */
const STALE_NAMES_SHOWN = 3;

@Component({
  selector: 'app-accounts-page',
  imports: [
    AccountsTableComponent,
    ChartCardComponent,
    EntriesTableComponent,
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

  /** Active accounts with no entry for longer than the server's threshold. */
  protected readonly freshness = computed(() => {
    const table = this.table.value();
    if (!table) {
      return null;
    }
    const stale = table.accounts.filter((a) => a.stale).map((a) => a.id);
    const listed = stale.slice(0, STALE_NAMES_SHOWN).join(', ');
    const more = stale.length - STALE_NAMES_SHOWN;
    return {
      count: stale.length,
      days: table.stale_after_days,
      names: more > 0 ? `${listed} and ${more} more` : listed,
    };
  });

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
      return rows?.reduce<AccountStats | undefined>((best, r) => (!best || r.balance > best.balance ? r : best), undefined)?.id;
    },
  });
  protected readonly selected = computed(() =>
    this.table.value()?.accounts.find((a) => a.id === this.account()),
  );

  /** The entries editor for the shown account; only on the latest version (Holdings has no uid). */
  protected readonly editEntriesLink = computed(() => {
    const meta = this.workbook.meta();
    const uid = meta?.accounts.find((a) => a.id === this.account())?.uid;
    return meta && uid && this.workbook.isLatest()
      ? ['/books', meta.book_id, 'manage', 'accounts', uid, 'entries']
      : null;
  });

  protected readonly smooth = signal(true);
  protected readonly view = signal<'bank' | 'account'>('bank');

  private request(path: string, params: Record<string, string | boolean> = {}) {
    const account = this.account();
    return account === undefined ? undefined : this.workbook.request(path, { account, ...params });
  }

  protected readonly accountLine = httpResource<PlotlyFigure>(() =>
    this.request('charts/account-line', { smooth: this.smooth() }),
  );
  protected readonly flows = httpResource<PlotlyFigure>(() => this.request('charts/account-flows'));
  protected readonly activity = httpResource<PlotlyFigure>(() => this.request('charts/account-activity'));
  protected readonly entries = httpResource<EntriesTable>(() => this.request('entries'));
  protected readonly entriesError = computed(() => errorMessage(this.entries.error()));

  protected readonly byBank = httpResource<PlotlyFigure>(() =>
    this.workbook.request('charts/balances-by-bank', { view: this.view() }),
  );

  protected readonly gbp = formatGbp;
  protected readonly signedGbp = formatSignedGbp;
  protected readonly date = formatIsoDate;
}
