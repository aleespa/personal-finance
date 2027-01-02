import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { MatDialog } from '@angular/material/dialog';
import { Router, provideRouter } from '@angular/router';
import { of } from 'rxjs';

import { BookService } from '../../core/book.service';
import { BookInfo, UpdateInfo } from '../../core/models';
import { HistoryPage } from './history.page';

const BOOK: BookInfo = {
  id: 'abc',
  name: 'Household',
  created_at: '2026-01-01T00:00:00',
  latest_update: 2,
  updates: 3,
};

function update(seq: number, extra: Partial<UpdateInfo> = {}): UpdateInfo {
  return {
    seq,
    kind: 'workbook',
    summary: `Summary ${seq}`,
    created_at: '2026-03-01T10:00:00',
    as_of: '2026-02-28',
    undone: false,
    has_file: true,
    file_name: 'statement.csv',
    can_undo: false,
    ...extra,
  };
}

const UPDATES = [update(1), update(2, { can_undo: true }), update(3, { undone: true })];

describe('HistoryPage', () => {
  let http: HttpTestingController;
  let router: Router;

  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [HistoryPage],
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    });
    http = TestBed.inject(HttpTestingController);
    router = TestBed.inject(Router);
    vi.spyOn(router, 'navigateByUrl').mockResolvedValue(true);
    TestBed.inject(BookService).book.set(BOOK);
  });

  afterEach(() => http.verify());

  async function setup(updates: UpdateInfo[] = UPDATES) {
    const fixture = TestBed.createComponent(HistoryPage);
    fixture.detectChanges();
    http.expectOne('/api/books/abc/updates').flush(updates);
    await fixture.whenStable();
    fixture.detectChanges();
    return fixture;
  }

  function rowsOf(fixture: { nativeElement: unknown }): Element[] {
    return Array.from((fixture.nativeElement as HTMLElement).querySelectorAll('tr.update-row'));
  }

  it('shows the page header with its subtitle', async () => {
    const fixture = await setup();
    const header = (fixture.nativeElement as HTMLElement).querySelector('header.page-header');
    expect(header?.querySelector('h1')?.textContent).toContain('History');
    expect(header?.querySelector('.page-subtitle')?.textContent?.trim()).toBe(
      'Every change to this Book. Undo removes the latest.',
    );
  });

  it('renders Undo only on the can_undo row', async () => {
    const fixture = await setup();
    expect(rowsOf(fixture).map((r) => !!r.querySelector('button.undo'))).toEqual([
      false,
      true,
      false,
    ]);
  });

  it('has no View link on an undone row but keeps its file', async () => {
    const fixture = await setup();
    const rows = rowsOf(fixture);
    expect(rows.map((r) => !!r.querySelector('a.view'))).toEqual([true, true, false]);
    expect(rows[2].querySelector('a.download')?.getAttribute('href')).toBe(
      '/api/books/abc/updates/3/file',
    );
    expect(rows[2].textContent).toContain('Undone');
    expect(rows[2].textContent).toContain('statement.csv');
  });

  it('shows dates day first', async () => {
    const fixture = await setup();
    const text = (fixture.nativeElement as HTMLElement).querySelector('tr.update-row')!.textContent;
    expect(text).toContain('1 Mar 2026, 10:00');
    expect(text).toContain('28 Feb 2026');
  });

  it('shows an empty state without updates', async () => {
    TestBed.inject(BookService).book.set({ ...BOOK, latest_update: null, updates: 0 });
    const fixture = await setup([]);
    expect((fixture.nativeElement as HTMLElement).textContent).toContain(
      'This Book has no data yet.',
    );
  });

  it('links the empty state to adding the first account', async () => {
    TestBed.inject(BookService).book.set({ ...BOOK, latest_update: null, updates: 0 });
    const fixture = await setup([]);
    const link = (fixture.nativeElement as HTMLElement).querySelector('a.add-first');
    expect(link?.textContent).toContain('Add your first account');
    expect(link?.getAttribute('href')).toBe('/books/abc/manage/accounts');
  });

  it('keeps the undone rows under the empty state', async () => {
    TestBed.inject(BookService).book.set({ ...BOOK, latest_update: null });
    const fixture = await setup([update(1, { undone: true })]);
    expect((fixture.nativeElement as HTMLElement).textContent).toContain(
      'This Book has no data yet.',
    );
    expect(rowsOf(fixture).length).toBe(1);
  });

  it('undoes on confirm and shows the new latest version', async () => {
    const dialog = TestBed.inject(MatDialog);
    const open = vi.spyOn(dialog, 'open').mockReturnValue({ afterClosed: () => of(true) } as never);
    const fixture = await setup();
    (
      (fixture.nativeElement as HTMLElement).querySelector('button.undo') as HTMLButtonElement
    ).click();

    expect(open.mock.calls[0][1]?.data).toMatchObject({
      message: 'Undo update #2? This removes: Summary 2',
    });
    http
      .expectOne('/api/books/abc/updates/2/undo')
      .flush(update(2, { undone: true }));
    http.expectOne('/api/books/abc').flush({ ...BOOK, latest_update: 1 });
    http.expectOne('/api/books/abc/versions/1/meta').flush({ book_id: 'abc', update: 1 });
    fixture.detectChanges();
    http.expectOne('/api/books/abc/updates').flush(UPDATES);
    await fixture.whenStable();

    const books = TestBed.inject(BookService);
    expect(books.book()?.latest_update).toBe(1);
    expect(books.meta()?.update).toBe(1);
    // The URL has no v, so there is nothing to navigate to.
    expect(router.navigateByUrl).not.toHaveBeenCalled();
  });

  it('renders a mat-table sortable by # and date, in API order by default', async () => {
    const fixture = await setup();
    const element = fixture.nativeElement as HTMLElement;
    expect(element.querySelector('table.mat-mdc-table')).not.toBeNull();
    expect(element.querySelector('table.data-table')).toBeNull();
    const seqs = () =>
      Array.from(element.querySelectorAll('tr.update-row td.num')).map((c) => c.textContent?.trim());
    expect(seqs()).toEqual(['1', '2', '3']);
    const headers = element.querySelectorAll('th[mat-sort-header]');
    expect(headers.length).toBe(2);
    (headers[0] as HTMLElement).click();
    (headers[0] as HTMLElement).click();
    await fixture.whenStable();
    fixture.detectChanges();
    expect(seqs()).toEqual(['3', '2', '1']);
  });
});
