import { NgTemplateOutlet } from '@angular/common';
import { httpResource } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatDialog } from '@angular/material/dialog';
import { MatIconModule } from '@angular/material/icon';
import { MatMenuModule } from '@angular/material/menu';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { RouterLink } from '@angular/router';

import { ApiService } from '../../core/api.service';
import { BookService } from '../../core/book.service';
import { BankRow, BanksTable } from '../../core/models';
import { ThemeService } from '../../core/theme.service';
import { themedColor } from '../../shared/chart-theme';
import { errorMessage } from '../../shared/errors';
import { ExchangeRatesComponent } from '../../shared/exchange-rates.component';
import { formatGbp, formatSignedGbp } from '../../shared/format';
import { valueOf } from '../../shared/resource';
import { BankColorDialog, BankColorDialogData } from './bank-color.dialog';

/**
 * One card per bank: balance, change, share of the total and its accounts. Colours and names
 * are editable on the latest version.
 */
@Component({
  selector: 'app-bank-cards',
  imports: [
    ExchangeRatesComponent,
    MatButtonModule,
    MatCardModule,
    MatIconModule,
    MatMenuModule,
    MatProgressSpinnerModule,
    NgTemplateOutlet,
    RouterLink,
  ],
  templateUrl: './bank-cards.component.html',
  styleUrl: './bank-cards.component.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class BankCardsComponent {
  private readonly books = inject(BookService);
  private readonly api = inject(ApiService);
  private readonly dialog = inject(MatDialog);

  protected readonly table = httpResource<BanksTable>(() => this.books.url('banks'));
  protected readonly loadError = computed(() => errorMessage(this.table.error()));
  protected readonly editable = this.books.isLatest;
  private readonly theme = inject(ThemeService);
  protected readonly bookId = computed(() => this.books.meta()?.book_id);

  /** The bank's colour as the charts draw it in this theme (near-black lifted in dark mode). */
  protected color(row: BankRow): string {
    return themedColor(row.color, this.theme.mode());
  }

  /** Under 50p either way counts as no change. */
  protected changed(delta: number): boolean {
    return Math.abs(delta) >= 0.5;
  }

  /** Largest balance first; "No bank" and banks without entries last. */
  private readonly sorted = computed(() => {
    const last = (row: BankRow) => !row.editable || row.account_list.every((a) => a.balance === null);
    return [...(valueOf(this.table)?.rows ?? [])].sort(
      (a, b) => Number(last(a)) - Number(last(b)) || b.balance - a.balance,
    );
  });
  /** Banks with at least one active account. */
  protected readonly active = computed(() => this.sorted().filter((row) => !this.isOld(row)));
  /** Banks whose accounts are all closed (or that have none): shown apart, at the bottom. */
  protected readonly old = computed(() => this.sorted().filter((row) => this.isOld(row)));

  private isOld(row: BankRow): boolean {
    return row.accounts === row.closed_accounts;
  }

  protected percent(share: number): string {
    return `${Math.round(share * 100)}% of your total`;
  }

  protected barWidth(share: number): string {
    return `${(share * 100).toFixed(1)}%`;
  }

  protected countText(row: BankRow): string {
    const count = `${row.accounts} ${row.accounts === 1 ? 'account' : 'accounts'}`;
    return row.closed_accounts ? `${count} · ${row.closed_accounts} closed` : count;
  }

  /** The bank being renamed, and the name typed so far. */
  protected readonly renaming = signal<string | null>(null);
  protected readonly draft = signal('');
  protected readonly renameError = signal<string | null>(null);

  protected readonly gbp = formatGbp;
  protected readonly signedGbp = formatSignedGbp;

  protected canEdit(row: BankRow): boolean {
    return this.editable() && row.editable && row.bank_uid !== null;
  }

  protected openColor(row: BankRow): void {
    const meta = this.books.meta();
    if (!meta || !row.bank_uid) {
      return;
    }
    const data: BankColorDialogData = {
      bookId: meta.book_id,
      bankUid: row.bank_uid,
      base: meta.update,
      name: row.name,
      color: row.color,
    };
    this.dialog
      .open<BankColorDialog, BankColorDialogData, boolean>(BankColorDialog, { data })
      .afterClosed()
      .subscribe((saved) => {
        if (saved) {
          this.books.afterSave(meta.book_id).subscribe();
        }
      });
  }

  protected startRename(row: BankRow): void {
    this.renaming.set(row.bank_uid);
    this.draft.set(row.name);
    this.renameError.set(null);
  }

  protected cancelRename(): void {
    this.renaming.set(null);
    this.renameError.set(null);
  }

  protected saveRename(row: BankRow): void {
    const meta = this.books.meta();
    const name = this.draft().trim();
    if (!meta || !row.bank_uid) {
      return;
    }
    if (name === row.name) {
      this.cancelRename();
      return;
    }
    this.api.editBank(meta.book_id, row.bank_uid, meta.update, { name }).subscribe({
      next: () => {
        this.renaming.set(null);
        this.books.afterSave(meta.book_id).subscribe();
      },
      error: (error) => this.renameError.set(errorMessage(error)),
    });
  }
}
