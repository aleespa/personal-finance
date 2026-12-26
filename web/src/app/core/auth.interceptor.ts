import { HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { inject } from '@angular/core';
import { catchError, switchMap, throwError } from 'rxjs';

import { AuthService } from './auth.service';

/** Here a 401 is an answer, not a session that ended. */
const HANDLED = [
  '/api/auth/login',
  '/api/auth/me',
  '/api/auth/logout',
  '/api/auth/logout-everywhere',
];

/** When the session has ended, asks the user to sign in again and repeats the request. */
export const authInterceptor: HttpInterceptorFn = (req, next) => {
  const auth = inject(AuthService);
  return next(req).pipe(
    catchError((error: unknown) =>
      error instanceof HttpErrorResponse && error.status === 401 && !HANDLED.includes(req.url)
        ? auth
            .signInAgain()
            .pipe(switchMap((signedIn) => (signedIn ? next(req) : throwError(() => error))))
        : throwError(() => error),
    ),
  );
};
