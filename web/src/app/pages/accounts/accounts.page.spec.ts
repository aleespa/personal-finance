import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { By } from '@angular/platform-browser';
import { provideRouter } from '@angular/router';
import type { ICellRendererParams } from 'ag-grid-community';

import { AccountStats, AccountsTable, VersionMeta } from '../../core/models';
import { BookService } from '../../core/book.service';
import { AccountsTableComponent, accountColumns, flagCell, gapsText } from './accounts-table.component';
import { entryColumn } from './entries-table.component';
import { AccountsPage } from './accounts.page';

const META: VersionMeta = {
  book_id: 'abc',
  update: 1,
  as_of: '2025-03-01',
  accounts: [],
  date_min: '2025-01-01',
  date_max: '2025-03-01',
  years: [2025],
  months: ['2025-03-31'],
  has_holdings: false,
  exchange_rates: { rates: [], warnings: [] },
};

function account(id: string, overrides: Partial<AccountStats> = {}): AccountStats {
  return {
    id,
    bank: 'Bank',
    type: 'Current',
    currency: 'GBP',
    status: 'Active',
    account_number: '1234',
    balance: 100,
    balance_currency: 'GBP',
    balance_gbp: overrides.balance ?? 100,
    share_of_assets: 0.5,
    change_1m: 0,
    change_12m: 10,
    change_ytd: -5,
    average_12m: 90,
    lowest: { value: 10, date: '2025-01-02' },
    highest: { value: 200, date: '2025-02-02' },
    largest_increase: { value: 50, date: '2025-01-15' },
    largest_decrease: { value: -40, date: '2025-02-15' },
    first_entry: '2025-01-01',
    last_entry: '2025-03-01',
    closed_date: null,
    age_years: 0.2,
    entries: 12,
    entries_per_month: 6,
    covered_through: '2025-03-01',
    gaps: 0,
    gap_days: 0,
    flag: null,
    trend: [90, 95, 100],
    ...overrides,
  };
}


describe('AccountsPage', () => {
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [AccountsPage],
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    });
    http = TestBed.inject(HttpTestingController);
    TestBed.inject(BookService).meta.set(META);
  });

  /**
   * Renders the page and answers the accounts request. Chart requests stay
   * pending (whenStable would wait for them, and Plotly can't render here).
   */
  async function render(table: AccountsTable) {
    const fixture = TestBed.createComponent(AccountsPage);
    TestBed.tick();
    http.expectOne('/api/books/abc/versions/1/accounts').flush(table);
    await new Promise((resolve) => setTimeout(resolve)); // let the resource settle
    fixture.detectChanges();
    return fixture;
  }

  it('shows a foreign account in its currency, with its value in pounds', async () => {
    const fixture = await render({
      accounts: [
        account('Pounds', { balance: 500 }),
        account('Pesos', {
          currency: 'MXN', balance_currency: 'MXN', balance: 20000, balance_gbp: 840, change_12m: 1500,
        }),
      ],
    });
    // The largest in pounds is shown first.
    const kpis = (fixture.nativeElement as HTMLElement).querySelector('.kpis')?.textContent;
    expect(kpis).toContain('MX$20,000');
    expect(kpis).toContain('£840 in pounds');
    expect(kpis).toContain('+MX$1,500 over 12 months');
  });

  it('adds the pounds column only when an account is in another currency', () => {
    const headers = (foreign: boolean) =>
      accountColumns(foreign).flatMap((c) => ('children' in c ? c.children.map((k) => k.headerName) : [c.headerName]));
    expect(headers(true)).toContain('In pounds');
    expect(headers(false)).not.toContain('In pounds');
    expect(headers(false)).toContain('Current');
  });

  /** The account each detail request asks for, by path. */
  function detailRequests() {
    const paths = [
      'charts/account-line',
      'charts/account-flows',
      'charts/account-activity',
      'charts/account-coverage',
      'entries',
    ];
    return Object.fromEntries(
      paths.map((path) => {
        const pending = http.match((r) => r.url === `/api/books/abc/versions/1/${path}`);
        return [path, pending.at(-1)?.request.params.get('account')];
      }),
    );
  }

  it('opens on the account with the largest balance', async () => {
    const fixture = await render({
      accounts: [account('Small', { balance: 10 }), account('Big', { balance: 900 })],
    });
    expect(detailRequests()).toEqual({
      'charts/account-line': 'Big',
      'charts/account-flows': 'Big',
      'charts/account-activity': 'Big',
      'charts/account-coverage': undefined,
      entries: 'Big',
    });
    const table = fixture.debugElement.query(By.directive(AccountsTableComponent));
    expect(table.componentInstance.selected()).toBe('Big');
  });

  it('leaves the by-bank chart to the Overview and names the table Accounts', async () => {
    const fixture = await render({ accounts: [account('Big', { balance: 900 })] });
    expect(http.match((r) => r.url.endsWith('/charts/balances-by-bank'))).toEqual([]);
    const element = fixture.nativeElement as HTMLElement;
    expect(element.querySelector('.table-card h2')?.textContent?.trim()).toBe('Accounts');
  });

  it('shows the entries above the account charts', async () => {
    const fixture = await render({ accounts: [account('Big', { balance: 900 })] });
    const element = fixture.nativeElement as HTMLElement;
    const entries = element.querySelector('.entries-card')!;
    const line = element.querySelector('.detail app-chart-card')!;
    expect(entries.compareDocumentPosition(line) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it('asks for a 7-day line, then a daily one', async () => {
    const fixture = await render({ accounts: [account('Big', { balance: 900 })] });
    const line = () => http.match((r) => r.url.endsWith('/charts/account-line')).at(-1)?.request.params;
    expect(line()?.get('window')).toBe('7');
    (fixture.componentInstance as unknown as { smooth: { set(v: boolean): void } }).smooth.set(false);
    TestBed.tick();
    expect(line()?.get('window')).toBe('1');
  });

  it('shows the clicked account in every detail panel', async () => {
    const fixture = await render({
      accounts: [account('Small', { balance: 1234 }), account('Big', { balance: 9000 })],
    });
    detailRequests(); // discard the initial requests for 'Big'
    const table = fixture.debugElement.query(By.directive(AccountsTableComponent));
    (table.componentInstance as AccountsTableComponent).selectedChange.emit('Small');
    TestBed.tick();
    fixture.detectChanges();

    expect(Object.values(detailRequests())).toEqual(['Small', 'Small', 'Small', undefined, 'Small']);
    const cards = (fixture.nativeElement as HTMLElement).querySelector('.kpis')?.textContent;
    expect(cards).toContain('£1,234');
  });
  it('shows the account coverage as a read-only timeline', async () => {
    const fixture = await render({ accounts: [account('Big', { balance: 900 })] });
    const block = { start: '2025-01-01', end: '2025-03-01', update: 1, vintage: '2025-03-01' };
    const other = { id: 'Other', uid: 'u2', covered_from: null, covered_through: null, behind: false, shade: ['#2a78d4', 0, 1], blocks: [], gaps: [] };
    http.expectOne('/api/books/abc/versions/1/coverage').flush({
      end_date: '2025-03-01',
      accounts: [
        { ...other, id: 'Big', uid: 'u1', covered_from: '2025-01-01', covered_through: '2025-03-01', blocks: [block] },
        other,
      ],
    });
    await new Promise((resolve) => setTimeout(resolve));
    fixture.detectChanges();
    const timeline = (fixture.nativeElement as HTMLElement).querySelector('app-coverage-timeline')!;
    expect(Array.from(timeline.querySelectorAll('.label')).map((l) => l.textContent?.trim())).toEqual(['Big']);
    expect(timeline.querySelector('rect.block[role="button"]')).toBeNull();
    expect(detailRequests()['charts/account-coverage']).toBeUndefined();
  });

  it('an Investment account has coverage and entries like any other', async () => {
    const fixture = await render({
      accounts: [account('Small', { balance: 10 }), account('Broker', { balance: 900 })],
    });
    const block = { start: '2025-01-01', end: '2025-03-01', update: 1, vintage: '2025-03-01' };
    http.expectOne('/api/books/abc/versions/1/coverage').flush({
      end_date: '2025-03-01',
      accounts: [{ id: 'Broker', uid: 'u1', covered_from: '2025-01-01', covered_through: '2025-03-01',
                   behind: false, shade: ['#2a78d4', 0, 1], blocks: [block], gaps: [] }],
    });
    await new Promise((resolve) => setTimeout(resolve));
    fixture.detectChanges();
    const element = fixture.nativeElement as HTMLElement;
    expect(element.textContent).toContain('Coverage');
    expect(Array.from(element.querySelectorAll('h3')).map((h) => h.textContent?.trim())).toContain('Entries');
  });

  describe('Edit entries link', () => {
    async function renderAt(update: number, latest: number) {
      const book = TestBed.inject(BookService);
      book.book.set({ id: 'abc', name: 'B', created_at: '', latest_update: latest, updates: latest });
      book.meta.set({
        ...META,
        update,
        accounts: [{ id: 'Big', uid: 'u9', bank: 'Bank', type: 'Current', currency: 'GBP', status: 'Active' }],
      });
      const fixture = TestBed.createComponent(AccountsPage);
      TestBed.tick();
      http
        .expectOne(`/api/books/abc/versions/${update}/accounts`)
        .flush({ accounts: [account('Big')] });
      await new Promise((resolve) => setTimeout(resolve));
      fixture.detectChanges();
      return fixture.nativeElement as HTMLElement;
    }

    it('links to the entries editor on the latest version', async () => {
      const link = (await renderAt(2, 2)).querySelector('a.edit-entries');
      expect(link?.getAttribute('href')).toBe('/books/abc/manage/accounts/u9/entries');
      expect(link?.textContent).toContain('Edit entries');
    });

    it('hides the link on a past version', async () => {
      expect((await renderAt(1, 2)).querySelector('a.edit-entries')).toBeNull();
    });
  });
});

describe('flagCell', () => {
  const cell = (row: AccountStats) => flagCell({ data: row } as ICellRendererParams<AccountStats>);

  it.each([
    ['gaps', 'warningHas gaps'],
    ['behind', 'warningBehind'],
    ['gaps_behind', 'warningHas gaps, behind'],
  ] as const)('flags %s with an icon and text', (flag, text) => {
    const element = cell(account('A', { flag })) as HTMLElement;
    expect(element.textContent).toBe(text);
    expect(element.querySelector('.material-symbols-outlined')?.getAttribute('aria-hidden')).toBe('true');
  });

  it('shows a dash without a flag', () => {
    expect(cell(account('A'))).toBe('—');
  });
});

describe('gapsText', () => {
  it('shows the count and total days', () => {
    expect(gapsText(account('A', { gaps: 2, gap_days: 14 }))).toBe('2 (14 days)');
    expect(gapsText(account('A', { gaps: 1, gap_days: 1 }))).toBe('1 (1 day)');
    expect(gapsText(account('A'))).toBe('0');
  });
});

describe('entryColumn', () => {
  const format = (kind: Parameters<typeof entryColumn>[0]['kind'], value: unknown) => {
    const column = entryColumn({ field: 'f', header: 'F', kind });
    const formatter = column.valueFormatter as (p: { value: unknown }) => string;
    return formatter({ value });
  };

  it('formats each kind', () => {
    expect(format('date', '2025-08-08')).toBe('8 Aug 2025');
    expect(format('money', 1234.5)).toBe('£1,234.50');
    expect(format('signed_money', -20)).toBe('-£20.00');
    expect(format('signed_money', 350)).toBe('+£350.00');
    expect(format('number', 3)).toBe('3');
    expect(format('text', 'Buy')).toBe('Buy');
    expect(format('money', null)).toBe('—');
  });

  it('right-aligns numbers', () => {
    expect(entryColumn({ field: 'f', header: 'F', kind: 'money' }).type).toBe('rightAligned');
    expect(entryColumn({ field: 'f', header: 'F', kind: 'text' }).type).toBeUndefined();
  });
});
