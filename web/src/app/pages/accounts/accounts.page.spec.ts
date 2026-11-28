import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { By } from '@angular/platform-browser';
import { provideRouter } from '@angular/router';
import type { ICellRendererParams } from 'ag-grid-community';

import { AccountStats, AccountsTable, VersionMeta } from '../../core/models';
import { BookService } from '../../core/book.service';
import { AccountsTableComponent, updatedCell } from './accounts-table.component';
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
    days_since_update: 5,
    stale: false,
    trend: [90, 95, 100],
    ...overrides,
  };
}

const stale = (id: string) => account(id, { stale: true, days_since_update: 120 });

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

  it('summarises stale accounts', async () => {
    const fixture = await render({
      stale_after_days: 60,
      accounts: [stale('A'), stale('B'), account('C'), stale('D'), stale('E')],
    });
    const text = (fixture.nativeElement as HTMLElement).querySelector('.freshness')?.textContent;
    expect(text).toContain('4 active accounts haven’t been updated in over 60 days');
    expect(text).toContain('(A, B, D and 1 more)');
  });

  it('says so when every account is up to date', async () => {
    const fixture = await render({ stale_after_days: 60, accounts: [account('A')] });
    const text = (fixture.nativeElement as HTMLElement).querySelector('.freshness')?.textContent;
    expect(text).toContain('All active accounts updated in the last 60 days');
  });

  /** The account each detail request asks for, by path. */
  function detailRequests() {
    const paths = ['charts/account-line', 'charts/account-flows', 'charts/account-activity', 'entries'];
    return Object.fromEntries(
      paths.map((path) => {
        const pending = http.match((r) => r.url === `/api/books/abc/versions/1/${path}`);
        return [path, pending.at(-1)?.request.params.get('account')];
      }),
    );
  }

  it('opens on the account with the largest balance', async () => {
    const fixture = await render({
      stale_after_days: 60,
      accounts: [account('Small', { balance: 10 }), account('Big', { balance: 900 })],
    });
    expect(detailRequests()).toEqual({
      'charts/account-line': 'Big',
      'charts/account-flows': 'Big',
      'charts/account-activity': 'Big',
      entries: 'Big',
    });
    const table = fixture.debugElement.query(By.directive(AccountsTableComponent));
    expect(table.componentInstance.selected()).toBe('Big');
  });

  it('shows the clicked account in every detail panel', async () => {
    const fixture = await render({
      stale_after_days: 60,
      accounts: [account('Small', { balance: 1234 }), account('Big', { balance: 9000 })],
    });
    detailRequests(); // discard the initial requests for 'Big'
    const table = fixture.debugElement.query(By.directive(AccountsTableComponent));
    (table.componentInstance as AccountsTableComponent).selectedChange.emit('Small');
    TestBed.tick();
    fixture.detectChanges();

    expect(Object.values(detailRequests())).toEqual(['Small', 'Small', 'Small', 'Small']);
    const cards = (fixture.nativeElement as HTMLElement).querySelector('.kpis')?.textContent;
    expect(cards).toContain('£1,234');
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
        .flush({ stale_after_days: 60, accounts: [account('Big')] });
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

describe('updatedCell', () => {
  const cell = (row: AccountStats) =>
    updatedCell({ data: row } as ICellRendererParams<AccountStats>);

  it('flags stale accounts with an icon and a label', () => {
    const element = cell(stale('A')) as HTMLElement;
    expect(element.classList).toContain('stale');
    expect(element.textContent).toBe('warningStale · 120 days ago');
    expect(element.querySelector('.material-symbols-outlined')?.getAttribute('aria-hidden')).toBe('true');
  });

  it('shows recent updates plainly', () => {
    expect((cell(account('A', { days_since_update: 1 })) as HTMLElement).textContent).toBe('1 day ago');
    expect((cell(account('A', { days_since_update: 0 })) as HTMLElement).textContent).toBe('today');
  });

  it('shows a dash when there is nothing to update (Holdings)', () => {
    expect(cell(account('Holdings', { days_since_update: null }))).toBe('—');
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
