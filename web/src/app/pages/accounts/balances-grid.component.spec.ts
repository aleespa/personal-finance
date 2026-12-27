import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { VersionMeta } from '../../core/models';
import { BookService } from '../../core/book.service';
import { BalancesGridComponent } from './balances-grid.component';

const META: VersionMeta = {
  book_id: 'abc',
  update: 1,
  as_of: '2025-03-01',
  accounts: [
    { id: 'Bank A', uid: 'u-a', bank: 'A', type: 'Current', currency: 'GBP', status: 'Active' },
    { id: 'Old', uid: 'u-old', bank: 'B', type: 'Savings', currency: 'GBP', status: 'Closed' },
    { id: 'Card', uid: 'u-card', bank: 'C', type: 'Credit Card', currency: 'GBP', status: 'Active' },
  ],
  date_min: '2025-01-01',
  date_max: '2025-03-01',
  years: [2025],
  months: ['2025-03-31'],
  has_holdings: false,
  exchange_rates: { rates: [], warnings: [] },
};

describe('BalancesGridComponent', () => {
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [BalancesGridComponent],
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    });
    http = TestBed.inject(HttpTestingController);
    TestBed.inject(BookService).meta.set(META);
  });

  afterEach(() => http.verify());

  it('loads the full date range for active accounts by default', () => {
    TestBed.createComponent(BalancesGridComponent);
    TestBed.tick();

    const request = http.expectOne((r) => r.url === '/api/books/abc/versions/1/balances');
    expect(request.request.params.get('start')).toBe('2025-01-01');
    expect(request.request.params.get('end')).toBe('2025-03-01');
    expect(request.request.params.getAll('accounts')).toEqual(['Bank A', 'Card']);
    request.flush({ columns: ['date', 'Bank A', 'Card'], rows: [] });
  });

  it('makes no request when no account is selected', async () => {
    const fixture = TestBed.createComponent(BalancesGridComponent);
    TestBed.tick();
    http.expectOne((r) => r.url === '/api/books/abc/versions/1/balances').flush({ columns: ['date'], rows: [] });

    (fixture.componentInstance as unknown as { selected: { set(v: string[]): void } }).selected.set([]);
    await fixture.whenStable();

    http.expectNone((r) => r.url === '/api/books/abc/versions/1/balances');
    expect((fixture.nativeElement as HTMLElement).textContent).toContain('Select at least one account.');
  });

  it('reads a typed start date day first', () => {
    const fixture = TestBed.createComponent(BalancesGridComponent);
    TestBed.tick();
    http.expectOne((r) => r.url === '/api/books/abc/versions/1/balances').flush({ columns: ['date'], rows: [] });
    const input = (fixture.nativeElement as HTMLElement).querySelector('input[matStartDate]') as HTMLInputElement;
    input.value = '05/02/2025';
    input.dispatchEvent(new Event('input'));
    input.dispatchEvent(new Event('change'));
    TestBed.tick();
    const request = http.expectOne((r) => r.url === '/api/books/abc/versions/1/balances');
    expect(request.request.params.get('start')).toBe('2025-02-05');
    request.flush({ columns: ['date'], rows: [] });
  });

  it('adds a Total column summing the selected accounts', async () => {
    const fixture = TestBed.createComponent(BalancesGridComponent);
    TestBed.tick();
    http.expectOne((r) => r.url === '/api/books/abc/versions/1/balances').flush({
      columns: ['date', 'Bank A', 'Card'],
      rows: [
        { date: '2025-03-01', 'Bank A': 100.5, Card: -20 },
        { date: '2025-01-01', 'Bank A': 50, Card: null },
      ],
    });
    await fixture.whenStable();
    const page = fixture.componentInstance as unknown as {
      columns(): { colId: string; headerName: string; valueGetter(p: unknown): unknown }[];
      rows(): Record<string, unknown>[];
    };
    const columns = page.columns();
    expect(columns.map((c) => c.colId)).toEqual(['date', 'total', 'Bank A', 'Card']);
    expect(columns[1].headerName).toBe('Total');
    const total = (row: Record<string, unknown>) => columns[1].valueGetter({ data: row });
    expect(page.rows().map(total)).toEqual([80.5, 50]);
  });
});
