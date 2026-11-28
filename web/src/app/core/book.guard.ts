import { inject } from '@angular/core';
import {
  ActivatedRouteSnapshot,
  CanActivateFn,
  RedirectCommand,
  ResolveFn,
  Router,
  UrlTree,
} from '@angular/router';

import { BookService } from './book.service';

function bookId(route: ActivatedRouteSnapshot): string | undefined {
  for (let r: ActivatedRouteSnapshot | null = route; r; r = r.parent) {
    if (r.params['bookId']) {
      return r.params['bookId'] as string;
    }
  }
  return undefined;
}

export const versionLoadedGuard: CanActivateFn = (route) =>
  inject(BookService).meta() !== null || inject(Router).parseUrl(`/books/${bookId(route)}/history`);

export const holdingsGuard: CanActivateFn = (route) =>
  inject(BookService).meta()?.has_holdings === true ||
  inject(Router).parseUrl(`/books/${bookId(route)}/overview`);

/**
 * Guards run before resolvers, so a guard on the book's pages would see the
 * previously loaded Book. Running it as a resolver puts it after `bookResolver`.
 */
export function guardAsResolver(guard: CanActivateFn): ResolveFn<boolean | RedirectCommand> {
  return (route, state) => {
    const result = guard(route, state) as boolean | UrlTree;
    return result === true || result === false ? result : new RedirectCommand(result);
  };
}

/** Leaving a Book (the Books list, a new Book) drops its state from the toolbar. */
export const leaveBookGuard: CanActivateFn = () => {
  inject(BookService).clear();
  return true;
};

/** The Manage pages always edit the latest Book, so a `?v=` is dropped (replacing the entry). */
export const dropVersionGuard: CanActivateFn = (_route, state) => {
  const tree = inject(Router).parseUrl(state.url);
  if (!('v' in tree.queryParams)) {
    return true;
  }
  delete tree.queryParams['v'];
  return new RedirectCommand(tree, { replaceUrl: true });
};
