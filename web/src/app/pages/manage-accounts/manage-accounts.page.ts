import { CdkDragDrop, CdkDragStart, DragDropModule, moveItemInArray } from '@angular/cdk/drag-drop';
import { DecimalPipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatDialog } from '@angular/material/dialog';
import { MatIconModule } from '@angular/material/icon';
import { MatMenuModule } from '@angular/material/menu';
import { MatTooltipModule } from '@angular/material/tooltip';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { Observable } from 'rxjs';

import { ApiService } from '../../core/api.service';
import { BookService } from '../../core/book.service';
import { routeParam } from '../../core/route-param';
import { AccountIn, AccountListItem, AccountsList, STALE_MESSAGE } from '../../core/models';
import { ConfirmDialog } from '../../shared/confirm-dialog.component';
import { errorMessage } from '../../shared/errors';
import { formatDmy } from '../../shared/format';
import { DeclareCoverageData, DeclareCoverageDialog } from './declare-coverage.dialog';
import {
  AccountFormData,
  AccountFormDialog,
  CloseAccountDialog,
  CloseAccountResult,
} from './account-form.dialog';

@Component({
  selector: 'app-manage-accounts-page',
  imports: [
    DecimalPipe,
    DragDropModule,
    MatButtonModule,
    MatIconModule,
    MatMenuModule,
    MatTooltipModule,
    RouterLink,
  ],
  templateUrl: './manage-accounts.page.html',
  styleUrl: './manage-accounts.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ManageAccountsPage {
  private readonly api = inject(ApiService);
  private readonly books = inject(BookService);
  private readonly dialog = inject(MatDialog);

  protected readonly bookId = routeParam(inject(ActivatedRoute), 'bookId');
  /** Undefined while loading. */
  protected readonly list = signal<AccountsList | undefined>(undefined);
  protected readonly error = signal<string | null>(null);
  protected readonly stale = signal(false);

  constructor() {
    this.reload();
  }

  private get base(): number | null {
    return this.list()?.base_update ?? null;
  }

  protected reload(): void {
    this.api.listAccounts(this.bookId).subscribe({
      next: (list) => this.list.set(list),
      error: (error: unknown) => {
        this.list.set({ base_update: null, accounts: [] });
        this.error.set(errorMessage(error) ?? 'Could not load accounts.');
      },
    });
  }

  /** The Reload button of a stale error. */
  protected reloadStale(): void {
    this.error.set(null);
    this.stale.set(false);
    this.saved();
  }

  protected closedDetail(account: AccountListItem): string {
    return account.closed_date
      ? `Closed on ${formatDmy(account.closed_date)}`
      : 'Closed at last entry';
  }

  protected dmy(value: string | null): string {
    return value ? formatDmy(value) : '—';
  }

  protected declare(account: AccountListItem): void {
    this.dialog
      .open<DeclareCoverageDialog, DeclareCoverageData, true | 'reload'>(DeclareCoverageDialog, {
        data: {
          bookId: this.bookId,
          base: this.base,
          uid: account.uid,
          accountId: account.account_id,
        },
        disableClose: true,
      })
      .afterClosed()
      .subscribe((result) => {
        if (result === true) {
          this.saved();
        } else if (result === 'reload') {
          this.reloadStale();
        }
      });
  }

  protected confirmCoverage(account: AccountListItem): void {
    this.confirm(
      `Mark ${account.account_id}'s assumed coverage as confirmed?`,
      'Its covered dates and entries stay as they are.',
      'Confirm coverage',
      () =>
        this.write(
          this.api.confirmCoverage(this.bookId, account.uid, this.base),
          'Could not confirm coverage.',
        ),
    );
  }

  protected add(): void {
    this.openForm({ bookId: this.bookId, base: this.base });
  }

  protected edit(account: AccountListItem): void {
    this.openForm({ bookId: this.bookId, base: this.base, account });
  }

  /** Escape or a click outside would drop the typed fields, so only Cancel closes the form. */
  private openForm(data: AccountFormData): void {
    this.dialog
      .open<AccountFormDialog, AccountFormData, true | 'reload'>(AccountFormDialog, {
        data,
        disableClose: true,
      })
      .afterClosed()
      .subscribe((result) => {
        if (result) {
          this.saved();
        }
      });
  }

  /** After a successful write (or a Reload): show the latest version, then refresh the list. */
  private saved(): void {
    this.books.afterSave(this.bookId).subscribe({ complete: () => this.reload() });
  }

  private fail(error: unknown, fallback: string): void {
    if (error instanceof HttpErrorResponse && error.status === 409 && isStale(error)) {
      this.error.set(STALE_MESSAGE);
      this.stale.set(true);
    } else {
      this.error.set(errorMessage(error) ?? fallback);
    }
  }

  /** Runs a write from the page; failures show above the table. */
  private write(request: Observable<unknown>, fallback: string): void {
    this.error.set(null);
    this.stale.set(false);
    request.subscribe({
      next: () => this.saved(),
      error: (error: unknown) => this.fail(error, fallback),
    });
  }

  protected toggleClosed(account: AccountListItem): void {
    this.dialog
      .open<CloseAccountDialog, unknown, CloseAccountResult>(CloseAccountDialog, {
        data: { account },
        disableClose: true,
      })
      .afterClosed()
      .subscribe((result) => {
        if (!result) {
          return;
        }
        const body: AccountIn = {
          account_id: account.account_id,
          bank: account.bank,
          account_number: account.account_number,
          type: account.type,
          currency: account.currency,
          closed: result.closed,
          closed_date: result.closed_date,
        };
        this.write(
          this.api.editAccount(this.bookId, account.uid, this.base, body),
          'Could not save.',
        );
      });
  }

  protected move(index: number, offset: -1 | 1): void {
    this.moveTo(index, index + offset);
  }

  protected gapsTip(account: AccountListItem): string {
    return `${account.gap_days} ${account.gap_days === 1 ? 'day' : 'days'} uncovered`;
  }

  /** The preview stays in the table; give each of its cells the width of the source cell. */
  protected dragStarted(event: Pick<CdkDragStart, 'source'>): void {
    const row = event.source.element.nativeElement;
    const preview = row.parentElement?.querySelector(':scope > .cdk-drag-preview');
    if (!preview) {
      return;
    }
    const widths = Array.from(row.children).map((c) => (c as HTMLElement).offsetWidth);
    Array.from(preview.children).forEach((cell, i) => {
      (cell as HTMLElement).style.width = `${widths[i]}px`;
      (cell as HTMLElement).style.boxSizing = 'border-box';
    });
    (preview as HTMLElement).style.width = `${row.offsetWidth}px`;
  }

  /** Drag and drop: saves the new order unless the row stayed where it was. */
  protected drop(event: Pick<CdkDragDrop<unknown>, 'previousIndex' | 'currentIndex'>): void {
    if (event.previousIndex !== event.currentIndex) {
      this.moveTo(event.previousIndex, event.currentIndex);
    }
  }

  private moveTo(from: number, to: number): void {
    const uids = (this.list()?.accounts ?? []).map((a) => a.uid);
    moveItemInArray(uids, from, to);
    this.write(this.api.reorderAccounts(this.bookId, this.base, uids), 'Could not reorder.');
  }

  protected remove(account: AccountListItem): void {
    this.confirm(`Delete ${account.account_id}?`, 'The account will be removed.', 'Delete', () =>
      this.deleteAccount(account, false),
    );
  }

  private confirm(title: string, message: string, confirmLabel: string, then: () => void): void {
    this.dialog
      .open(ConfirmDialog, { data: { title, message, confirmLabel } })
      .afterClosed()
      .subscribe((confirmed) => {
        if (confirmed === true) {
          then();
        }
      });
  }

  private deleteAccount(account: AccountListItem, withEntries: boolean): void {
    this.error.set(null);
    this.stale.set(false);
    this.api.deleteAccount(this.bookId, account.uid, this.base, withEntries).subscribe({
      next: () => this.saved(),
      error: (error: unknown) => {
        if (
          error instanceof HttpErrorResponse &&
          error.status === 409 &&
          !withEntries &&
          !isStale(error)
        ) {
          this.confirm(
            `Delete ${account.account_id}?`,
            `${account.account_id} has ${account.entries} entries.`,
            `Delete with its ${account.entries} entries`,
            () => this.deleteAccount(account, true),
          );
        } else {
          this.fail(error, 'Could not delete.');
        }
      },
    });
  }
}

function isStale(error: HttpErrorResponse): boolean {
  return (error.error as { detail?: unknown } | null)?.detail === STALE_MESSAGE;
}
