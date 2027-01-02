import { BreakpointObserver } from '@angular/cdk/layout';
import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { Router, provideRouter } from '@angular/router';
import { BehaviorSubject } from 'rxjs';

import { App } from './app';
import { AuthService } from './core/auth.service';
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
  exchange_rates: { rates: [], warnings: [] },
};

describe('App', () => {
  let narrow: BehaviorSubject<{ matches: boolean }>;

  beforeEach(() => {
    narrow = new BehaviorSubject<{ matches: boolean }>({ matches: false });
    TestBed.configureTestingModule({
      imports: [App],
      providers: [
        provideRouter([
          { path: 'books', canActivate: [leaveBookGuard], children: [] },
          { path: 'books/:id/manage/:page', children: [] },
          { path: 'books/:id/:section', children: [] },
        ]),
        provideHttpClient(),
        provideHttpClientTesting(),
        { provide: BreakpointObserver, useValue: { observe: () => narrow } },
      ],
    });
    TestBed.inject(AuthService).user.set({ username: 'robin', can_run_importers: true });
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

  const text = (el: Element) =>
    (el.querySelector('[matListItemTitle]') ?? el).textContent?.trim();
  const settle = () => new Promise((resolve) => setTimeout(resolve));
  // Polls until the condition holds (drawer animations finish on their own clock).
  async function until(condition: () => boolean) {
    for (let i = 0; i < 100 && !condition(); i++) await settle();
    expect(condition()).toBe(true);
  }
  const labels = (element: HTMLElement) =>
    Array.from(
      element.querySelectorAll('mat-nav-list a, mat-nav-list button, mat-nav-list h2'),
    ).map((a) => text(a));
  const groupButton = (element: HTMLElement, label: string) =>
    Array.from(element.querySelectorAll<HTMLButtonElement>('mat-nav-list button')).find(
      (b) => text(b) === label,
    );
  const link = (element: HTMLElement, label: string) =>
    Array.from(element.querySelectorAll<HTMLAnchorElement>('mat-nav-list a')).find(
      (a) => text(a) === label,
    );
  const toolbarLink = (element: HTMLElement, label: string) =>
    Array.from(element.querySelectorAll<HTMLAnchorElement>('mat-toolbar a')).find(
      (a) => (a.textContent?.trim().endsWith(label) || a.getAttribute('aria-label') === label),
    );
  const drawer = (element: HTMLElement) => element.querySelector('mat-sidenav') as HTMLElement;

  it('shows only Books and the app name before a Book is open', async () => {
    const element = await render();
    expect(element.querySelector('.brand')?.textContent).toContain('Personal Finance');
    expect(labels(element)).toEqual(['Books']);
  });

  it('shows no menu or account button until someone is signed in', async () => {
    TestBed.inject(AuthService).user.set(null);
    const element = await render();
    expect(element.querySelector('mat-sidenav')).toBeNull();
    expect(element.querySelector('.account')).toBeNull();
  });

  it('hides the importer pages from users who may not run importers', async () => {
    TestBed.inject(AuthService).user.set({ username: 'sam', can_run_importers: false });
    load(META);
    const element = await render();
    groupButton(element, 'Manage')!.click();
    await settle();
    expect(labels(element).slice(-2)).toEqual(['Accounts', 'Tickers']);
  });

  it('shows the Book tree with groups collapsed until opened', async () => {
    load(META);
    const element = await render();
    expect(labels(element)).toEqual(['Books', 'Demo', 'Dashboard', 'Manage']);

    groupButton(element, 'Dashboard')!.click();
    groupButton(element, 'Manage')!.click();
    await settle();
    expect(labels(element)).toEqual([
      'Books',
      'Demo',
      'Dashboard',
      'Overview',
      'Banks',
      'Accounts',
      'Manage',
      'Accounts',
      'Tickers',
      'Importers',
      'Import',
    ]);
  });

  it('group arrow is an icon outside the list text slot', async () => {
    load(META);
    const element = await render();
    const arrow = (label: string) =>
      groupButton(element, label)!.querySelector('mat-icon.group-arrow') as HTMLElement;
    expect(arrow('Dashboard').textContent?.trim()).toBe('expand_more');
    expect(arrow('Dashboard').closest('.mdc-list-item__end')).toBe(arrow('Dashboard'));
    expect(getComputedStyle(arrow('Dashboard')).fontFamily).toContain('Material Symbols');
    expect(arrow('Dashboard').getAttribute('aria-hidden')).toBe('true');
    expect(arrow('Manage').classList.contains('open')).toBe(false);
    groupButton(element, 'Manage')!.click();
    await settle();
    expect(arrow('Manage').classList.contains('open')).toBe(true);
    expect(arrow('Manage').textContent?.trim()).toBe('expand_more');
  });

  it('group buttons have no browser button style', async () => {
    load(META);
    const element = await render();
    const style = getComputedStyle(groupButton(element, 'Dashboard')!);
    expect(style.borderStyle).toBe('none');
    expect(style.textAlign).toBe('start');
  });

  it('shows the dates in the version picker day first', async () => {
    load(META);
    const fixture = TestBed.createComponent(App);
    fixture.detectChanges();
    const update = { seq: META.update, as_of: '2025-03-01', summary: 'Edited', undone: false };
    TestBed.inject(HttpTestingController)
      .match('/api/books/abc/updates')
      .forEach((r) => r.flush([update]));
    await fixture.whenStable();
    const picker = (fixture.nativeElement as HTMLElement).querySelector('.version-picker');
    expect(picker?.textContent).toContain(`#${META.update} · 1 Mar 2025 · Edited`);
  });

  it('top-level items have icons', async () => {
    load(META);
    const element = await render();
    const icon = (label: string) =>
      (
        groupButton(element, label) ?? link(element, label)
      )!.querySelector('mat-icon[matListItemIcon]')?.textContent?.trim();
    expect(icon('Books')).toBe('library_books');
    expect(icon('Dashboard')).toBe('dashboard');
    expect(icon('Manage')).toBe('tune');
  });

  it('shows Coverage and History in the toolbar, left of the version picker', async () => {
    load(META);
    const element = await render();
    const coverage = toolbarLink(element, 'Coverage')!;
    const history = toolbarLink(element, 'History')!;
    expect(coverage.getAttribute('href')).toBe('/books/abc/coverage');
    expect(history.getAttribute('href')).toBe('/books/abc/history');
    expect(coverage.querySelector('mat-icon')?.textContent?.trim()).toBe('event_available');
    expect(history.querySelector('mat-icon')?.textContent?.trim()).toBe('history');
    const picker = element.querySelector('.version-picker')!;
    const before = Node.DOCUMENT_POSITION_FOLLOWING;
    expect(coverage.compareDocumentPosition(history) & before).toBeTruthy();
    expect(history.compareDocumentPosition(picker) & before).toBeTruthy();
  });

  it('shows no toolbar links without a Book', async () => {
    const element = await render();
    expect(toolbarLink(element, 'Coverage')).toBeUndefined();
    expect(toolbarLink(element, 'History')).toBeUndefined();
  });

  it('shows icon-only toolbar links with labels on narrow screens', async () => {
    narrow.next({ matches: true });
    load(META);
    const element = await render();
    for (const [label, icon] of [
      ['Coverage', 'event_available'],
      ['History', 'history'],
    ]) {
      const a = toolbarLink(element, label)!;
      expect(a.getAttribute('aria-label')).toBe(label);
      expect(a.textContent?.trim()).toBe(icon);
    }
  });

  it('shows Investments with holdings', async () => {
    load({ ...META, has_holdings: true });
    const element = await render();
    groupButton(element, 'Dashboard')!.click();
    await settle();
    expect(labels(element).slice(3, 7)).toEqual([
      'Overview',
      'Banks',
      'Accounts',
      'Investments',
    ]);
  });

  it('hides Manage on a past version', async () => {
    load({ ...META, update: 1 });
    expect(groupButton(await render(), 'Manage')).toBeUndefined();
  });

  it('hides Manage without a Book', async () => {
    expect(groupButton(await render(), 'Manage')).toBeUndefined();
  });

  it('shows Manage on a Book with no version yet', async () => {
    TestBed.inject(BookService).book.set({ ...BOOK, latest_update: null, updates: 0 });
    expect(groupButton(await render(), 'Manage')).toBeDefined();
  });

  it('marks the active page and expands its group', async () => {
    load(META);
    const element = await render();
    await TestBed.inject(Router).navigateByUrl('/books/abc/banks?v=2');
    await settle();
    expect(groupButton(element, 'Dashboard')!.getAttribute('aria-expanded')).toBe('true');
    expect(groupButton(element, 'Manage')!.getAttribute('aria-expanded')).toBe('false');
    const active = link(element, 'Banks')!;
    expect(active.getAttribute('aria-current')).toBe('page');
    expect(active.classList).toContain('active');
    expect(link(element, 'Overview')!.getAttribute('aria-current')).toBeNull();
  });

  it('expands Manage when a Manage page is active', async () => {
    load(META);
    const element = await render();
    await TestBed.inject(Router).navigateByUrl('/books/abc/manage/tickers');
    await settle();
    expect(groupButton(element, 'Manage')!.getAttribute('aria-expanded')).toBe('true');
    expect(link(element, 'Tickers')!.getAttribute('aria-current')).toBe('page');
  });

  it('keeps ?v= on Book links but not on Manage links', async () => {
    load(META);
    const element = await render();
    await TestBed.inject(Router).navigateByUrl('/books/abc/overview?v=1');
    groupButton(element, 'Manage')!.click();
    await settle();
    expect(link(element, 'Overview')!.getAttribute('href')).toBe('/books/abc/overview?v=1');
    expect(toolbarLink(element, 'History')!.getAttribute('href')).toBe('/books/abc/history?v=1');
    expect(toolbarLink(element, 'Coverage')!.getAttribute('href')).toBe('/books/abc/coverage?v=1');
    expect(link(element, 'Tickers')!.getAttribute('href')).toBe('/books/abc/manage/tickers');
  });

  it('links each group button to the wrapper holding its pages', async () => {
    load(META);
    const element = await render();
    groupButton(element, 'Dashboard')!.click();
    groupButton(element, 'Manage')!.click();
    await settle();
    for (const label of ['Dashboard', 'Manage']) {
      const id = groupButton(element, label)!.getAttribute('aria-controls')!;
      const group = element.querySelector(`#${id}`)!;
      expect(group.getAttribute('role')).toBe('group');
      expect(group.querySelectorAll('a').length).toBeGreaterThan(0);
    }
  });

  it('keeps the sidenav open beside the content on wide screens', async () => {
    load(META);
    const element = await render();
    expect(drawer(element).classList).toContain('mat-drawer-side');
    expect(drawer(element).classList).toContain('mat-drawer-opened');
    expect(element.querySelector('button[aria-label="Open navigation"]')).toBeNull();
  });

  it('opens from the menu button on narrow screens and closes on choosing a page', async () => {
    narrow.next({ matches: true });
    load(META);
    const element = await render();
    expect(drawer(element).classList).toContain('mat-drawer-over');
    expect(drawer(element).classList).not.toContain('mat-drawer-opened');

    element.querySelector<HTMLButtonElement>('button[aria-label="Open navigation"]')!.click();
    await until(() => drawer(element).classList.contains('mat-drawer-opened'));

    link(element, 'Books')!.click();
    await until(() => !drawer(element).classList.contains('mat-drawer-opened'));
  });

  it('zeroes the group rows left padding to line up with Books', async () => {
    // jsdom does not resolve Material's cascade, so check the rule that beats
    // the trailing-meta padding is present in the component styles.
    load(META);
    await render();
    const css = Array.from(document.querySelectorAll('style'))
      .map((s) => s.textContent)
      .join('');
    expect(css).toMatch(/\.group\.mdc-list-item\.mdc-list-item--with-trailing-meta[^{]*\{[^}]*padding-left:\s*0/);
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

  it('drops the Book tree, picker and banner on the Books list', async () => {
    load({ ...META, update: 1 });
    const element = await render();
    expect(element.querySelector('.banner')).not.toBeNull();

    await TestBed.inject(Router).navigateByUrl('/books');
    await settle();
    expect(labels(element)).toEqual(['Books']);
    expect(element.querySelector('.banner')).toBeNull();
    expect(element.querySelector('.version-picker')).toBeNull();
  });

  it('reports why "Go to latest" failed in a snackbar', async () => {
    load({ ...META, update: 1 });
    const fixture = TestBed.createComponent(App);
    fixture.detectChanges();
    const http = TestBed.inject(HttpTestingController);
    http.match('/api/books/abc/updates').forEach((r) => r.flush([]));
    await fixture.whenStable();
    (fixture.nativeElement as HTMLElement).querySelector<HTMLButtonElement>('.go-latest')?.click();
    http
      .expectOne('/api/books/abc')
      .flush({ detail: 'Gone fishing.' }, { status: 409, statusText: 'Conflict' });
    await fixture.whenStable();
    expect(document.querySelector('.mat-mdc-snack-bar-container')?.textContent).toContain(
      'Gone fishing.',
    );
  });
});
