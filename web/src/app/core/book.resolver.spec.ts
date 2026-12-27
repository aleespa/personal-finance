import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import {
  ActivatedRouteSnapshot,
  RedirectCommand,
  RouterStateSnapshot,
  provideRouter,
} from '@angular/router';
import { Observable } from 'rxjs';

import { bookResolver } from './book.resolver';
import { BookService } from './book.service';
import { BookInfo, VersionMeta } from './models';

const BOOK: BookInfo = {
  id: 'abc',
  name: 'Demo',
  created_at: '2026-01-01T00:00:00',
  latest_update: 3,
  updates: 3,
};
const META: VersionMeta = {
  book_id: 'abc',
  update: 3,
  as_of: '2025-03-01',
  accounts: [],
  date_min: '2025-01-01',
  date_max: '2025-03-01',
  years: [2025],
  months: ['2025-03-31'],
  has_holdings: false,
  exchange_rates: { rates: [], warnings: [] },
};

describe('bookResolver', () => {
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideRouter([]), provideHttpClient(), provideHttpClientTesting()],
    });
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  function resolve(v?: string, page = 'overview') {
    const route = {
      params: { bookId: 'abc' },
      queryParams: v ? { v } : {},
    } as unknown as ActivatedRouteSnapshot;
    const state = {
      url: v ? `/books/abc/${page}?v=${v}` : `/books/abc/${page}`,
    } as RouterStateSnapshot;
    let result: unknown = 'pending';
    TestBed.runInInjectionContext(() =>
      (bookResolver(route, state) as Observable<unknown>).subscribe((r) => (result = r)),
    );
    return () => result;
  }

  it('loads the latest version when there is no v', () => {
    const result = resolve();
    http.expectOne('/api/books/abc').flush(BOOK);
    http.expectOne('/api/books/abc/versions/3/meta').flush(META);
    const books = TestBed.inject(BookService);
    expect(books.book()).toEqual(BOOK);
    expect(books.meta()).toEqual(META);
    expect(books.isLatest()).toBe(true);
    expect(result()).toBe(true);
  });

  it('loads v=2 when given', () => {
    resolve('2');
    http.expectOne('/api/books/abc').flush(BOOK);
    http.expectOne('/api/books/abc/versions/2/meta').flush({ ...META, update: 2 });
    const books = TestBed.inject(BookService);
    expect(books.meta()?.update).toBe(2);
    expect(books.isLatest()).toBe(false);
  });

  it('redirects without v when the version is gone', () => {
    const result = resolve('2');
    http.expectOne('/api/books/abc').flush(BOOK);
    http
      .expectOne('/api/books/abc/versions/2/meta')
      .flush(null, { status: 409, statusText: 'Conflict' });
    const value = result();
    expect(value instanceof RedirectCommand).toBe(true);
    expect(String((value as RedirectCommand).redirectTo)).toBe('/books/abc/overview');
  });

  it('sets meta to null for a Book without updates', () => {
    resolve();
    http.expectOne('/api/books/abc').flush({ ...BOOK, latest_update: null, updates: 0 });
    const books = TestBed.inject(BookService);
    expect(books.meta()).toBeNull();
    expect(books.book()?.id).toBe('abc');
  });

  it('treats a v that is not a positive integer as absent', () => {
    const result = resolve('abc');
    http.expectNone('/api/books/abc');
    const value = result();
    expect(value instanceof RedirectCommand).toBe(true);
    expect(String((value as RedirectCommand).redirectTo)).toBe('/books/abc/overview');
  });

  it('keeps the previous Book until the new version has loaded', () => {
    const books = TestBed.inject(BookService);
    const old = { ...BOOK, id: 'old' };
    books.book.set(old);
    resolve();
    http.expectOne('/api/books/abc').flush(BOOK);
    expect(books.book()).toEqual(old);
    http.expectOne('/api/books/abc/versions/3/meta').flush(META);
    expect(books.book()).toEqual(BOOK);
  });

  function unbuildable() {
    http.expectOne('/api/books/abc').flush(BOOK);
    http
      .expectOne('/api/books/abc/versions/3/meta')
      .flush({ detail: 'No account has entries yet.' }, { status: 409, statusText: 'Conflict' });
  }

  it('opens History when the latest version cannot be built', () => {
    const result = resolve();
    unbuildable();
    const value = result();
    expect(value instanceof RedirectCommand).toBe(true);
    expect(String((value as RedirectCommand).redirectTo)).toBe('/books/abc/history');
  });

  it('stays on a Manage page when the latest version cannot be built', () => {
    for (const page of ['manage/accounts', 'manage/accounts/u1/entries', 'manage/tickers']) {
      const result = resolve(undefined, page);
      unbuildable();
      const books = TestBed.inject(BookService);
      expect(result()).toBe(true);
      expect(books.book()).toEqual(BOOK);
      expect(books.meta()).toBeNull();
      expect(books.loadError()).toBe('No account has entries yet.');
    }
  });
});
