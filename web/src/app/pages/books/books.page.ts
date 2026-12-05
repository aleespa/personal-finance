import { DatePipe } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  computed,
  effect,
  inject,
  signal,
  viewChild,
} from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatDialog } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { MatSortModule, Sort } from '@angular/material/sort';
import { MatTableModule } from '@angular/material/table';
import { Router, RouterLink } from '@angular/router';

import { ApiService } from '../../core/api.service';
import { BookInfo } from '../../core/models';
import { ConfirmDialog } from '../../shared/confirm-dialog.component';
import { errorMessage } from '../../shared/errors';
import { sortRows } from '../../shared/table-sort';
import { NameDialog } from '../../shared/name-dialog.component';

@Component({
  selector: 'app-books-page',
  imports: [
    DatePipe,
    MatButtonModule,
    MatFormFieldModule,
    MatIconModule,
    MatInputModule,
    MatSortModule,
    MatTableModule,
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
  protected readonly columns = ['name', 'created', 'updates', 'actions'];
  protected readonly sort = signal<Sort>({ active: '', direction: '' });
  protected readonly rows = computed(() =>
    sortRows(this.books() ?? [], this.sort(), {
      name: (b) => b.name,
      created: (b) => b.created_at,
    }),
  );
  protected readonly renaming = signal<string | null>(null);
  protected readonly error = signal<string | null>(null);
  protected readonly restoring = signal(false);

  private readonly renameInput = viewChild<ElementRef<HTMLInputElement>>('renameInput');

  constructor() {
    effect(() => {
      const input = this.renameInput()?.nativeElement;
      input?.focus();
      input?.select();
    });
    this.api.listBooks().subscribe({
      next: (books) => this.books.set(books),
      error: (error: unknown) => {
        this.books.set([]);
        this.error.set(errorMessage(error) ?? 'Could not load Books.');
      },
    });
  }

  protected newEmpty(): void {
    this.dialog
      .open<NameDialog, unknown, string>(NameDialog, {
        data: { title: 'New empty Book', label: 'Book name', confirmLabel: 'Create' },
      })
      .afterClosed()
      .subscribe((name) => {
        if (!name) {
          return;
        }
        this.error.set(null);
        this.api.createBook(name).subscribe({
          next: (book) => void this.router.navigateByUrl(`/books/${book.id}/history`),
          error: (error: unknown) => this.error.set(errorMessage(error) ?? 'Could not create.'),
        });
      });
  }

  protected backupUrl(book: BookInfo): string {
    return `/api/books/${book.id}/backup`;
  }

  protected restore(input: HTMLInputElement): void {
    const file = input.files?.[0];
    if (!file) {
      return;
    }
    this.restoring.set(true);
    this.error.set(null);
    const done = () => {
      // Reset so picking the same file again still fires `change`.
      input.value = '';
      this.restoring.set(false);
    };
    this.api.restoreBook(file).subscribe({
      next: (book) => {
        done();
        void this.router.navigateByUrl(this.link(book));
      },
      error: (error: unknown) => {
        done();
        this.error.set(errorMessage(error) ?? 'Could not restore.');
      },
    });
  }

  protected link(book: BookInfo): string {
    const page = book.latest_update === null ? 'history' : 'overview';
    return `/books/${book.id}/${page}`;
  }

  protected open(book: BookInfo): void {
    void this.router.navigateByUrl(this.link(book));
  }

  protected startRename(book: BookInfo): void {
    this.renaming.set(book.id);
  }

  protected rename(book: BookInfo, value: string): void {
    if (this.renaming() !== book.id) {
      return;
    }
    const name = value.trim();
    this.renaming.set(null);
    if (!name || name === book.name) {
      return;
    }
    this.error.set(null);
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
        this.error.set(null);
        this.api.deleteBook(book.id).subscribe({
          next: () => this.books.update((books) => books?.filter((b) => b.id !== book.id)),
          error: (error: unknown) => this.error.set(errorMessage(error) ?? 'Could not delete.'),
        });
      });
  }
}
