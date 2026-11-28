import { Routes } from '@angular/router';

import { guardAsResolver, holdingsGuard, leaveBookGuard, versionLoadedGuard } from './core/book.guard';
import { bookResolver } from './core/book.resolver';

// Guards run before resolvers, so these checks run as resolvers: they have to
// see the version that `bookResolver` has just loaded.
const needsVersion = {
  runGuardsAndResolvers: 'paramsOrQueryParamsChange',
  resolve: { version: guardAsResolver(versionLoadedGuard) },
} as const;

export const routes: Routes = [
  {
    path: 'books',
    pathMatch: 'full',
    canActivate: [leaveBookGuard],
    title: 'Books · Personal Finance',
    loadComponent: () => import('./pages/books/books.page').then((m) => m.BooksPage),
  },
  {
    path: 'books/new',
    canActivate: [leaveBookGuard],
    title: 'New Book · Personal Finance',
    loadComponent: () => import('./pages/new-book/new-book.page').then((m) => m.NewBookPage),
  },
  {
    path: 'books/:bookId',
    runGuardsAndResolvers: 'paramsOrQueryParamsChange',
    resolve: { book: bookResolver },
    children: [
      {
        path: 'overview',
        title: 'Overview · Personal Finance',
        ...needsVersion,
        loadComponent: () => import('./pages/overview/overview.page').then((m) => m.OverviewPage),
      },
      {
        path: 'accounts',
        title: 'Accounts · Personal Finance',
        ...needsVersion,
        loadComponent: () => import('./pages/accounts/accounts.page').then((m) => m.AccountsPage),
      },
      {
        path: 'investments',
        title: 'Investments · Personal Finance',
        runGuardsAndResolvers: 'paramsOrQueryParamsChange',
        resolve: {
          version: guardAsResolver(versionLoadedGuard),
          holdings: guardAsResolver(holdingsGuard),
        },
        loadComponent: () =>
          import('./pages/investments/investments.page').then((m) => m.InvestmentsPage),
      },
      {
        path: 'transactions',
        title: 'Transactions · Personal Finance',
        ...needsVersion,
        loadComponent: () =>
          import('./pages/transactions/transactions.page').then((m) => m.TransactionsPage),
      },
      {
        path: 'history',
        title: 'History · Personal Finance',
        loadComponent: () => import('./pages/history/history.page').then((m) => m.HistoryPage),
      },
      { path: '', pathMatch: 'full', redirectTo: 'overview' },
    ],
  },
  { path: '**', redirectTo: 'books' },
];
