import { Route, Routes } from '@angular/router';

import { authGuard } from './core/auth.guard';
import {
  dropVersionGuard,
  guardAsResolver,
  holdingsGuard,
  leaveBookGuard,
  versionLoadedGuard,
} from './core/book.guard';
import { bookResolver } from './core/book.resolver';
import { unsavedChangesGuard } from './core/unsaved-changes.guard';

// Guards run before resolvers, so these checks run as resolvers: they have to
// see the version that `bookResolver` has just loaded.
const needsVersion = {
  runGuardsAndResolvers: 'paramsOrQueryParamsChange',
  resolve: { version: guardAsResolver(versionLoadedGuard) },
} as const;

// The Manage pages edit the latest Book and need no loaded version, so `?v=` is dropped.
const manage: Route = {
  canActivate: [dropVersionGuard],
  runGuardsAndResolvers: 'paramsOrQueryParamsChange',
};

export const routes: Routes = [
  {
    path: 'login',
    canActivate: [leaveBookGuard],
    title: 'Sign in - Personal Finance',
    loadComponent: () => import('./pages/login/login.page').then((m) => m.LoginPage),
  },
  {
    path: 'books',
    pathMatch: 'full',
    canActivate: [authGuard, leaveBookGuard],
    title: 'Books - Personal Finance',
    loadComponent: () => import('./pages/books/books.page').then((m) => m.BooksPage),
  },
  {
    path: 'books/new',
    canActivate: [authGuard, leaveBookGuard],
    title: 'New Book - Personal Finance',
    loadComponent: () => import('./pages/new-book/new-book.page').then((m) => m.NewBookPage),
  },
  {
    path: 'books/:bookId',
    canActivate: [authGuard],
    runGuardsAndResolvers: 'paramsOrQueryParamsChange',
    resolve: { book: bookResolver },
    children: [
      {
        path: 'overview',
        title: 'Overview - Personal Finance',
        ...needsVersion,
        loadComponent: () => import('./pages/overview/overview.page').then((m) => m.OverviewPage),
      },
      {
        path: 'banks',
        title: 'Banks - Personal Finance',
        ...needsVersion,
        loadComponent: () => import('./pages/banks/banks.page').then((m) => m.BanksPage),
      },
      {
        path: 'accounts',
        title: 'Accounts - Personal Finance',
        ...needsVersion,
        loadComponent: () => import('./pages/accounts/accounts.page').then((m) => m.AccountsPage),
      },
      {
        path: 'coverage',
        title: 'Coverage - Personal Finance',
        ...needsVersion,
        loadComponent: () => import('./pages/coverage/coverage.page').then((m) => m.CoveragePage),
      },
      {
        path: 'investments',
        title: 'Investments - Personal Finance',
        runGuardsAndResolvers: 'paramsOrQueryParamsChange',
        resolve: {
          version: guardAsResolver(versionLoadedGuard),
          holdings: guardAsResolver(holdingsGuard),
        },
        loadComponent: () =>
          import('./pages/investments/investments.page').then((m) => m.InvestmentsPage),
      },
      // The Transactions page became the Balances grid on Accounts.
      { path: 'transactions', redirectTo: 'accounts' },
      {
        path: 'history',
        title: 'History - Personal Finance',
        loadComponent: () => import('./pages/history/history.page').then((m) => m.HistoryPage),
      },
      {
        path: 'manage/accounts',
        title: 'Manage accounts - Personal Finance',
        ...manage,
        loadComponent: () =>
          import('./pages/manage-accounts/manage-accounts.page').then((m) => m.ManageAccountsPage),
      },
      {
        path: 'manage/accounts/:uid/entries',
        title: 'Edit entries - Personal Finance',
        ...manage,
        canDeactivate: [unsavedChangesGuard],
        loadComponent: () =>
          import('./pages/entries-editor/entries-editor.page').then((m) => m.EntriesEditorPage),
      },
      {
        path: 'manage/tickers',
        title: 'Tickers - Personal Finance',
        ...manage,
        canDeactivate: [unsavedChangesGuard],
        loadComponent: () => import('./pages/tickers/tickers.page').then((m) => m.TickersPage),
      },
      {
        path: 'manage/importers',
        title: 'Importers - Personal Finance',
        ...manage,
        canDeactivate: [unsavedChangesGuard],
        loadComponent: () =>
          import('./pages/importers/importers.page').then((m) => m.ImportersPage),
      },
      {
        path: 'manage/import',
        title: 'Import - Personal Finance',
        ...manage,
        loadComponent: () => import('./pages/import/import.page').then((m) => m.ImportPage),
      },
      { path: '', pathMatch: 'full', redirectTo: 'overview' },
    ],
  },
  { path: '**', redirectTo: 'books' },
];
