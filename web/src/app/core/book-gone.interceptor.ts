import { HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { inject } from '@angular/core';
import { MatSnackBar } from '@angular/material/snack-bar';
import { Router } from '@angular/router';
import { catchError, throwError } from 'rxjs';

import { BookService } from './book.service';

/** A 404 on a Book URL means the Book was deleted. Send the user to the Books list. */
export const bookGoneInterceptor: HttpInterceptorFn = (req, next) => {
  const books = inject(BookService);
  const router = inject(Router);
  const snackBar = inject(MatSnackBar);

  return next(req).pipe(
    catchError((error: unknown) => {
      if (
        error instanceof HttpErrorResponse &&
        error.status === 404 &&
        req.url.startsWith('/api/books/')
      ) {
        books.clear();
        void router.navigateByUrl('/books');
        snackBar.open('That Book no longer exists.', 'OK', { duration: 6000 });
      }
      return throwError(() => error);
    }),
  );
};
