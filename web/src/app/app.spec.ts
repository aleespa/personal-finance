import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { Router, provideRouter } from '@angular/router';

import { App } from './app';
import { leaveBookGuard } from './core/book.guard';
import { BookService } from './core/book.service';
import { BookInfo, VersionMeta } from './core/models';

const BOOK: BookInfo = {
  id: 'abc',
  name: 'Demo',
  created_at: '2026-01-01T00:00:00',
  latest_update: 2,
  updates: 2,
};
const META: VersionMeta = {
  book_id: 'abc',
  update: 2,
  as_of: '2025-03-01',
  accounts: [],
  date_min: '2025-01-01',
  date_max: '2025-03-01',
  years: [2025],
  months: ['2025-03-31'],
  has_holdings: false,
};

describe('App', () => {
  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [App],
      providers: [
        provideRouter([{ path: 'books', canActivate: [leaveBookGuard], children: [] }]),
        provideHttpClient(),
        provideHttpClientTesting(),
      ],
    });
  });

  async function render() {
    const fixture = TestBed.createComponent(App);
    fixture.detectChanges();
    // The version picker's update list is requested once a Book is open.
    const http = TestBed.inject(HttpTestingController);
    http.match('/api/books/abc/updates').forEach((r) => r.flush([]));
    await fixture.whenStable();
    return fixture.nativeElement as HTMLElement;
  }

  function load(meta: VersionMeta) {
    const books = TestBed.inject(BookService);
    books.book.set(BOOK);
    books.meta.set(meta);
  }

  const tabLabels = (element: HTMLElement) =>
    Array.from(element.querySelectorAll('[mat-tab-link]')).map((a) => a.textContent?.trim());

  it('shows no tabs before a Book is open', async () => {
    const element = await render();
    expect(element.querySelector('.brand')?.textContent).toContain('Personal Finance');
    expect(tabLabels(element)).toEqual([]);
  });

  it('hides the investments tab when there are no holdings', async () => {
    load(META);
    expect(tabLabels(await render())).toEqual(['Overview', 'Accounts', 'Transactions', 'History']);
  });

  it('shows the investments tab with holdings', async () => {
    load({ ...META, has_holdings: true });
    expect(tabLabels(await render())).toEqual([
      'Overview',
      'Accounts',
      'Investments',
      'Transactions',
      'History',
    ]);
  });

  it('shows no banner on the latest version', async () => {
    load(META);
    expect((await render()).querySelector('.banner')).toBeNull();
  });

  it('labels a past version as read-only', async () => {
    load({ ...META, update: 1 });
    const banner = (await render()).querySelector('.banner');
    expect(banner?.textContent).toContain(
      'Viewing this Book as of 01/03/2025 (update #1). Read-only.',
    );
    expect(banner?.textContent).toContain('Go to latest');
  });

  it('drops the tabs, picker and banner on the Books list', async () => {
    load({ ...META, update: 1 });
    const fixture = TestBed.createComponent(App);
    fixture.detectChanges();
    TestBed.inject(HttpTestingController)
      .match('/api/books/abc/updates')
      .forEach((r) => r.flush([]));
    await fixture.whenStable();
    const element = fixture.nativeElement as HTMLElement;
    expect(element.querySelector('.banner')).not.toBeNull();

    await TestBed.inject(Router).navigateByUrl('/books');
    await fixture.whenStable();
    expect(tabLabels(element)).toEqual([]);
    expect(element.querySelector('.banner')).toBeNull();
    expect(element.querySelector('.version-picker')).toBeNull();
  });

  const manageButton = (element: HTMLElement) => element.querySelector('button.manage');

  it('shows the Manage menu on the latest version', async () => {
    load(META);
    const element = await render();
    expect(manageButton(element)?.textContent).toContain('Manage');
    (manageButton(element) as HTMLButtonElement).click();
    await Promise.resolve();
    const items = Array.from(document.querySelectorAll('[mat-menu-item]')).map((a) =>
      a.textContent?.trim(),
    );
    expect(items).toEqual(['Accounts', 'Tickers']);
  });

  it('shows the Manage menu on a Book with no version yet', async () => {
    const books = TestBed.inject(BookService);
    books.book.set({ ...BOOK, latest_update: null, updates: 0 });
    expect(manageButton(await render())).not.toBeNull();
  });

  it('hides the Manage menu on a past version', async () => {
    load({ ...META, update: 1 });
    expect(manageButton(await render())).toBeNull();
  });

  it('hides the Manage menu without a Book', async () => {
    expect(manageButton(await render())).toBeNull();
  });

  it('reports why "Go to latest" failed in a snackbar', async () => {
    load({ ...META, update: 1 });
    const fixture = TestBed.createComponent(App);
    fixture.detectChanges();
    const http = TestBed.inject(HttpTestingController);
    http.match('/api/books/abc/updates').forEach((r) => r.flush([]));
    await fixture.whenStable();
    (fixture.nativeElement as HTMLElement).querySelector<HTMLButtonElement>('.go-latest')?.click();
    http.expectOne('/api/books/abc').flush({ detail: 'Gone fishing.' }, { status: 409, statusText: 'Conflict' });
    await fixture.whenStable();
    expect(document.querySelector('.mat-mdc-snack-bar-container')?.textContent).toContain(
      'Gone fishing.',
    );
  });
});
