import { HttpResourceRequest, httpResource } from '@angular/common/http';
import { Injectable, computed, signal } from '@angular/core';

import { BookInfo, UpdateInfo, VersionMeta } from './models';

/**
 * The Book and version the dashboard is showing. Set by `bookResolver`, so it
 * is lost on reload and rebuilt from the URL (`/books/:id?v=`).
 */
@Injectable({ providedIn: 'root' })
export class BookService {
  readonly book = signal<BookInfo | null>(null);
  /** Null while no version is loaded, including a Book that has no updates yet. */
  readonly meta = signal<VersionMeta | null>(null);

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

  clear(): void {
    this.book.set(null);
    this.meta.set(null);
  }
}
