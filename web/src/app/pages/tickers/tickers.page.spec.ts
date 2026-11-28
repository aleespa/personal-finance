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

  beforeEach(() => {
    afterSave.mockClear();
    TestBed.configureTestingModule({
      imports: [TickersPage],
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        provideRouter([]),
        { provide: BookService, useValue: { afterSave } },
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
});
