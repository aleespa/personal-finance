import { HttpErrorResponse } from '@angular/common/http';
import { inject } from '@angular/core';
import { RedirectCommand, ResolveFn, Router } from '@angular/router';
import { catchError, map, of, switchMap, tap, throwError } from 'rxjs';

import { ApiService } from './api.service';
import { errorMessage } from '../shared/errors';
import { BookService } from './book.service';

/**
 * Loads the Book and the version named by `?v=` (the latest by default) before
 * the book's pages render. A version that no longer exists (409) falls back to
 * the same page without `v`. Any other failure to load the version (other
 * than a 404, which means the Book is gone) opens the Book's History with the
 * reason, so the user is never left on a spinner. The Manage pages need no
 * version, so they open anyway (with `meta` null and `loadError` set).
 */
export const bookResolver: ResolveFn<boolean | RedirectCommand> = (route, state) => {
  const api = inject(ApiService);
  const books = inject(BookService);
  const router = inject(Router);
  const id = route.params['bookId'] as string;
  const requested = route.queryParams['v'] as string | undefined;

  const withoutV = () => {
    const tree = router.parseUrl(state.url);
    delete tree.queryParams['v'];
    return new RedirectCommand(tree);
  };
  if (requested !== undefined && !/^[1-9]\d*$/.test(requested)) {
    return of(withoutV());
  }

  // Set the Book and its version together, so nothing sees a mix of the two.
  return api.getBook(id).pipe(
    switchMap((book) => {
      const seq = requested === undefined ? book.latest_update : Number(requested);
      if (seq === null) {
        books.book.set(book);
        books.meta.set(null);
        books.loadError.set(null);
        return of<boolean | RedirectCommand>(true);
      }
      return api.versionMeta(id, seq).pipe(
        tap((meta) => {
          books.book.set(book);
          books.meta.set(meta);
          books.loadError.set(null);
        }),
        map((): boolean | RedirectCommand => true),
        catchError((error: unknown) => {
          if (
            requested !== undefined &&
            error instanceof HttpErrorResponse &&
            error.status === 409
          ) {
            return of(withoutV());
          }
          if (error instanceof HttpErrorResponse && error.status === 404) {
            return throwError(() => error);
          }
          books.book.set(book);
          books.meta.set(null);
          books.loadError.set(errorMessage(error));
          const path = state.url.split(/[?#]/)[0];
          const history = `/books/${id}/history`;
          // History shows the reason; the Manage pages edit the Book and need no version.
          const stay = path === history || path.startsWith(`/books/${id}/manage/`);
          return of<boolean | RedirectCommand>(
            stay ? true : new RedirectCommand(router.parseUrl(history)),
          );
        }),
      );
    }),
  );
};
