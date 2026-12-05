import { CdkDragDrop, CdkDragStart, DragDropModule, moveItemInArray } from '@angular/cdk/drag-drop';
import { DecimalPipe } from '@angular/common';
import { HttpErrorResponse } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatChipsModule } from '@angular/material/chips';
import { MatDialog } from '@angular/material/dialog';
import { MatIconModule } from '@angular/material/icon';
import { MatMenuModule } from '@angular/material/menu';
import { MatTableModule } from '@angular/material/table';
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
    MatChipsModule,
    MatIconModule,
    MatMenuModule,
    MatTableModule,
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

  protected readonly cols = [
    'handle',
    'account_id',
    'bank',
    'type',
    'currency',
    'status',
    'entries',
    'covered',
    'gaps',
    'actions',
  ];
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
          bank_uid: account.bank_uid,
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

  protected gapsText(account: AccountListItem): string {
    const gaps = `${account.gaps} ${account.gaps === 1 ? 'gap' : 'gaps'}`;
    return `${gaps}, ${this.gapsTip(account)}`;
  }

  protected position(account: AccountListItem): number {
    return (this.list()?.accounts ?? []).findIndex((a) => a.uid === account.uid);
  }

  /**
   * CDK attaches the preview to the table body and moves the source row out of it before
   * emitting, so the placeholder (which keeps the row's place) supplies the cell widths.
   */
  protected dragStarted(event: Pick<CdkDragStart, 'source'>): void {
    const placeholder = event.source.getPlaceholderElement();
    const preview = placeholder.parentElement?.querySelector<HTMLElement>(
      ':scope > .cdk-drag-preview',
    );
    if (!preview) {
      return;
    }
    const widths = Array.from(placeholder.children).map((c) => c.getBoundingClientRect().width);
    Array.from(preview.children).forEach((cell, i) => {
      const style = (cell as HTMLElement).style;
      style.width = `${widths[i]}px`;
      style.minWidth = `${widths[i]}px`;
      style.boxSizing = 'border-box';
    });
    preview.style.display = 'table';
    preview.style.width = `${widths.reduce((sum, w) => sum + w, 0)}px`;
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
