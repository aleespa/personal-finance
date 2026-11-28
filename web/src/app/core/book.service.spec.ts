import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { BookService } from './book.service';
import { BookInfo, VersionMeta } from './models';

const BOOK: BookInfo = {
  id: 'abc',
  name: 'Demo',
  created_at: '2026-01-01T00:00:00',
  latest_update: 2,
  updates: 2,
};

describe('BookService', () => {
  let books: BookService;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    books = TestBed.inject(BookService);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  it('afterSave shows the latest version and reloads the updates', async () => {
    books.book.set({ ...BOOK, latest_update: 1 });
    TestBed.tick();
    http.expectOne('/api/books/abc/updates').flush([]);
    books.afterSave('abc').subscribe();
    http.expectOne('/api/books/abc').flush(BOOK);
    http
      .expectOne('/api/books/abc/versions/2/meta')
      .flush({ book_id: 'abc', update: 2 } as VersionMeta);
    TestBed.tick();
    expect(books.meta()?.update).toBe(2);
    expect(books.book()?.latest_update).toBe(2);
    http.expectOne('/api/books/abc/updates').flush([]);
  });

  it('afterSave completes when the latest version cannot be built, and records why', () => {
    books.book.set({ ...BOOK, latest_update: 1 });
    books.meta.set({ book_id: 'abc', update: 1 } as VersionMeta);
    TestBed.tick();
    http.expectOne('/api/books/abc/updates').flush([]);
    const done = { complete: false, error: false };
    books.afterSave('abc').subscribe({
      complete: () => (done.complete = true),
      error: () => (done.error = true),
    });
    http.expectOne('/api/books/abc').flush(BOOK);
    http
      .expectOne('/api/books/abc/versions/2/meta')
      .flush({ detail: 'No account has entries yet.' }, { status: 409, statusText: 'Conflict' });
    expect(done).toEqual({ complete: true, error: false });
    expect(books.meta()).toBeNull();
    expect(books.book()?.latest_update).toBe(2);
    expect(books.loadError()).toBe('No account has entries yet.');
    TestBed.tick();
    http.expectOne('/api/books/abc/updates').flush([]);
  });

  it('showLatest failure clears the version and sets the reason', () => {
    books.book.set(BOOK);
    books.meta.set({ book_id: 'abc', update: 1 } as VersionMeta);
    TestBed.tick();
    http.expectOne('/api/books/abc/updates').flush([]);
    books.showLatest('abc').subscribe({ error: () => undefined });
    http.expectOne('/api/books/abc').flush(BOOK);
    http
      .expectOne('/api/books/abc/versions/2/meta')
      .flush({ detail: 'That version cannot be built.' }, { status: 409, statusText: 'Conflict' });
    expect(books.meta()).toBeNull();
    expect(books.loadError()).toBe('That version cannot be built.');
  });
});
