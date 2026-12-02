import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { MatDialog } from '@angular/material/dialog';
import { Router, provideRouter } from '@angular/router';
import { of } from 'rxjs';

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
        {
          start: '2025-01-01',
          end: '2025-01-31',
          update: 1,
          vintage: '2025-02-01',
          assumed: false,
        },
        {
          start: '2025-02-10',
          end: '2025-03-01',
          update: 2,
          vintage: '2025-03-01',
          assumed: false,
        },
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
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    });
    http = TestBed.inject(HttpTestingController);
    const books = TestBed.inject(BookService);
    books.meta.set(META);
    books.book.set({
      id: 'abc',
      name: 'Book',
      created_at: '2025-03-01',
      latest_update: 2,
      updates: 2,
    });
  });

  async function render() {
    const fixture = TestBed.createComponent(CoveragePage);
    TestBed.tick();
    http.expectOne('/api/books/abc/versions/2/coverage').flush(TABLE);
    await new Promise((resolve) => setTimeout(resolve));
    fixture.detectChanges();
    return fixture.nativeElement as HTMLElement;
  }

  const REMOVE_URL = '/api/books/abc/accounts/u1/coverage/remove';

  function selectSecondBlock(element: HTMLElement) {
    const block = element.querySelector<SVGRectElement>('rect.block[data-start="2025-02-10"]')!;
    block.dispatchEvent(new MouseEvent('click', { bubbles: true }));
  }

  async function renderSelected() {
    const fixture = TestBed.createComponent(CoveragePage);
    TestBed.tick();
    http.expectOne('/api/books/abc/versions/2/coverage').flush(TABLE);
    await new Promise((resolve) => setTimeout(resolve));
    fixture.detectChanges();
    const element = fixture.nativeElement as HTMLElement;
    selectSecondBlock(element);
    fixture.detectChanges();
    return { fixture, element };
  }

  it('shows the timeline instead of the Plotly chart', async () => {
    const element = await render();
    expect(element.querySelector('app-coverage-timeline')).not.toBeNull();
    expect(http.match('/api/books/abc/versions/2/charts/coverage').length).toBe(0);
  });

  it('shows the selection panel with the range to remove', async () => {
    const { element } = await renderSelected();
    const panel = element.querySelector('.selection')!;
    expect(panel.textContent).toContain('Bank A');
    expect(panel.textContent).toContain('Removes 10/02/2025 to 01/03/2025 (1 block)');
    expect(panel.querySelector('button.remove')?.textContent?.trim()).toBe('Remove');
  });

  it('asks the server, confirms the 409 message, then saves with confirm', async () => {
    const open = vi
      .spyOn(TestBed.inject(MatDialog), 'open')
      .mockReturnValue({ afterClosed: () => of(true) } as never);
    const afterSave = vi
      .spyOn(TestBed.inject(BookService), 'afterSave')
      .mockReturnValue(of(undefined));
    const { fixture, element } = await renderSelected();
    element.querySelector<HTMLButtonElement>('button.remove')!.click();
    const first = http.expectOne(REMOVE_URL);
    expect(first.request.body).toEqual({ base_update: 2, start: '2025-02-10', confirm: false });
    first.flush(
      { detail: 'Bank A: removing coverage from 10/02/2025 removes 1 block.' },
      { status: 409, statusText: 'Conflict' },
    );
    expect(open.mock.calls[0][1]?.data).toEqual({
      title: 'Remove coverage?',
      message: 'Bank A: removing coverage from 10/02/2025 removes 1 block.',
      confirmLabel: 'Remove',
    });
    const second = http.expectOne(REMOVE_URL);
    expect(second.request.body).toEqual({ base_update: 2, start: '2025-02-10', confirm: true });
    second.flush({ seq: 3 }, { status: 201, statusText: 'Created' });
    fixture.detectChanges();
    expect(afterSave).toHaveBeenCalledWith('abc');
    expect(element.querySelector('.selection')).toBeNull();
  });

  it('opens History when the latest version can no longer be shown', async () => {
    vi.spyOn(TestBed.inject(MatDialog), 'open').mockReturnValue({
      afterClosed: () => of(true),
    } as never);
    const books = TestBed.inject(BookService);
    vi.spyOn(books, 'afterSave').mockImplementation(() => {
      books.meta.set(null);
      return of(undefined);
    });
    const navigate = vi.spyOn(TestBed.inject(Router), 'navigateByUrl').mockResolvedValue(true);
    const { element } = await renderSelected();
    element.querySelector<HTMLButtonElement>('button.remove')!.click();
    http.expectOne(REMOVE_URL).flush({ detail: 'msg' }, { status: 409, statusText: 'Conflict' });
    http.expectOne(REMOVE_URL).flush({ seq: 3 }, { status: 201, statusText: 'Created' });
    expect(navigate).toHaveBeenCalledWith('/books/abc/history');
  });

  it('clears an error when another block is selected', async () => {
    const { fixture, element } = await renderSelected();
    element.querySelector<HTMLButtonElement>('button.remove')!.click();
    http
      .expectOne(REMOVE_URL)
      .flush(
        {
          detail: [
            { loc: ['body', 'start'], msg: 'No coverage block of Bank A starts on 10/02/2025.' },
          ],
        },
        { status: 422, statusText: 'Unprocessable Entity' },
      );
    fixture.detectChanges();
    element
      .querySelector<SVGRectElement>('rect.block[data-start="2025-01-01"]')!
      .dispatchEvent(new MouseEvent('click', { bubbles: true }));
    fixture.detectChanges();
    expect(element.querySelector('.selection [role="alert"]')).toBeNull();
  });

  it('shows a 422 problem in the panel', async () => {
    const { fixture, element } = await renderSelected();
    element.querySelector<HTMLButtonElement>('button.remove')!.click();
    http.expectOne(REMOVE_URL).flush(
      {
        detail: [
          { loc: ['body', 'start'], msg: 'No coverage block of Bank A starts on 10/02/2025.' },
        ],
      },
      { status: 422, statusText: 'Unprocessable Entity' },
    );
    fixture.detectChanges();
    expect(element.querySelector('.selection [role="alert"]')?.textContent).toContain(
      'No coverage block of Bank A starts on 10/02/2025.',
    );
  });

  it('offers no removal on a past version', async () => {
    TestBed.inject(BookService).book.set({
      id: 'abc',
      name: 'Book',
      created_at: '2025-03-01',
      latest_update: 5,
      updates: 5,
    });
    const element = await render();
    expect(element.querySelector('rect.block[role="button"]')).toBeNull();
    expect(element.textContent).toContain('Go to the latest version to remove coverage.');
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
      Array.from(tr.querySelectorAll('td')).map((td) =>
        td.textContent?.replace(/\s+/g, ' ').trim(),
      ),
    );
    expect(
      Array.from(element.querySelectorAll('thead th')).map((th) => th.textContent?.trim()),
    ).toEqual(['Account', 'Covered from', 'Covered to', 'Gaps', 'Assumed']);
    expect(rows).toEqual([
      ['Bank A', '01/01/2025', '01/03/2025', '01/02/2025 – 09/02/2025 (9 days)', 'No'],
      ['Bank B', '—', '—', '—', 'Yes'],
    ]);
  });

  it('shows a legend of update dates, newest first, with the gap', async () => {
    const element = await render();
    const items = Array.from(element.querySelectorAll('.legend-item')).map((i) =>
      i.textContent?.trim(),
    );
    expect(items).toEqual(['01/03/2025', '01/02/2025', 'Gap']);
  });

  it('shows Behind only when an account is behind, not for a closed one', async () => {
    const withBehind = (behind: boolean) => ({
      ...TABLE,
      accounts: [{ ...TABLE.accounts[0], covered_through: '2025-02-15', behind }],
    });
    for (const [behind, expected] of [
      [false, false],
      [true, true],
    ] as const) {
      const fixture = TestBed.createComponent(CoveragePage);
      TestBed.tick();
      http.expectOne('/api/books/abc/versions/2/coverage').flush(withBehind(behind));
      await new Promise((resolve) => setTimeout(resolve));
      fixture.detectChanges();
      const items = Array.from(
        (fixture.nativeElement as HTMLElement).querySelectorAll('.legend-item'),
      ).map((i) => i.textContent?.trim());
      expect(items.includes('Behind')).toBe(expected);
    }
  });

  it('renders the table as a mat-table', async () => {
    const element = await render();
    expect(element.querySelector('table.mat-mdc-table')).not.toBeNull();
    expect(element.querySelector('table.data-table')).toBeNull();
  });
});
