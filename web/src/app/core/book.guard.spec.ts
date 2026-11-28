import { TestBed } from '@angular/core/testing';
import { ActivatedRouteSnapshot, RouterStateSnapshot, UrlTree, provideRouter } from '@angular/router';

import { holdingsGuard, versionLoadedGuard } from './book.guard';
import { BookService } from './book.service';
import { VersionMeta } from './models';

const META: VersionMeta = {
  book_id: 'abc',
  update: 1,
  as_of: '2025-03-01',
  accounts: [],
  date_min: '2025-01-01',
  date_max: '2025-03-01',
  years: [2025],
  months: ['2025-03-31'],
  has_holdings: false,
};

describe('book guards', () => {
  const route = { params: { bookId: 'abc' }, parent: null } as unknown as ActivatedRouteSnapshot;
  const state = {} as RouterStateSnapshot;

  beforeEach(() => TestBed.configureTestingModule({ providers: [provideRouter([])] }));

  const run = (guard: typeof versionLoadedGuard) =>
    TestBed.runInInjectionContext(() => guard(route, state));

  it('sends the user to the history when the Book has no version', () => {
    const result = run(versionLoadedGuard);
    expect(result instanceof UrlTree && result.toString()).toBe('/books/abc/history');
  });

  it('allows navigation once a version is loaded', () => {
    TestBed.inject(BookService).meta.set(META);
    expect(run(versionLoadedGuard)).toBe(true);
  });

  it('keeps the investments tab closed without holdings', () => {
    TestBed.inject(BookService).meta.set(META);
    const result = run(holdingsGuard);
    expect(result instanceof UrlTree && result.toString()).toBe('/books/abc/overview');
  });

  it('opens the investments tab with holdings', () => {
    TestBed.inject(BookService).meta.set({ ...META, has_holdings: true });
    expect(run(holdingsGuard)).toBe(true);
  });
});
