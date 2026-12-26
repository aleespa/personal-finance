import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { catchError, map, of } from 'rxjs';

import { AuthService } from './auth.service';

/** Sends anyone who isn't signed in to the login page, and back here afterwards. */
export const authGuard: CanActivateFn = (_route, state) => {
  const auth = inject(AuthService);
  const router = inject(Router);
  if (auth.user()) {
    return true;
  }
  return auth.load().pipe(
    map(
      (user) =>
        user !== null || router.createUrlTree(['/login'], { queryParams: { next: state.url } }),
    ),
    // The server is unreachable: the page itself says so.
    catchError(() => of(true)),
  );
};
