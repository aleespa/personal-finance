import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { BookService } from '../../core/book.service';
import { Summary, VersionMeta } from '../../core/models';
import { OverviewPage } from './overview.page';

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

const SUMMARY: Summary = {
  total_balance: 100,
  delta_1y: 10,
  total_credit: 0,
  active_accounts: 2,
  closed_accounts: 0,
  debit_accounts: 0,
  credit_accounts: 2,
  transactions: 5,
  unrealized_gains: null,
  unpriced_holdings: 0,
  accounts_with_gaps: 0,
  accounts_behind: 0,
};

describe('OverviewPage coverage line', () => {
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [OverviewPage],
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    });
    http = TestBed.inject(HttpTestingController);
    TestBed.inject(BookService).meta.set(META);
  });

  async function line(gaps: number, behind: number) {
    const fixture = TestBed.createComponent(OverviewPage);
    TestBed.tick();
    http
      .expectOne('/api/books/abc/versions/2/summary')
      .flush({ ...SUMMARY, accounts_with_gaps: gaps, accounts_behind: behind });
    await new Promise((resolve) => setTimeout(resolve));
    fixture.detectChanges();
    const element = fixture.nativeElement as HTMLElement;
    return {
      text: element.querySelector('.coverage-line .text')?.textContent?.replace(/\s+/g, ' ').trim(),
      href: element.querySelector('.coverage-line a')?.getAttribute('href'),
    };
  }

  it('leaves the banks table to the Banks page', async () => {
    const fixture = TestBed.createComponent(OverviewPage);
    TestBed.tick();
    expect((fixture.nativeElement as HTMLElement).querySelector('app-bank-cards')).toBeNull();
  });

  it('says how far the unrealized gains are known', async () => {
    const gains = async (unrealized_gains: number | null, unpriced_holdings: number) => {
      const fixture = TestBed.createComponent(OverviewPage);
      TestBed.inject(BookService).meta.set(META);
      TestBed.tick();
      http
        .match((r) => r.url.endsWith('/summary'))
        .forEach((r) => r.flush({ ...SUMMARY, unrealized_gains, unpriced_holdings }));
      await new Promise((resolve) => setTimeout(resolve));
      fixture.detectChanges();
      const cards = [...(fixture.nativeElement as HTMLElement).querySelectorAll('.kpi')];
      const card = cards.find((c) => c.textContent?.includes('Unrealized gains'));
      fixture.destroy();
      return card?.textContent?.replace(/\s+/g, ' ').trim();
    };
    expect(await gains(null, 0)).toBeUndefined();
    expect(await gains(null, 2)).toBe('Unrealized gainsUnknownNo market prices found');
    expect(await gains(5, 0)).toMatch(/^Unrealized gains *arrow_upward *\+£5$/);
    expect(await gains(5, 2)).toContain('2 holdings without a market price left out');
  });

  it('says everything is covered', async () => {
    const result = await line(0, 0);
    expect(result.text).toBe('All accounts are fully covered');
    expect(result.href).toBeUndefined();
  });

  it('reports gaps and behind together, linking to Coverage', async () => {
    const result = await line(2, 1);
    expect(result.text).toBe('2 accounts have gaps, 1 is behind');
    expect(result.href).toBe('/books/abc/coverage');
  });

  it('omits a zero part', async () => {
    expect((await line(1, 0)).text).toBe('1 account has gaps');
  });

  it('omits gaps when only behind', async () => {
    expect((await line(0, 3)).text).toBe('3 accounts are behind');
  });
});

describe('OverviewPage monthly change', () => {
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [OverviewPage],
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    });
    http = TestBed.inject(HttpTestingController);
    TestBed.inject(BookService).meta.set(META);
  });

  const requested = (path: string) =>
    http.match((r) => r.url === `/api/books/abc/versions/2/charts/${path}`).length;

  it('shows one year of monthly changes until Cumulative is ticked', async () => {
    const fixture = TestBed.createComponent(OverviewPage);
    TestBed.tick();
    fixture.detectChanges();
    const element = fixture.nativeElement as HTMLElement;
    const card = element.querySelector('app-chart-card.monthly')!;
    expect(requested('monthly-diff')).toBe(1);
    expect(card.querySelector('mat-select')).not.toBeNull();
    expect(card.textContent).toContain('Monthly change in total balance');

    card.querySelector<HTMLInputElement>('mat-checkbox input')!.click();
    TestBed.tick();
    fixture.detectChanges();

    expect(requested('monthly-cumulative')).toBe(1);
    expect(card.querySelector('mat-select')).toBeNull();
    expect(card.textContent).toContain('Cumulative change in total balance, by year');
  });
});

describe('OverviewPage balances and treemap', () => {
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [OverviewPage],
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    });
    http = TestBed.inject(HttpTestingController);
    TestBed.inject(BookService).meta.set(META);
  });

  const charts = (path: string) =>
    http.match((r) => r.url === `/api/books/abc/versions/2/charts/${path}`).map((r) => r.request.params);

  type Page = { view: { set(v: string): void }; window: { set(v: number): void } };

  function render() {
    const fixture = TestBed.createComponent(OverviewPage);
    TestBed.tick();
    fixture.detectChanges();
    return { fixture, page: fixture.componentInstance as unknown as Page, element: fixture.nativeElement as HTMLElement };
  }

  it('shows the total with a 7-day window by default', () => {
    const { element } = render();
    const [params] = charts('account-line');
    expect(params.get('account')).toBe('total');
    expect(params.get('window')).toBe('7');
    const card = element.querySelector('app-chart-card.balances')!;
    expect(card.textContent).toContain('Balances (7-day average)');
    expect(card.querySelector('.window-field')).not.toBeNull();
  });

  it('asks for the chosen window', () => {
    const { page } = render();
    charts('account-line');
    page.window.set(30);
    TestBed.tick();
    expect(charts('account-line')[0].get('window')).toBe('30');
  });

  it('breaks down by bank at month-end without a window', () => {
    const { fixture, page, element } = render();
    charts('account-line');
    page.view.set('bank');
    TestBed.tick();
    fixture.detectChanges();
    expect(charts('balances-by-bank')[0].get('view')).toBe('bank');
    expect(charts('account-line')).toEqual([]);
    const card = element.querySelector('app-chart-card.balances')!;
    expect(card.textContent).toContain('Month-end balances by bank');
    expect(card.querySelector('.window-field')).toBeNull();
  });

  it('shows the treemap for the last day, then a typed day', () => {
    const { element } = render();
    expect(charts('balance-treemap')[0].get('date')).toBe('2025-03-01');
    const input = element.querySelector<HTMLInputElement>('app-chart-card.treemap input')!;
    input.value = '15/02/2025';
    input.dispatchEvent(new Event('input'));
    input.dispatchEvent(new Event('change'));
    TestBed.tick();
    expect(charts('balance-treemap')[0].get('date')).toBe('2025-02-15');
  });
});
