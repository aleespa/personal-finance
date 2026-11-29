import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { BookService } from '../../core/book.service';
import { CoverageTable, VersionMeta } from '../../core/models';
import { CoveragePage } from './coverage.page';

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

const TABLE: CoverageTable = {
  end_date: '2025-03-01',
  accounts: [
    {
      id: 'Bank A',
      uid: 'u1',
      covered_from: '2025-01-01',
      covered_through: '2025-03-01',
      assumed: false,
      behind: false,
      blocks: [
        { start: '2025-01-01', end: '2025-01-31', update: 1, vintage: '2025-02-01', assumed: false },
        { start: '2025-02-10', end: '2025-03-01', update: 2, vintage: '2025-03-01', assumed: false },
      ],
      gaps: [{ start: '2025-02-01', end: '2025-02-09', days: 9 }],
    },
    {
      id: 'Bank B',
      uid: 'u2',
      covered_from: null,
      covered_through: null,
      assumed: true,
      behind: false,
      blocks: [],
      gaps: [],
    },
  ],
};

describe('CoveragePage', () => {
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [CoveragePage],
      providers: [provideHttpClient(), provideHttpClientTesting()],
    });
    http = TestBed.inject(HttpTestingController);
    TestBed.inject(BookService).meta.set(META);
  });

  async function render() {
    const fixture = TestBed.createComponent(CoveragePage);
    TestBed.tick();
    http.expectOne('/api/books/abc/versions/2/coverage').flush(TABLE);
    await new Promise((resolve) => setTimeout(resolve));
    fixture.detectChanges();
    return fixture.nativeElement as HTMLElement;
  }

  it('requests the coverage chart', async () => {
    await render();
    expect(http.match('/api/books/abc/versions/2/charts/coverage').length).toBe(1);
  });

  it('explains what a gap is', async () => {
    const element = await render();
    expect(element.textContent).toContain(
      'Gaps are periods with no data between an account’s first and last covered dates.',
    );
  });

  it('lists each account with its covered dates, gaps and assumed flag', async () => {
    const element = await render();
    const rows = Array.from(element.querySelectorAll('tbody tr')).map((tr) =>
      Array.from(tr.querySelectorAll('td')).map((td) => td.textContent?.replace(/\s+/g, ' ').trim()),
    );
    expect(Array.from(element.querySelectorAll('thead th')).map((th) => th.textContent?.trim())).toEqual([
      'Account',
      'Covered from',
      'Covered to',
      'Gaps',
      'Assumed',
    ]);
    expect(rows).toEqual([
      ['Bank A', '01/01/2025', '01/03/2025', '01/02/2025 – 09/02/2025 (9 days)', 'No'],
      ['Bank B', '—', '—', '—', 'Yes'],
    ]);
  });

  it('shows a legend of update dates, newest first, with the gap', async () => {
    const element = await render();
    const items = Array.from(element.querySelectorAll('.legend-item')).map((i) => i.textContent?.trim());
    expect(items).toEqual(['01/03/2025', '01/02/2025', 'Gap']);
  });

  it('shows Behind only when an account is behind, not for a closed one', async () => {
    const withBehind = (behind: boolean) => ({
      ...TABLE,
      accounts: [{ ...TABLE.accounts[0], covered_through: '2025-02-15', behind }],
    });
    for (const [behind, expected] of [[false, false], [true, true]] as const) {
      const fixture = TestBed.createComponent(CoveragePage);
      TestBed.tick();
      http.expectOne('/api/books/abc/versions/2/coverage').flush(withBehind(behind));
      await new Promise((resolve) => setTimeout(resolve));
      fixture.detectChanges();
      const items = Array.from((fixture.nativeElement as HTMLElement).querySelectorAll('.legend-item')).map((i) => i.textContent?.trim());
      expect(items.includes('Behind')).toBe(expected);
      http.match('/api/books/abc/versions/2/charts/coverage');
    }
  });

  it('renders the table as a mat-table', async () => {
    const element = await render();
    expect(element.querySelector('table.mat-mdc-table')).not.toBeNull();
    expect(element.querySelector('table.data-table')).toBeNull();
  });
});
