import { DatePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatChipsModule } from '@angular/material/chips';
import { MatDialog } from '@angular/material/dialog';
import { MatIconModule } from '@angular/material/icon';
import { Router, RouterLink } from '@angular/router';

import { ApiService } from '../../core/api.service';
import { BookService } from '../../core/book.service';
import { BookInfo, UpdateInfo } from '../../core/models';
import { ConfirmDialog } from '../../shared/confirm-dialog.component';
import { errorMessage } from '../../shared/errors';

@Component({
  selector: 'app-history-page',
  imports: [DatePipe, MatButtonModule, MatChipsModule, MatIconModule, RouterLink],
  templateUrl: './history.page.html',
  styleUrl: './history.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class HistoryPage {
  private readonly api = inject(ApiService);
  private readonly dialog = inject(MatDialog);
  private readonly router = inject(Router);
  protected readonly bookService = inject(BookService);

  protected readonly error = signal<string | null>(null);

  protected fileUrl(book: BookInfo, update: UpdateInfo): string {
    return `/api/books/${book.id}/updates/${update.seq}/file`;
  }

  protected undo(book: BookInfo, update: UpdateInfo): void {
    this.dialog
      .open(ConfirmDialog, {
        data: {
          title: 'Undo update',
          message: `Undo update #${update.seq}? This removes: ${update.summary}`,
          confirmLabel: 'Undo',
        },
      })
      .afterClosed()
      .subscribe((confirmed) => {
        if (confirmed !== true) {
          return;
        }
        this.error.set(null);
        this.api.undo(book.id, update.seq).subscribe({
          next: () => this.refresh(book.id),
          error: (error: unknown) => this.error.set(errorMessage(error) ?? 'Could not undo.'),
        });
      });
  }

  private refresh(id: string): void {
    this.api.getBook(id).subscribe({
      next: (book) => {
        this.bookService.book.set(book);
        this.bookService.updates.reload();
        void this.router.navigateByUrl(`/books/${id}/history`);
      },
      error: (error: unknown) => this.error.set(errorMessage(error) ?? 'Could not refresh.'),
    });
  }
}
