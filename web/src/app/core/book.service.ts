import { HttpResourceRequest, httpResource } from '@angular/common/http';
import { Injectable, computed, inject, signal } from '@angular/core';
import { Observable, catchError, map, of, switchMap, tap } from 'rxjs';

import { ApiService } from './api.service';
import { errorMessage } from '../shared/errors';
import { BookInfo, UpdateInfo, VersionMeta } from './models';

/**
 * The Book and version the dashboard is showing. Set by `bookResolver`, so it
 * is lost on reload and rebuilt from the URL (`/books/:id?v=`).
 */
@Injectable({ providedIn: 'root' })
export class BookService {
  private readonly api = inject(ApiService);

  readonly book = signal<BookInfo | null>(null);
  /** Null while no version is loaded, including a Book that has no updates yet. */
  readonly meta = signal<VersionMeta | null>(null);

  /** Why the version could not be loaded, shown on the History page. */
  readonly loadError = signal<string | null>(null);

  readonly isLatest = computed(() => this.meta()?.update === this.book()?.latest_update);

  readonly updates = httpResource<UpdateInfo[]>(() => {
    const book = this.book();
    return book ? `/api/books/${book.id}/updates` : undefined;
  });

  /**
   * URL of an endpoint of the version being shown, or undefined when none is
   * loaded. Returning undefined from an httpResource request skips the call.
   */
  url(path: string): string | undefined {
    const meta = this.meta();
    return meta ? `/api/books/${meta.book_id}/versions/${meta.update}/${path}` : undefined;
  }

  /** An httpResource request for an endpoint of the version being shown. */
  request(
    path: string,
    params?: Record<string, string | number | readonly (string | number)[]>,
  ): HttpResourceRequest | undefined {
    const url = this.url(path);
    return url === undefined ? undefined : { url, params };
  }

  /**
   * Shows the Book's latest version, setting the Book and its version together.
   * Unlike a navigation this also works when the URL doesn't change.
   */
  showLatest(id: string): Observable<void> {
    return this.api.getBook(id).pipe(
      switchMap((book) =>
        (book.latest_update === null
          ? of<VersionMeta | null>(null)
          : this.api.versionMeta(id, book.latest_update)
        ).pipe(
          tap({
            next: (meta: VersionMeta | null) => {
              this.book.set(book);
              this.meta.set(meta);
              this.loadError.set(null);
            },
            // The Book loaded but its latest version can't: keep the Book, as the resolver does.
            error: () => this.book.set(book),
          }),
        ),
      ),
      tap({
        error: (error: unknown) => {
          this.meta.set(null);
          this.loadError.set(errorMessage(error));
        },
      }),
      map(() => undefined),
    );
  }

  /**
   * After a write: show the new latest version and refresh the update list.
   * Always completes: a latest version that can't be loaded (e.g. a Book whose
   * accounts have no entries yet) is recorded in `meta` and `loadError`, so
   * callers can reload their own data on completion.
   */
  afterSave(id: string): Observable<void> {
    return this.showLatest(id).pipe(
      catchError(() => of(undefined)),
      tap(() => this.updates.reload()),
    );
  }

  clear(): void {
    this.book.set(null);
    this.meta.set(null);
    this.loadError.set(null);
  }
}
