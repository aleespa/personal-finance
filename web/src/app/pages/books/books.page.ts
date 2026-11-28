import { DatePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatDialog } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { Router, RouterLink } from '@angular/router';

import { ApiService } from '../../core/api.service';
import { BookInfo } from '../../core/models';
import { ConfirmDialog } from '../../shared/confirm-dialog.component';
import { errorMessage } from '../../shared/errors';

@Component({
  selector: 'app-books-page',
  imports: [
    DatePipe,
    MatButtonModule,
    MatFormFieldModule,
    MatIconModule,
    MatInputModule,
    RouterLink,
  ],
  templateUrl: './books.page.html',
  styleUrl: './books.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class BooksPage {
  private readonly api = inject(ApiService);
  private readonly dialog = inject(MatDialog);
  private readonly router = inject(Router);

  /** Undefined while loading. */
  protected readonly books = signal<BookInfo[] | undefined>(undefined);
  protected readonly renaming = signal<string | null>(null);
  protected readonly error = signal<string | null>(null);

  constructor() {
    this.api.listBooks().subscribe({
      next: (books) => this.books.set(books),
      error: (error: unknown) => {
        this.books.set([]);
        this.error.set(errorMessage(error) ?? 'Could not load Books.');
      },
    });
  }

  protected open(book: BookInfo): void {
    const page = book.latest_update === null ? 'history' : 'overview';
    void this.router.navigateByUrl(`/books/${book.id}/${page}`);
  }

  protected startRename(book: BookInfo): void {
    this.renaming.set(book.id);
  }

  protected rename(book: BookInfo, value: string): void {
    const name = value.trim();
    this.renaming.set(null);
    if (!name || name === book.name) {
      return;
    }
    this.api.renameBook(book.id, name).subscribe({
      next: (updated) =>
        this.books.update((books) => books?.map((b) => (b.id === updated.id ? updated : b))),
      error: (error: unknown) => this.error.set(errorMessage(error) ?? 'Could not rename.'),
    });
  }

  protected remove(book: BookInfo): void {
    this.dialog
      .open(ConfirmDialog, {
        data: {
          title: `Delete "${book.name}"?`,
          message: 'This permanently deletes the Book, its history and its files.',
          confirmLabel: 'Delete',
          requireText: book.name,
        },
      })
      .afterClosed()
      .subscribe((confirmed) => {
        if (confirmed !== true) {
          return;
        }
        this.api.deleteBook(book.id).subscribe({
          next: () => this.books.update((books) => books?.filter((b) => b.id !== book.id)),
          error: (error: unknown) => this.error.set(errorMessage(error) ?? 'Could not delete.'),
        });
      });
  }
}
