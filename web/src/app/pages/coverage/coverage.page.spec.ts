import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { MatDialog } from '@angular/material/dialog';
import { Router, provideRouter } from '@angular/router';
import { of } from 'rxjs';

import { BookService } from '../../core/book.service';
import { CoverageTable, VersionMeta } from '../../core/models';
import {
  DeclareCoverageData,
  DeclareCoverageDialog,
} from '../manage-accounts/declare-coverage.dialog';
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
  exchange_rates: { rates: [], warnings: [] },
};

const TABLE: CoverageTable = {
  end_date: '2025-03-01',
  accounts: [
    {
      id: 'Bank A',
      uid: 'u1',
      covered_from: '2025-01-01',
      covered_through: '2025-03-01',
      behind: false,
      shade: ['#2a78d4', 0, 1],
      blocks: [
        {
          start: '2025-01-01',
          end: '2025-01-31',
          update: 1,
          vintage: '2025-02-01',
        },
        {
          start: '2025-02-10',
          end: '2025-03-01',
          update: 2,
          vintage: '2025-03-01',
        },
      ],
      gaps: [{ start: '2025-02-01', end: '2025-02-09', days: 9 }],
    },
    {
      id: 'Bank B',
      uid: 'u2',
      covered_from: null,
      covered_through: null,
      behind: false,
      shade: ['#2a78d4', 0, 1],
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
    http.expectOne(REMOVE_URL).flush(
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

  it('offers no changes on a past version', async () => {
    TestBed.inject(BookService).book.set({
      id: 'abc',
      name: 'Book',
      created_at: '2025-03-01',
      latest_update: 5,
      updates: 5,
    });
    const element = await render();
    expect(element.querySelector('rect.block[role="button"]')).toBeNull();
    expect(element.textContent).toContain('Go to the latest version to change coverage.');
    expect(element.querySelector('button.declare')).toBeNull();
  });

  it('shows the selection panel above the timeline, and no table', async () => {
    const { element } = await renderSelected();
    const panel = element.querySelector('.selection')!;
    const timeline = element.querySelector('app-coverage-timeline')!;
    expect(panel.compareDocumentPosition(timeline)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    expect(element.querySelector('table')).toBeNull();
  });

  it("declares coverage for the selected block's account, then shows the new version", async () => {
    const open = vi
      .spyOn(TestBed.inject(MatDialog), 'open')
      .mockReturnValue({ afterClosed: () => of(true) } as never);
    const afterSave = vi
      .spyOn(TestBed.inject(BookService), 'afterSave')
      .mockReturnValue(of(undefined));
    const { element } = await renderSelected();
    element.querySelector<HTMLButtonElement>('button.declare')!.click();
    expect(open.mock.calls[0][0]).toBe(DeclareCoverageDialog);
    expect(open.mock.calls[0][1]?.data).toEqual({
      bookId: 'abc',
      base: 2,
      accounts: TABLE.accounts,
      uid: 'u1',
    });
    expect(afterSave).toHaveBeenCalledWith('abc');
  });

  it('opens the declare dialog with no account chosen when nothing is selected', async () => {
    const open = vi
      .spyOn(TestBed.inject(MatDialog), 'open')
      .mockReturnValue({ afterClosed: () => of(undefined) } as never);
    const afterSave = vi.spyOn(TestBed.inject(BookService), 'afterSave');
    const element = await render();
    element.querySelector<HTMLButtonElement>('button.declare')!.click();
    expect((open.mock.calls[0][1]?.data as DeclareCoverageData).uid).toBeNull();
    expect(afterSave).not.toHaveBeenCalled();
  });

  it('shows why the coverage could not be loaded', async () => {
    const fixture = TestBed.createComponent(CoveragePage);
    TestBed.tick();
    http
      .expectOne('/api/books/abc/versions/2/coverage')
      .flush({ detail: 'Broken.' }, { status: 409, statusText: 'Conflict' });
    await new Promise((resolve) => setTimeout(resolve));
    fixture.detectChanges();
    const element = fixture.nativeElement as HTMLElement;
    expect(element.querySelector('[role="alert"]')?.textContent).toContain('Broken.');
    expect(element.querySelector('button.declare')).toBeNull();
  });

  it('shows a legend of the gap only, no update dates', async () => {
    const element = await render();
    const items = Array.from(element.querySelectorAll('.legend-item')).map((i) =>
      i.textContent?.trim(),
    );
    expect(items).toEqual(['Gap']);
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
});
