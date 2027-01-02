import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { BookService } from '../../core/book.service';
import { Investments, VersionMeta } from '../../core/models';
import { InvestmentsPage } from './investments.page';
import { position } from './investments.testing';

const META: VersionMeta = {
  book_id: 'abc',
  update: 2,
  as_of: '2025-03-01',
  accounts: [],
  date_min: '2024-01-01',
  date_max: '2025-03-01',
  years: [2025],
  months: ['2025-03-31'],
  has_holdings: true,
  exchange_rates: { rates: [], warnings: [] },
};
const BASE = '/api/books/abc/versions/2';

const INVESTMENTS: Investments = {
  as_of: '2025-03-01',
  totals: {
    market_value: 160,
    cost_basis: 130,
    unrealized: 20,
    unrealized_pct: 0.2222,
    unpriced: 1,
    realized_year: -5,
    sales_year: 1,
    dividends_12m: 2,
    dividend_payers_12m: 1,
    current: 2,
    closed: 1,
    prices_through: '2025-03-01',
  },
  positions: [
    position(),
    position({
      isin: 'GB0000000002',
      name: 'Beta Co',
      ticker: 'BBB',
      market_value: 50,
      cost_basis: 40,
      price_source: 'trade',
      unrealized: null,
      unrealized_pct: null,
      weight: 0.3125,
    }),
    position({
      isin: 'GB0000000003',
      name: 'Gamma Trust',
      ticker: null,
      status: 'closed',
      shares: 0,
      avg_cost: null,
      price: null,
      price_date: null,
      price_source: null,
      market_value: null,
      unrealized: null,
      unrealized_pct: null,
      weight: null,
      realized: -5,
      accounts: [],
      trades: [
        { date: '2025-02-01', account: 'Broker ISA', type: 'Sell', shares: 1, price: 5, amount: 5 },
        {
          date: '2024-02-01',
          account: 'Broker ISA',
          type: 'Buy',
          shares: 1,
          price: 10,
          amount: 10,
        },
      ],
    }),
  ],
};

describe('InvestmentsPage', () => {
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [InvestmentsPage],
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    });
    http = TestBed.inject(HttpTestingController);
    TestBed.inject(BookService).meta.set(META);
  });

  async function settle(fixture: { detectChanges(): void }) {
    TestBed.tick();
    await new Promise((resolve) => setTimeout(resolve));
    fixture.detectChanges();
  }

  async function setup(returnsFail = false, body = INVESTMENTS) {
    const fixture = TestBed.createComponent(InvestmentsPage);
    TestBed.tick();
    http.expectOne(`${BASE}/investments`).flush(body);
    await settle(fixture);
    const returns = http.expectOne(`${BASE}/investments/returns`);
    if (returnsFail) {
      returns.flush({ detail: 'No prices.' }, { status: 503, statusText: 'Unavailable' });
    } else {
      returns.flush({
        returns: { 'AAA.L': { return_1y: 0.125, volatility_1y: 0.2, spark: [1, 2, 3] } },
      });
    }
    await settle(fixture);
    return fixture;
  }

  const text = (el: Element | null) => el?.textContent?.replace(/\s+/g, ' ').trim() ?? '';

  it('still shows the holdings when market data is unavailable', async () => {
    const el = (await setup(true)).nativeElement as HTMLElement;
    expect(el.querySelectorAll('app-holdings-table tr.mat-mdc-row').length).toBe(2);
    expect(text(el)).not.toContain('Loading');
  });

  it('shows why the page could not load', async () => {
    const fixture = TestBed.createComponent(InvestmentsPage);
    TestBed.tick();
    const failed = { status: 409, statusText: 'Conflict' };
    http.expectOne(`${BASE}/investments`).flush({ detail: 'No holdings.' }, failed);
    await settle(fixture);
    expect(text(fixture.nativeElement)).toContain('No holdings.');
  });

  it('lists the current holdings with their figures and warnings', async () => {
    const fixture = await setup();
    const el = fixture.nativeElement as HTMLElement;
    const rows = el.querySelectorAll('app-holdings-table tr.mat-mdc-row');
    expect(rows.length).toBe(2);
    expect(text(rows[0])).toContain('Alpha Fund');
    expect(text(rows[0])).toContain('+12.5%');
    expect(text(rows[1])).toContain('Unknown');
    expect(rows[1].querySelector('mat-icon.trade')).not.toBeNull();
    // Beta's gain is unknown, so the total is Alpha's alone.
    expect(text(el.querySelector('.kpis'))).toContain('+£20.00');
    expect(text(el.querySelector('.kpis'))).toContain('1 holding without a market price left out');
    const footer = text(el.querySelector('app-holdings-table tr.mat-mdc-footer-row'));
    expect(footer).toContain('£160.00');
    expect(footer).toContain('+£20.00');
    expect(footer).not.toContain('+£30.00');
  });

  it('shows an unknown total gain when no holding has a market price', async () => {
    const totals = { ...INVESTMENTS.totals, unrealized: null, unrealized_pct: null, unpriced: 1, current: 1 };
    const body = { ...INVESTMENTS, totals, positions: [INVESTMENTS.positions[1]] };
    const el = (await setup(false, body)).nativeElement as HTMLElement;
    expect(text(el.querySelector('.kpis'))).toContain('Unknown No market prices found');
    const footer = text(el.querySelector('app-holdings-table tr.mat-mdc-footer-row'));
    expect(footer).toContain('Unknown');
    expect(footer).not.toContain('+£');
  });

  it('shows closed holdings with their profit from sales', async () => {
    const fixture = await setup();
    const el = fixture.nativeElement as HTMLElement;
    const closed = [...el.querySelectorAll<HTMLElement>('mat-button-toggle button')].find((b) =>
      text(b).startsWith('Closed'),
    )!;
    closed.click();
    await settle(fixture);
    const rows = el.querySelectorAll('app-holdings-table tr.mat-mdc-row');
    expect(rows.length).toBe(1);
    expect(text(rows[0])).toContain('Gamma Trust');
    expect(text(rows[0])).toContain('-£5.00');
  });

  it('selects the largest holding, and a clicked row, for the details', async () => {
    const fixture = await setup();
    const el = fixture.nativeElement as HTMLElement;
    http.expectOne(
      (r) => r.url === `${BASE}/charts/holding-price` && r.params.get('isin') === 'GB0000000001',
    );
    expect(text(el.querySelector('app-holding-details mat-select'))).toContain('Alpha Fund');

    el.querySelectorAll<HTMLElement>('app-holdings-table tr.mat-mdc-row')[1].click();
    await settle(fixture);
    expect(text(el.querySelector('app-holding-details mat-select'))).toContain('Beta Co');
    http.expectOne(
      (r) => r.url === `${BASE}/charts/holding-price` && r.params.get('isin') === 'GB0000000002',
    );
  });

  it('compares the largest holdings that have a ticker', async () => {
    await setup();
    const compare = http.expectOne((r) => r.url === `${BASE}/charts/holdings-compare`);
    expect(compare.request.params.getAll('ticker')).toEqual(['AAA.L', 'BBB']);
    expect(compare.request.params.get('period')).toBe('1y');
    expect(compare.request.params.get('highlight')).toBe('AAA.L');
  });
});
