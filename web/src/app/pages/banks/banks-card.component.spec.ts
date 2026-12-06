import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { of } from 'rxjs';

import { BookService } from '../../core/book.service';
import { BanksTable, BookInfo, VersionMeta } from '../../core/models';
import { BANK_PALETTE } from '../../shared/chart-theme';
import { BanksCardComponent } from './banks-card.component';

const BOOK: BookInfo = { id: 'abc', name: 'B', created_at: '2026-01-01T00:00:00', latest_update: 2, updates: 2 };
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
};
const UID = '11111111-1111-1111-1111-111111111111';
const TABLE: BanksTable = {
  rows: [
    {
      bank_uid: UID, name: 'Northbank', color: '#2a78d6', editable: true, accounts: 3, closed_accounts: 1,
      balance: 1234.4, delta_1y: 200, first_entry: '2024-01-05', transactions: 1500, duplicate_color: true,
    },
    {
      bank_uid: '22222222-2222-2222-2222-222222222222', name: 'Westgate Bank', color: '#2a78d6', editable: true,
      accounts: 1, closed_accounts: 0, balance: -20, delta_1y: null, first_entry: '2025-03-01', transactions: 1,
      duplicate_color: true,
    },
    {
      bank_uid: null, name: 'No bank', color: '#898781', editable: false, accounts: 1, closed_accounts: 0,
      balance: 10, delta_1y: -5, first_entry: '2024-01-01', transactions: 1, duplicate_color: false,
    },
  ],
};

describe('BanksCardComponent', () => {
  let http: HttpTestingController;
  let books: BookService;
  const afterSave = vi.fn(() => of(undefined));

  beforeEach(() => {
    afterSave.mockClear();
    TestBed.configureTestingModule({
      imports: [BanksCardComponent],
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    });
    http = TestBed.inject(HttpTestingController);
    books = TestBed.inject(BookService);
    books.book.set(BOOK);
    books.meta.set(META);
    books.afterSave = afterSave;
  });

  afterEach(() => {
    document.querySelectorAll('.cdk-overlay-container').forEach((e) => (e.innerHTML = ''));
  });

  async function setup() {
    const fixture = TestBed.createComponent(BanksCardComponent);
    TestBed.tick();
    http.expectOne('/api/books/abc/versions/2/banks').flush(TABLE);
    await new Promise((resolve) => setTimeout(resolve));
    fixture.detectChanges();
    return fixture;
  }

  const el = (f: { nativeElement: unknown }) => f.nativeElement as HTMLElement;
  const rows = (f: { nativeElement: unknown }) => [...el(f).querySelectorAll('tr.mat-mdc-row')];
  const cells = (row: Element) => [...row.querySelectorAll('td')].map((c) => c.textContent!.replace(/\s+/g, ' ').trim());
  // Not whenStable: BookService's update list request stays pending in these tests.
  const settle = async (f: { detectChanges(): void }) => {
    await new Promise((resolve) => setTimeout(resolve));
    f.detectChanges();
  };

  it('renders rows', async () => {
    const f = await setup();
    const [north, west] = rows(f);
    const text = cells(north);
    expect(text[1]).toContain('Northbank');
    expect(text).toContain('3 (1 closed)');
    expect(text).toContain('£1,234');
    expect(text.some((t) => t.includes('+£200'))).toBe(true);
    expect(north.querySelector('.delta.up')).not.toBeNull();
    expect(text).toContain('Jan 2024');
    expect(text).toContain('1,500');
    expect(cells(west)).toContain('–');
    expect(cells(west)).toContain('1');
  });

  it('shows a warning icon with tooltip text for duplicate colours', async () => {
    const f = await setup();
    const [north, , none] = rows(f);
    const icon = north.querySelector('.duplicate');
    expect(icon).not.toBeNull();
    expect(icon!.getAttribute('aria-label')).toBe('Another bank uses this colour');
    expect(none.querySelector('.duplicate')).toBeNull();
  });

  it('swatch opens the dialog; a quick choice then Save sends PATCH {base_update, color}', async () => {
    const f = await setup();
    rows(f)[0].querySelector<HTMLButtonElement>('button[aria-label="Change colour of Northbank"]')!.click();
    await settle(f);
    const dialog = document.querySelector('mat-dialog-container')!;
    dialog.querySelectorAll<HTMLButtonElement>('button.swatch')[3].click();
    await settle(f);
    dialog.querySelector<HTMLButtonElement>('button.save')!.click();
    const req = http.expectOne(`/api/books/abc/banks/${UID}`);
    expect(req.request.method).toBe('PATCH');
    expect(req.request.body).toEqual({ base_update: 2, color: BANK_PALETTE[3] });
    req.flush({ seq: 3 }, { status: 201, statusText: 'Created' });
    await vi.waitFor(() => expect(afterSave).toHaveBeenCalledWith('abc'));
  });

  it('shows 422 detail in the dialog', async () => {
    const f = await setup();
    rows(f)[0].querySelector<HTMLButtonElement>('button.swatch-button')!.click();
    await settle(f);
    const dialog = document.querySelector('mat-dialog-container')!;
    dialog.querySelectorAll<HTMLButtonElement>('button.swatch')[1].click();
    await settle(f);
    dialog.querySelector<HTMLButtonElement>('button.save')!.click();
    http
      .expectOne(`/api/books/abc/banks/${UID}`)
      .flush({ detail: [{ loc: ['body', 'color'], msg: 'Colour must look like #1a2b3c.' }] },
        { status: 422, statusText: 'Unprocessable' });
    await settle(f);
    expect(dialog.querySelector('[role=alert]')?.textContent).toContain('Colour must look like #1a2b3c.');
    expect(afterSave).not.toHaveBeenCalled();
  });

  it('inline rename sends PATCH {base_update, name} on Enter, nothing on Escape', async () => {
    const f = await setup();
    const rename = () => rows(f)[0].querySelector<HTMLButtonElement>('button.rename')!;
    rename().click();
    await settle(f);
    let input = rows(f)[0].querySelector<HTMLInputElement>('input.rename-input')!;
    input.value = 'Other';
    input.dispatchEvent(new Event('input'));
    input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    await settle(f);
    http.expectNone(`/api/books/abc/banks/${UID}`);
    expect(rows(f)[0].querySelector('input.rename-input')).toBeNull();

    rename().click();
    await settle(f);
    input = rows(f)[0].querySelector<HTMLInputElement>('input.rename-input')!;
    input.value = ' North Bank ';
    input.dispatchEvent(new Event('input'));
    input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' }));
    const req = http.expectOne(`/api/books/abc/banks/${UID}`);
    expect(req.request.body).toEqual({ base_update: 2, name: 'North Bank' });
    req.flush({ seq: 3 }, { status: 201, statusText: 'Created' });
    await vi.waitFor(() => expect(afterSave).toHaveBeenCalledWith('abc'));
  });

  it('is read-only on a past version', async () => {
    books.book.set({ ...BOOK, latest_update: 5 });
    const f = await setup();
    expect(el(f).querySelector('button')).toBeNull();
    expect(el(f).querySelector('.swatch-dot')).not.toBeNull();
  });

  it('a bank called Holdings can be renamed like any other', async () => {
    const holdings = { ...TABLE.rows[0], bank_uid: '33333333-3333-3333-3333-333333333333', name: 'Holdings' };
    const fixture = TestBed.createComponent(BanksCardComponent);
    TestBed.tick();
    http.expectOne('/api/books/abc/versions/2/banks').flush({ rows: [holdings] });
    await settle(fixture);
    expect(rows(fixture)[0].querySelector('button.rename')).not.toBeNull();
  });

  it('No bank row has no swatch button', async () => {
    const f = await setup();
    const none = rows(f)[2];
    expect(none.querySelector('button')).toBeNull();
    expect(none.querySelector('.swatch-dot')).not.toBeNull();
  });
});
