import { routes } from './app.routes';
import { BanksPage } from './pages/banks/banks.page';
import { authGuard } from './core/auth.guard';
import { unsavedChangesGuard } from './core/unsaved-changes.guard';

describe('routes', () => {
  it('titles the Manage pages with a UTF-8 middle dot', () => {
    const book = routes.find((r) => r.path === 'books/:bookId');
    const titles = Object.fromEntries((book?.children ?? []).map((r) => [r.path, r.title]));
    expect(titles['manage/accounts']).toBe('Manage accounts - Personal Finance');
    expect(titles['manage/accounts/:uid/entries']).toBe('Edit entries - Personal Finance');
    expect(titles['manage/tickers']).toBe('Tickers - Personal Finance');
  });

  it('asks before leaving the editors with unsaved changes', () => {
    const book = routes.find((r) => r.path === 'books/:bookId');
    const guards = Object.fromEntries(
      (book?.children ?? []).map((r) => [r.path, r.canDeactivate ?? []]),
    );
    expect(guards['manage/accounts/:uid/entries']).toEqual([unsavedChangesGuard]);
    expect(guards['manage/tickers']).toEqual([unsavedChangesGuard]);
  });

  it('needs a signed-in user on every page but login', () => {
    const open = routes.filter((r) => !r.canActivate?.includes(authGuard)).map((r) => r.path);
    expect(open).toEqual(['login', '**']);
  });

  it('has a Banks page and sends old Transactions links to Accounts', async () => {
    const book = routes.find((r) => r.path === 'books/:bookId');
    const children = book?.children ?? [];
    const banks = children.find((r) => r.path === 'banks');
    expect(banks?.title).toBe('Banks - Personal Finance');
    expect(await banks?.loadComponent?.()).toBe(BanksPage);
    expect(children.find((r) => r.path === 'transactions')?.redirectTo).toBe('accounts');
  });
});
