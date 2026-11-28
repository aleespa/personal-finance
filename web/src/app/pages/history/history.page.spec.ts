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
  });

  it('shows an empty state without updates', async () => {
    const fixture = await setup([]);
    expect((fixture.nativeElement as HTMLElement).textContent).toContain(
      'This Book has no data yet.',
    );
  });

  it('undoes on confirm, refreshes and navigates to history', async () => {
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
    fixture.detectChanges();
    http.expectOne('/api/books/abc/updates').flush(UPDATES);
    await fixture.whenStable();

    expect(TestBed.inject(BookService).book()?.latest_update).toBe(1);
    expect(router.navigateByUrl).toHaveBeenCalledWith('/books/abc/history');
  });
});
