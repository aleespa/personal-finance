import { HttpClient, provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { MatSnackBar } from '@angular/material/snack-bar';
import { Router, provideRouter } from '@angular/router';

import { bookGoneInterceptor } from './book-gone.interceptor';
import { BookService } from './book.service';

describe('bookGoneInterceptor', () => {
  let http: HttpTestingController;
  let client: HttpClient;
  let router: Router;
  let snackBar: MatSnackBar;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideRouter([]),
        provideHttpClient(withInterceptors([bookGoneInterceptor])),
        provideHttpClientTesting(),
      ],
    });
    http = TestBed.inject(HttpTestingController);
    client = TestBed.inject(HttpClient);
    router = TestBed.inject(Router);
    snackBar = TestBed.inject(MatSnackBar);
    vi.spyOn(router, 'navigateByUrl').mockResolvedValue(true);
    vi.spyOn(snackBar, 'open').mockReturnValue(undefined as never);
  });

  it('returns to the Books list when a Book URL is 404', () => {
    const books = TestBed.inject(BookService);
    books.book.set({ id: 'x', name: 'n', created_at: '', latest_update: 1, updates: 1 });
    client.get('/api/books/x/versions/1/summary').subscribe({ error: () => undefined });
    http
      .expectOne('/api/books/x/versions/1/summary')
      .flush(null, { status: 404, statusText: 'Not Found' });

    expect(router.navigateByUrl).toHaveBeenCalledWith('/books');
    expect(snackBar.open).toHaveBeenCalledWith('That Book no longer exists.', 'OK', {
      duration: 6000,
    });
    expect(books.book()).toBeNull();
  });

  it('ignores a 404 from elsewhere', () => {
    client.get('/api/other').subscribe({ error: () => undefined });
    http.expectOne('/api/other').flush(null, { status: 404, statusText: 'Not Found' });
    expect(router.navigateByUrl).not.toHaveBeenCalled();
  });
});
