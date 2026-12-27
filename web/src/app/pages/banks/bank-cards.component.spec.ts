import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { of } from 'rxjs';

import { BookService } from '../../core/book.service';
import { BanksTable, BookInfo, VersionMeta } from '../../core/models';
import { ThemeService } from '../../core/theme.service';
import { BANK_PALETTE, themedColor } from '../../shared/chart-theme';
import { BankCardsComponent } from './bank-cards.component';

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
  exchange_rates: { rates: [], warnings: [] },
};
const UID = '11111111-1111-1111-1111-111111111111';
const TABLE: BanksTable = {
  rows: [
    {
      bank_uid: UID, name: 'Northbank', color: '#2a78d6', editable: true, accounts: 3, closed_accounts: 1,
      balance: 1234.4, delta_1y: 200, first_entry: '2024-01-05', transactions: 1500, duplicate_color: true,
      share: 0.992,
      account_list: [
        { id: 'North Current', balance: 1234.4, closed: false },
        { id: 'North Saver', balance: 0, closed: true },
        { id: 'North Spare', balance: null, closed: false },
      ],
    },
    {
      bank_uid: '22222222-2222-2222-2222-222222222222', name: 'Westgate Bank', color: '#2a78d6', editable: true,
      accounts: 1, closed_accounts: 0, balance: -20, delta_1y: null, first_entry: '2025-03-01', transactions: 1,
      duplicate_color: true, share: null,
      account_list: [{ id: 'West Card', balance: -20, closed: false }],
    },
    {
      bank_uid: null, name: 'No bank', color: '#898781', editable: false, accounts: 1, closed_accounts: 0,
      balance: 10, delta_1y: -5, first_entry: '2024-01-01', transactions: 1, duplicate_color: false,
      share: 0.008, account_list: [{ id: 'Cash', balance: 10, closed: false }],
    },
  ],
};

describe('BankCardsComponent', () => {
  let http: HttpTestingController;
  let books: BookService;
  const afterSave = vi.fn(() => of(undefined));

  beforeEach(() => {
    afterSave.mockClear();
    TestBed.configureTestingModule({
      imports: [BankCardsComponent],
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

  async function setup(table: BanksTable = TABLE) {
    const fixture = TestBed.createComponent(BankCardsComponent);
    TestBed.tick();
    http.expectOne('/api/books/abc/versions/2/banks').flush(table);
    await new Promise((resolve) => setTimeout(resolve));
    fixture.detectChanges();
    return fixture;
  }

  const el = (f: { nativeElement: unknown }) => f.nativeElement as HTMLElement;
  const cards = (f: { nativeElement: unknown }) => [...el(f).querySelectorAll('mat-card.bank')];
  const text = (e: Element | null) => e?.textContent?.replace(/\s+/g, ' ').trim() ?? '';
  // Not whenStable: BookService's update list request stays pending in these tests.
  const settle = async (f: { detectChanges(): void }) => {
    await new Promise((resolve) => setTimeout(resolve));
    f.detectChanges();
  };

  it('shows one card per bank, largest balance first and No bank last', async () => {
    const f = await setup({ rows: [TABLE.rows[2], TABLE.rows[1], TABLE.rows[0]] });
    expect(cards(f).map((c) => text(c.querySelector('.name')))).toEqual(['Northbank', 'Westgate Bank', 'No bank']);
  });

  it('puts banks without an active account under Old banks', async () => {
    const old = {
      ...TABLE.rows[1], name: 'Oldbank', bank_uid: '44444444-4444-4444-4444-444444444444', balance: 0,
      accounts: 2, closed_accounts: 2, duplicate_color: false,
      account_list: [{ id: 'Old A', balance: 0, closed: true }, { id: 'Old B', balance: 0, closed: true }],
    };
    const f = await setup({ rows: [...TABLE.rows, old] });
    const names = (selector: string) =>
      [...el(f).querySelectorAll(`${selector} mat-card.bank .name`)].map(text);
    expect(names('.active')).toEqual(['Northbank', 'Westgate Bank', 'No bank']);
    expect(text(el(f).querySelector('.old h2'))).toBe('Old banks');
    expect(names('.old')).toEqual(['Oldbank']);
  });

  it('has no Old banks section when every bank has an active account', async () => {
    const f = await setup();
    expect(el(f).querySelector('.old')).toBeNull();
  });

  it('shows balance, change, share, accounts and count', async () => {
    const f = await setup();
    const north = cards(f)[0];
    expect(text(north.querySelector('.balance'))).toBe('£1,234');
    expect(text(north.querySelector('.delta.up'))).toContain('+£200');
    expect(text(north.querySelector('.share'))).toBe('99% of your total');
    expect(north.querySelector<HTMLElement>('.bar > i')!.style.width).toBe('99.2%');
    const accounts = [...north.querySelectorAll('.accounts li')].map(text);
    expect(accounts).toEqual(['North Current £1,234', 'North Saver (closed) £0', 'North Spare –']);
    expect(north.querySelectorAll('.accounts li.closed').length).toBe(1);
    expect(text(north.querySelector('.count'))).toBe('3 accounts · 1 closed');
  });

  it('marks a negative balance and leaves out its share', async () => {
    const f = await setup();
    const west = cards(f)[1];
    expect(west.querySelector('.balance.negative')).not.toBeNull();
    expect(west.querySelector('.share')).toBeNull();
    expect(text(west.querySelector('.delta'))).toBe('New this year');
    expect(text(west.querySelector('.count'))).toBe('1 account');
  });

  it('draws a black bank colour lighter in dark mode, as the charts do', async () => {
    TestBed.inject(ThemeService).mode.set('dark');
    const black = { ...TABLE.rows[0], color: '#000000', duplicate_color: false };
    const f = await setup({ rows: [black] });
    const strip = cards(f)[0] as HTMLElement;
    expect(strip.style.getPropertyValue('--bank')).not.toBe('#000000');
    expect(strip.style.getPropertyValue('--bank')).toBe(themedColor('#000000', 'dark'));
  });

  it('shows no change without an arrow', async () => {
    const f = await setup({ rows: [{ ...TABLE.rows[0], delta_1y: 0.2 }] });
    const delta = cards(f)[0].querySelector('.delta')!;
    expect(text(delta)).toBe('No change vs a year ago');
    expect(delta.classList).not.toContain('up');
  });

  it('links to the Accounts page', async () => {
    const f = await setup();
    expect(cards(f)[0].querySelector('a.view')!.getAttribute('href')).toBe('/books/abc/accounts');
  });

  it('warns when another bank uses the same colour', async () => {
    const f = await setup();
    expect(text(cards(f)[0].querySelector('.duplicate'))).toContain('Another bank uses this colour');
    expect(cards(f)[2].querySelector('.duplicate')).toBeNull();
  });

  it('the colour dot opens the dialog; a quick choice then Save sends PATCH {base_update, color}', async () => {
    const f = await setup();
    cards(f)[0].querySelector<HTMLButtonElement>('button[aria-label="Change colour of Northbank"]')!.click();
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
    cards(f)[0].querySelector<HTMLButtonElement>('button.swatch-button')!.click();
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

  async function menuItem(f: { detectChanges(): void; nativeElement: unknown }, label: string) {
    cards(f)[0].querySelector<HTMLButtonElement>('button[aria-label="More for Northbank"]')!.click();
    await settle(f);
    const item = [...document.querySelectorAll<HTMLButtonElement>('.mat-mdc-menu-item')].find(
      (b) => text(b) .includes(label),
    )!;
    item.click();
    await settle(f);
  }

  it('the menu opens the colour dialog too', async () => {
    const f = await setup();
    await menuItem(f, 'Change colour');
    expect(document.querySelector('mat-dialog-container')).not.toBeNull();
  });

  it('Rename edits the name in place: PATCH {base_update, name} on Enter, nothing on Escape', async () => {
    const f = await setup();
    await menuItem(f, 'Rename');
    let input = cards(f)[0].querySelector<HTMLInputElement>('input.rename-input')!;
    input.value = 'Other';
    input.dispatchEvent(new Event('input'));
    input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    await settle(f);
    http.expectNone(`/api/books/abc/banks/${UID}`);
    expect(cards(f)[0].querySelector('input.rename-input')).toBeNull();

    await menuItem(f, 'Rename');
    input = cards(f)[0].querySelector<HTMLInputElement>('input.rename-input')!;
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

  it('No bank has no colour button or menu', async () => {
    const f = await setup();
    const none = cards(f)[2];
    expect(none.querySelector('button')).toBeNull();
    expect(none.querySelector('.swatch-dot')).not.toBeNull();
  });
});
