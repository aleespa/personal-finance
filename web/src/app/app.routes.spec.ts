import { routes } from './app.routes';

describe('routes', () => {
  it('titles the Manage pages with a UTF-8 middle dot', () => {
    const book = routes.find((r) => r.path === 'books/:bookId');
    const titles = Object.fromEntries((book?.children ?? []).map((r) => [r.path, r.title]));
    expect(titles['manage/accounts']).toBe('Manage accounts · Personal Finance');
    expect(titles['manage/accounts/:uid/entries']).toBe('Edit entries · Personal Finance');
    expect(titles['manage/tickers']).toBe('Tickers · Personal Finance');
  });
});
