import { httpResource } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { MatCardModule } from '@angular/material/card';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatSelectModule } from '@angular/material/select';

import { AccountsTable, PlotlyFigure } from '../../core/models';
import { WorkbookService } from '../../core/workbook.service';
import { ChartCardComponent } from '../../shared/chart-card.component';
import { errorMessage } from '../../shared/errors';
import { AccountsTableComponent } from './accounts-table.component';

/** How many stale account names to list before "and N more". */
const STALE_NAMES_SHOWN = 3;

@Component({
  selector: 'app-accounts-page',
  imports: [
    AccountsTableComponent,
    ChartCardComponent,
    MatCardModule,
    MatFormFieldModule,
    MatIconModule,
    MatProgressSpinnerModule,
    MatSelectModule,
  ],
  templateUrl: './accounts.page.html',
  styleUrl: './accounts.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class AccountsPage {
  private readonly workbook = inject(WorkbookService);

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
  /** Account shown in the balance chart; set from the picker or by clicking a table row. */
  protected readonly account = signal('total');
  protected readonly lineTitle = computed(() => {
    const account = this.account() === 'total' ? 'All accounts' : this.account();
    return `${account}: balance (7-day average)`;
  });

  protected readonly accountLine = httpResource<PlotlyFigure>(() =>
    this.workbook.request('charts/account-line', { account: this.account() }),
  );
  protected readonly view = signal<'bank' | 'account'>('bank');
  protected readonly byBank = httpResource<PlotlyFigure>(() =>
    this.workbook.request('charts/balances-by-bank', { view: this.view() }),
  );
}
