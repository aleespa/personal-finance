import { DatePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatChipsModule } from '@angular/material/chips';
import { MatDialog } from '@angular/material/dialog';
import { MatIconModule } from '@angular/material/icon';
import { MatSortModule, Sort } from '@angular/material/sort';
import { MatTableModule } from '@angular/material/table';
import { Router, RouterLink } from '@angular/router';

import { ApiService } from '../../core/api.service';
import { BookService } from '../../core/book.service';
import { BookInfo, UpdateInfo } from '../../core/models';
import { ConfirmDialog } from '../../shared/confirm-dialog.component';
import { errorMessage } from '../../shared/errors';
import { sortRows } from '../../shared/table-sort';
import { valueOf } from '../../shared/resource';

@Component({
  selector: 'app-history-page',
  imports: [DatePipe, MatButtonModule, MatChipsModule, MatIconModule, MatSortModule, MatTableModule, RouterLink],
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
  protected readonly columns = ['seq', 'date', 'as_of', 'kind', 'summary', 'actions'];
  protected readonly sort = signal<Sort>({ active: '', direction: '' });
  protected readonly rows = computed(() =>
    sortRows(valueOf(this.bookService.updates) ?? [], this.sort(), {
      seq: (u) => u.seq,
      date: (u) => u.created_at,
    }),
  );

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

  /**
   * After an undo, show the new latest version. Setting it here rather than
   * navigating matters: the URL is usually unchanged, so no resolver would run.
   */
  private refresh(id: string): void {
    this.bookService.showLatest(id).subscribe({
      next: () => {
        this.bookService.updates.reload();
        const tree = this.router.parseUrl(this.router.url);
        if ('v' in tree.queryParams) {
          delete tree.queryParams['v'];
          void this.router.navigateByUrl(tree);
        }
      },
      error: (error: unknown) => this.error.set(errorMessage(error) ?? 'Could not refresh.'),
    });
  }
}
