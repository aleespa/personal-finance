import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { ActivatedRoute, convertToParamMap, provideRouter } from '@angular/router';
import { of } from 'rxjs';

import { BookService } from '../../core/book.service';
import { STALE_MESSAGE, TickersList } from '../../core/models';
import { TickersPage } from './tickers.page';

const LIST: TickersList = {
  base_update: 4,
  tickers: [
    { isin: 'AA0000000001', name: 'Alpha Fund', yf_name: 'ALPH.L', held: true },
    { isin: 'BB0000000002', name: 'Beta Trust', yf_name: null, held: true },
    { isin: 'CC0000000003', name: 'Gamma Corp', yf_name: 'GAM', held: false },
  ],
};

describe('TickersPage', () => {
  let http: HttpTestingController;
  const afterSave = vi.fn(() => of(undefined));
  /** Set before the component is created to use the real BookService. */
  let realBooks = false;

  beforeEach(() => {
    afterSave.mockClear();
    realBooks = false;
    TestBed.configureTestingModule({
      imports: [TickersPage],
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        provideRouter([]),
        {
          provide: BookService,
          useFactory: () => (realBooks ? new BookService() : { afterSave }),
        },
        {
          provide: ActivatedRoute,
          useValue: { snapshot: { paramMap: convertToParamMap({ bookId: 'a' }), parent: null } },
        },
      ],
    });
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  async function setup() {
    const fixture = TestBed.createComponent(TickersPage);
    fixture.detectChanges();
    http.expectOne('/api/books/a/tickers').flush(LIST);
    await fixture.whenStable();
    fixture.detectChanges();
    return fixture;
  }

  const el = (f: { nativeElement: unknown }) => f.nativeElement as HTMLElement;
  const input = (f: { nativeElement: unknown }, i: number) =>
    el(f).querySelectorAll<HTMLInputElement>('input.ticker')[i];
  const saveButton = (f: { nativeElement: unknown }) =>
    el(f).querySelector('button.save') as HTMLButtonElement;

  function type(input: HTMLInputElement, value: string) {
    input.value = value;
    input.dispatchEvent(new Event('input'));
  }

  it('edits tickers in compact Material fields', async () => {
    const fixture = await setup();
    const field = input(fixture, 0);
    expect(field.classList).toContain('mat-mdc-input-element');
    expect(field.closest('mat-form-field')).toBeTruthy();
    expect(field.getAttribute('aria-label')).toContain('Yahoo ticker for');
  });

  it('shows the page header with its subtitle', async () => {
    const fixture = await setup();
    const header = el(fixture).querySelector('header.page-header');
    expect(header?.querySelector('.page-subtitle')?.textContent?.trim()).toBe(
      'Yahoo Finance tickers used to price holdings.',
    );
  });

  it('renders rows and warns on a held ISIN without a ticker', async () => {
    const fixture = await setup();
    const rows = Array.from(el(fixture).querySelectorAll('tr.ticker-row'));
    expect(rows.map((r) => r.querySelector('.isin')?.textContent?.trim())).toEqual([
      'AA0000000001',
      'BB0000000002',
      'CC0000000003',
    ]);
    expect(rows.map((r) => r.querySelector('.held')?.textContent?.trim())).toEqual([
      'Yes',
      'Yes',
      'No',
    ]);
    expect(rows[0].querySelector('.warning')).toBeNull();
    expect(rows[1].querySelector('.warning')?.textContent).toContain(
      'Prices will fall back to the cost basis.',
    );
    expect(rows[1].querySelector('mat-icon')?.textContent).toContain('warning');
    expect(rows[2].querySelector('.warning')).toBeNull();
    expect(saveButton(fixture).disabled).toBe(true);
  });

  it('saves only the changed ISINs', async () => {
    const fixture = await setup();
    type(input(fixture, 1), ' BETA.L ');
    fixture.detectChanges();
    expect(saveButton(fixture).disabled).toBe(false);
    saveButton(fixture).click();
    const request = http.expectOne('/api/books/a/tickers');
    expect(request.request.method).toBe('PUT');
    expect(request.request.body).toEqual({
      base_update: 4,
      tickers: { BB0000000002: 'BETA.L' },
    });
    request.flush({ seq: 5 });
    await vi.waitFor(() => expect(afterSave).toHaveBeenCalledWith('a'));
    http.expectOne('/api/books/a/tickers').flush(LIST);
  });

  it('sends null for a cleared ticker', async () => {
    const fixture = await setup();
    type(input(fixture, 0), '  ');
    fixture.detectChanges();
    saveButton(fixture).click();
    const request = http.expectOne('/api/books/a/tickers');
    expect(request.request.body).toEqual({ base_update: 4, tickers: { AA0000000001: null } });
    request.flush({ seq: 5 });
    await vi.waitFor(() => expect(afterSave).toHaveBeenCalledWith('a'));
    http.expectOne('/api/books/a/tickers').flush(LIST);
  });

  it('shows a Reload button on a stale conflict', async () => {
    const fixture = await setup();
    type(input(fixture, 2), 'GAMMA');
    fixture.detectChanges();
    saveButton(fixture).click();
    http
      .expectOne('/api/books/a/tickers')
      .flush({ detail: STALE_MESSAGE }, { status: 409, statusText: 'Conflict' });
    await fixture.whenStable();
    fixture.detectChanges();
    expect(el(fixture).querySelector('.error')?.textContent).toContain(STALE_MESSAGE);
    (el(fixture).querySelector('button.reload') as HTMLButtonElement).click();
    await vi.waitFor(() => expect(afterSave).toHaveBeenCalledWith('a'));
    http.expectOne('/api/books/a/tickers').flush(LIST);
  });

  it('counts a changed ticker as unsaved and asks the browser before unloading', async () => {
    const fixture = await setup();
    const page = fixture.componentInstance as unknown as { hasUnsavedChanges(): boolean };
    expect(page.hasUnsavedChanges()).toBe(false);
    type(input(fixture, 0), ' ALPH.L ');
    expect(page.hasUnsavedChanges()).toBe(false);
    type(input(fixture, 1), 'BETA.L');
    expect(page.hasUnsavedChanges()).toBe(true);

    const event = new Event('beforeunload', { cancelable: true });
    window.dispatchEvent(event);
    expect(event.defaultPrevented).toBe(true);

    fixture.destroy();
    const after = new Event('beforeunload', { cancelable: true });
    window.dispatchEvent(after);
    expect(after.defaultPrevented).toBe(false);
  });

  it('reloads the list when the latest version cannot be built', async () => {
    realBooks = true;
    const fixture = await setup();
    type(input(fixture, 1), 'BETA.L');
    fixture.detectChanges();
    saveButton(fixture).click();
    http.expectOne('/api/books/a/tickers').flush({ seq: 7 });
    http
      .expectOne('/api/books/a')
      .flush({ id: 'a', name: 'B', created_at: '', latest_update: 7, updates: 7 });
    http
      .expectOne('/api/books/a/versions/7/meta')
      .flush({ detail: 'No account has entries yet.' }, { status: 409, statusText: 'Conflict' });
    await vi.waitFor(() =>
      http.expectOne('/api/books/a/tickers').flush({ ...LIST, base_update: 7 }),
    );
    // The update list reloads too; flush it so the page can settle.
    TestBed.tick();
    http.match('/api/books/a/updates').forEach((r) => r.flush([]));
    await fixture.whenStable();
    fixture.detectChanges();
    expect(TestBed.inject(BookService).loadError()).toBe('No account has entries yet.');

    type(input(fixture, 2), 'GAMMA');
    fixture.detectChanges();
    saveButton(fixture).click();
    const next = http.expectOne('/api/books/a/tickers');
    expect(next.request.body.base_update).toBe(7);
    next.flush({ seq: 8 });
    http
      .expectOne('/api/books/a')
      .flush({ id: 'a', name: 'B', created_at: '', latest_update: 8, updates: 8 });
    http.expectOne('/api/books/a/versions/8/meta').flush({ book_id: 'a', update: 8 });
    await vi.waitFor(() => http.expectOne('/api/books/a/tickers').flush(LIST));
    TestBed.tick();
    http.match('/api/books/a/updates').forEach((r) => r.flush([]));
  });

  it('renders a mat-table sortable by name and ISIN, in API order by default', async () => {
    const fixture = await setup();
    const root = el(fixture);
    expect(root.querySelector('table.mat-mdc-table')).not.toBeNull();
    expect(root.querySelector('table.data-table')).toBeNull();
    const isins = () => Array.from(root.querySelectorAll('tr.ticker-row .isin')).map((c) => c.textContent?.trim());
    expect(isins()).toEqual(['AA0000000001', 'BB0000000002', 'CC0000000003']);
    const headers = root.querySelectorAll('th[mat-sort-header]');
    expect(headers.length).toBe(2);
    (headers[0] as HTMLElement).click();
    (headers[0] as HTMLElement).click();
    await fixture.whenStable();
    fixture.detectChanges();
    expect(isins()).toEqual(['CC0000000003', 'BB0000000002', 'AA0000000001']);
  });
});
