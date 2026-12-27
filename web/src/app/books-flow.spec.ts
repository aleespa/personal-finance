import { provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { MatDialog } from '@angular/material/dialog';
import { Router, provideRouter } from '@angular/router';
import { of } from 'rxjs';

import { App } from './app';
import { routes } from './app.routes';
import { AuthService } from './core/auth.service';
import { bookGoneInterceptor } from './core/book-gone.interceptor';
import { BookService } from './core/book.service';
import { BookInfo, UpdateInfo, VersionMeta } from './core/models';

// These specs use the app's real routes and real navigation: the resolver,
// guards and same-URL navigations are what they check.

const BOOK: BookInfo = {
  id: 'abc',
  name: 'Household',
  created_at: '2026-01-01T00:00:00',
  latest_update: 3,
  updates: 3,
};

function meta(update: number): VersionMeta {
  return {
    book_id: 'abc',
    update,
    as_of: `2025-0${update}-01`,
    accounts: [],
    date_min: '2025-01-01',
    date_max: `2025-0${update}-01`,
    years: [2025],
    months: [`2025-0${update}-28`],
    has_holdings: false,
    exchange_rates: { rates: [], warnings: [] },
  };
}

function update(seq: number, extra: Partial<UpdateInfo> = {}): UpdateInfo {
  return {
    seq,
    kind: seq === 1 ? 'seed' : 'workbook',
    summary: `Summary ${seq}`,
    created_at: '2026-03-01T10:00:00',
    as_of: `2025-0${seq}-01`,
    undone: false,
    has_file: true,
    can_undo: false,
    ...extra,
  };
}

describe('Books flow (real routes)', () => {
  let http: HttpTestingController;
  let router: Router;
  let fixture: ComponentFixture<App>;

  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [App],
      providers: [
        provideRouter(routes),
        provideHttpClient(withInterceptors([bookGoneInterceptor])),
        provideHttpClientTesting(),
      ],
    });
    http = TestBed.inject(HttpTestingController);
    router = TestBed.inject(Router);
    vi.spyOn(TestBed.inject(MatDialog), 'open').mockReturnValue({
      afterClosed: () => of(true),
    } as never);
    TestBed.inject(AuthService).user.set({ username: 'robin', can_run_importers: true });
    fixture = TestBed.createComponent(App);
    fixture.detectChanges();
  });

  const element = () => fixture.nativeElement as HTMLElement;
  const books = () => TestBed.inject(BookService);

  /**
   * Lets lazy routes, resolvers and resources make their next request.
   * (`whenStable` would wait for the open requests themselves.)
   */
  async function settle(): Promise<void> {
    for (let i = 0; i < 5; i++) {
      await new Promise((resolve) => setTimeout(resolve));
      fixture.detectChanges();
    }
  }

  async function respond(url: string, body: unknown, status = 200): Promise<void> {
    for (let i = 0; i < 50; i++) {
      const requests = http.match(url);
      if (requests.length) {
        requests.forEach((r) =>
          status === 200
            ? r.flush(body as object)
            : r.flush(body as object, { status, statusText: 'Error' }),
        );
        await settle();
        return;
      }
      await new Promise((resolve) => setTimeout(resolve));
    }
    throw new Error(`No request to ${url}`);
  }

  async function openHistory(
    url: string,
    book: BookInfo,
    seq: number | null,
    updates: UpdateInfo[],
  ) {
    const navigation = router.navigateByUrl(url);
    await respond('/api/books/abc', book);
    if (seq !== null) {
      await respond(`/api/books/abc/versions/${seq}/meta`, meta(seq));
    }
    await navigation;
    await respond('/api/books/abc/updates', updates);
  }

  function clickUndo(): void {
    (element().querySelector('button.undo') as HTMLButtonElement).click();
  }

  it('shows the new latest version after undoing a later update', async () => {
    const updates = [update(1), update(2), update(3, { can_undo: true })];
    await openHistory('/books/abc/history', BOOK, 3, updates);

    clickUndo();
    await respond('/api/books/abc/updates/3/undo', update(3, { undone: true }));
    await respond('/api/books/abc', { ...BOOK, latest_update: 2 });
    await respond('/api/books/abc/versions/2/meta', meta(2));
    await respond('/api/books/abc/updates', [
      update(1),
      update(2, { can_undo: true }),
      update(3, { undone: true }),
    ]);

    expect(books().meta()?.update).toBe(2);
    expect(books().isLatest()).toBe(true);
    expect(element().querySelector('.banner')).toBeNull();

    // The dashboard now asks for update 2 (switching tabs keeps the loaded version).
    await router.navigateByUrl('/books/abc/overview');
    await settle();
    const versions = http.match((r) => r.url.includes('/versions/')).map((r) => r.request.url);
    expect(versions.length).toBeGreaterThan(0);
    expect(versions.every((url) => url.startsWith('/api/books/abc/versions/2/'))).toBe(true);
  });

  it('drops a stale v after an undo', async () => {
    const updates = [update(1), update(2), update(3, { can_undo: true })];
    await openHistory('/books/abc/history?v=3', BOOK, 3, updates);

    clickUndo();
    await respond('/api/books/abc/updates/3/undo', update(3, { undone: true }));
    await respond('/api/books/abc', { ...BOOK, latest_update: 2 });
    await respond('/api/books/abc/versions/2/meta', meta(2));
    // The URL changed (no v), so the resolver loads the latest again.
    await respond('/api/books/abc', { ...BOOK, latest_update: 2 });
    await respond('/api/books/abc/versions/2/meta', meta(2));

    expect(router.url).toBe('/books/abc/history');
    expect(books().meta()?.update).toBe(2);
    expect(element().querySelector('.banner')).toBeNull();
  });

  it('shows the empty state after undoing the seed', async () => {
    const seedOnly = { ...BOOK, latest_update: 1, updates: 1 };
    await openHistory('/books/abc/history', seedOnly, 1, [update(1, { can_undo: true })]);

    clickUndo();
    await respond('/api/books/abc/updates/1/undo', update(1, { undone: true }));
    await respond('/api/books/abc', { ...seedOnly, latest_update: null });
    await respond('/api/books/abc/updates', [update(1, { undone: true })]);

    expect(books().meta()).toBeNull();
    expect(element().querySelector('.banner')).toBeNull();
    expect(element().querySelector('.version-picker')).toBeNull();
    expect(element().textContent).toContain('This Book has no data yet.');
  });

  it('goes to the latest version even when the URL has no v', async () => {
    await openHistory('/books/abc/history', BOOK, 3, [update(1), update(2), update(3)]);
    books().meta.set(meta(2)); // a stale version on a URL without v
    await settle();

    (element().querySelector('.banner a, .banner button') as HTMLElement).click();
    await respond('/api/books/abc', BOOK);
    await respond('/api/books/abc/versions/3/meta', meta(3));

    expect(books().meta()?.update).toBe(3);
    expect(element().querySelector('.banner')).toBeNull();
  });

  it('opens History with a message when the latest version cannot be built', async () => {
    const navigation = router.navigateByUrl('/books/abc/overview');
    await respond('/api/books/abc', BOOK);
    await respond(
      '/api/books/abc/versions/3/meta',
      { detail: "Sheet 'Bank A' has no balance entries." },
      409,
    );
    // The redirect to History loads the Book again.
    await respond('/api/books/abc', BOOK);
    await respond(
      '/api/books/abc/versions/3/meta',
      { detail: "Sheet 'Bank A' has no balance entries." },
      409,
    );
    await navigation;
    await respond('/api/books/abc/updates', [update(1), update(2), update(3)]);

    expect(router.url).toBe('/books/abc/history');
    expect(books().book()?.id).toBe('abc');
    expect(books().meta()).toBeNull();
    expect(element().querySelector('[role="alert"]')?.textContent).toContain(
      "Sheet 'Bank A' has no balance entries.",
    );
  });

  it('opens History with a message on a server error', async () => {
    const navigation = router.navigateByUrl('/books/abc/overview');
    await respond('/api/books/abc', BOOK);
    await respond('/api/books/abc/versions/3/meta', null, 500);
    await respond('/api/books/abc', BOOK);
    await respond('/api/books/abc/versions/3/meta', null, 500);
    await navigation;
    await respond('/api/books/abc/updates', [update(1), update(2), update(3)]);

    expect(router.url).toBe('/books/abc/history');
    expect(element().querySelector('[role="alert"]')?.textContent).toContain(
      'Something went wrong',
    );
  });
});
