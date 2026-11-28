import { HttpErrorResponse } from '@angular/common/http';
import { inject } from '@angular/core';
import { RedirectCommand, ResolveFn, Router } from '@angular/router';
import { catchError, map, of, switchMap, tap, throwError } from 'rxjs';

import { ApiService } from './api.service';
import { BookService } from './book.service';

/**
 * Loads the Book and the version named by `?v=` (the latest by default) before
 * the book's pages render. A version that no longer exists (409) falls back to
 * the same page without `v`.
 */
export const bookResolver: ResolveFn<boolean | RedirectCommand> = (route, state) => {
  const api = inject(ApiService);
  const books = inject(BookService);
  const router = inject(Router);
  const id = route.params['bookId'] as string;
  const requested = route.queryParams['v'] as string | undefined;

  return api.getBook(id).pipe(
    tap((book) => books.book.set(book)),
    switchMap((book) => {
      const seq = requested === undefined ? book.latest_update : Number(requested);
      if (seq === null) {
        books.meta.set(null);
        return of<boolean | RedirectCommand>(true);
      }
      return api.versionMeta(id, seq).pipe(
        tap((meta) => books.meta.set(meta)),
        map((): boolean | RedirectCommand => true),
        catchError((error: unknown) => {
          if (requested !== undefined && error instanceof HttpErrorResponse && error.status === 409) {
            const tree = router.parseUrl(state.url);
            delete tree.queryParams['v'];
            return of(new RedirectCommand(tree));
          }
          return throwError(() => error);
        }),
      );
    }),
  );
};
