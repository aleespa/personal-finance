import { DatePipe } from '@angular/common';
import { httpResource } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatDialog } from '@angular/material/dialog';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatTableModule } from '@angular/material/table';

import { ApiService } from '../../core/api.service';
import { BookService } from '../../core/book.service';
import { BankRow, BanksTable } from '../../core/models';
import { errorMessage } from '../../shared/errors';
import { formatGbp, formatInteger, formatSignedGbp } from '../../shared/format';
import { BankColorDialog, BankColorDialogData } from './bank-color.dialog';

/** Holdings keeps its name; only its colour can change. */
const HOLDINGS = 'Holdings';

/** The Overview's per-bank summary; colours and names are editable on the latest version. */
@Component({
  selector: 'app-banks-card',
  imports: [
    DatePipe,
    MatButtonModule,
    MatCardModule,
    MatIconModule,
    MatProgressSpinnerModule,
    MatTableModule,
  ],
  templateUrl: './banks-card.component.html',
  styleUrl: './banks-card.component.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class BanksCardComponent {
  private readonly books = inject(BookService);
  private readonly api = inject(ApiService);
  private readonly dialog = inject(MatDialog);

  protected readonly table = httpResource<BanksTable>(() => this.books.url('banks'));
  protected readonly loadError = computed(() => errorMessage(this.table.error()));
  protected readonly editable = this.books.isLatest;
  protected readonly columns = ['color', 'name', 'accounts', 'balance', 'delta', 'first', 'transactions'];

  /** The bank being renamed, and the name typed so far. */
  protected readonly renaming = signal<string | null>(null);
  protected readonly draft = signal('');
  protected readonly renameError = signal<string | null>(null);

  protected readonly gbp = formatGbp;
  protected readonly signedGbp = formatSignedGbp;
  protected readonly int = formatInteger;

  protected canEdit(row: BankRow): boolean {
    return this.editable() && row.editable && row.bank_uid !== null;
  }

  protected canRename(row: BankRow): boolean {
    return this.canEdit(row) && row.name !== HOLDINGS;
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
