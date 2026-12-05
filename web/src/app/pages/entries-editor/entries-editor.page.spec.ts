import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { MatDialog } from '@angular/material/dialog';
import {
  ActivatedRoute,
  ActivatedRouteSnapshot,
  RouterStateSnapshot,
  convertToParamMap,
  provideRouter,
} from '@angular/router';
import { Observable, firstValueFrom, of } from 'rxjs';

import { BookService } from '../../core/book.service';
import { AccountEntries, AccountOut, STALE_MESSAGE } from '../../core/models';
import { unsavedChangesGuard } from '../../core/unsaved-changes.guard';
import { toNaiveIso } from '../../shared/dates';
import { EntriesEditorPage } from './entries-editor.page';

const CURRENT: AccountOut = {
  uid: 'u1',
  account_id: 'Bank A',
  bank_uid: 'b-north',
  bank: 'Northbank',
  bank_color: '#2a78d6',
  account_number: null,
  type: 'Current',
  currency: 'GBP',
  closed: false,
  closed_date: null,
};

const ENTRIES: AccountEntries = {
  base_update: 4,
  account: CURRENT,
  entries: [
    {
      id: 1,
      date: '2025-01-01T00:00:00',
      balance: 100,
      description: null,
      change: null,
      trade: null,
    },
    {
      id: 2,
      date: '2025-02-01T00:00:00',
      balance: 150,
      description: 'Pay',
      change: 50,
      trade: null,
    },
    {
      id: 3,
      date: '2025-03-01T00:00:00',
      balance: 120,
      description: null,
      change: -30,
      trade: null,
    },
  ],
  blocks: [
    { start: '2025-01-01', end: '2025-03-01', assumed: false, update: 1, vintage: '2025-03-01' },
  ],
  covered_through: '2025-03-01',
  tickers: {},
};

const BROKER: AccountEntries = {
  base_update: 4,
  account: { ...CURRENT, account_id: 'Broker', type: 'Investment' },
  entries: [
    {
      id: 1,
      date: '2025-01-01T00:00:00',
      balance: 1000,
      description: null,
      change: null,
      trade: null,
    },
    {
      id: 2,
      date: '2025-01-01T00:00:00',
      balance: 800,
      description: null,
      change: -200,
      trade: {
        isin: 'XX0000000001',
        name: 'Fund One',
        type: 'Buy',
        shares: 10,
        price: 20,
        amount: 200,
      },
    },
  ],
  blocks: [
    { start: '2025-01-01', end: '2025-03-01', assumed: false, update: 1, vintage: '2025-03-01' },
  ],
  covered_through: '2025-03-01',
  tickers: { XX0000000001: 'ONE.L' },
};

const URL = '/api/books/a/accounts/u1/entries';

/** The protected API the specs drive, standing in for cell edits in the grid. */
interface Editor {
  hasUnsavedChanges(): boolean;
  update(key: string, field: string, value: unknown): void;
  select(key: string | null): void;
}

describe('EntriesEditorPage', () => {
  let http: HttpTestingController;
  const afterSave = vi.fn(() => of(undefined));

  beforeEach(() => {
    afterSave.mockClear();
    TestBed.configureTestingModule({
      imports: [EntriesEditorPage],
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        provideRouter([]),
        { provide: BookService, useValue: { afterSave } },
        {
          provide: ActivatedRoute,
          useValue: {
            snapshot: {
              paramMap: convertToParamMap({ uid: 'u1' }),
              parent: { paramMap: convertToParamMap({ bookId: 'a' }), parent: null },
            },
          },
        },
      ],
    });
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  async function settle(fixture: ComponentFixture<EntriesEditorPage>) {
    fixture.detectChanges();
    await fixture.whenStable();
    await new Promise((resolve) => setTimeout(resolve, 20)); // AG Grid renders asynchronously
    fixture.detectChanges();
  }

  async function setup(data: AccountEntries = ENTRIES) {
    const fixture = TestBed.createComponent(EntriesEditorPage);
    fixture.detectChanges();
    http.expectOne(URL).flush(data);
    await settle(fixture);
    return {
      fixture,
      editor: fixture.componentInstance as unknown as Editor,
      element: fixture.nativeElement as HTMLElement,
    };
  }

  const setup2 = setup;

  /** Grid rows in display order. */
  function rows(element: HTMLElement): Element[] {
    return Array.from(element.querySelectorAll('.ag-row[row-id]')).sort(
      (a, b) => Number(a.getAttribute('row-index')) - Number(b.getAttribute('row-index')),
    );
  }

  const cell = (row: Element, column: string) => row.querySelector(`[col-id="${column}"]`);
  const headers = (element: HTMLElement) =>
    Array.from(element.querySelectorAll('.ag-header-cell[col-id]')).map((h) =>
      h.getAttribute('col-id'),
    );
  const click = (element: HTMLElement, selector: string) =>
    (element.querySelector(selector) as HTMLButtonElement).click();

  it('shows the entries newest first with the change from the previous one', async () => {
    const { element } = await setup();
    const shown = rows(element);
    expect(shown.map((r) => r.getAttribute('row-id'))).toEqual(['e3', 'e2', 'e1']);
    expect(shown.map((r) => cell(r, 'balance')?.textContent?.trim())).toEqual([
      '£120.00',
      '£150.00',
      '£100.00',
    ]);
    expect(shown.map((r) => cell(r, 'change')?.textContent?.trim())).toEqual([
      '-£30.00',
      '+£50.00',
      '',
    ]);
    expect(headers(element)).toEqual(['date', 'balance', 'change', 'description']);
    expect(element.querySelector('h1')?.textContent).toContain('Bank A');
  });

  it('shows the coverage line, with gaps', async () => {
    const { element } = await setup();
    expect(element.querySelector('.coverage')?.textContent?.trim()).toBe(
      'Covered 01/01/2025 – 01/03/2025, 1 block',
    );
    const gappy = await setup2({
      ...ENTRIES,
      blocks: [
        { start: '2025-01-01', end: '2025-01-31', assumed: false, update: 1, vintage: null },
        { start: '2025-02-01', end: '2025-02-10', assumed: false, update: 2, vintage: null },
        { start: '2025-03-01', end: '2025-03-05', assumed: true, update: null, vintage: null },
      ],
      covered_through: '2025-03-05',
    });
    expect(gappy.element.querySelector('.coverage')?.textContent?.trim()).toBe(
      'Covered 01/01/2025 – 05/03/2025, 3 blocks, 1 gap',
    );
  });

  it('shows Covered from only when there are no blocks', async () => {
    const { element } = await setup();
    expect(element.querySelector('input[name="covered_to"]')).not.toBeNull();
    expect(element.querySelector('input[name="covered_from"]')).toBeNull();
    const none = await setup2({ ...ENTRIES, entries: [], blocks: [], covered_through: null });
    expect(none.element.querySelector('.coverage')?.textContent?.trim()).toBe('Not covered yet');
    expect(none.element.querySelector('input[name="covered_from"]')).not.toBeNull();
  });

  it('keeps partly typed coverage text instead of snapping back', async () => {
    const { fixture, element } = await setup();
    const input = element.querySelector('input[name="covered_to"]') as HTMLInputElement;
    input.value = '30/04/2025';
    input.dispatchEvent(new Event('input'));
    input.dispatchEvent(new Event('change'));
    await settle(fixture);
    input.value = '30/0';
    input.dispatchEvent(new Event('input'));
    await settle(fixture);
    await fixture.whenStable();
    expect(input.value).toBe('30/0');
  });

  it('sends covered_to as a date-only value and counts it as a change', async () => {
    const { fixture, editor, element } = await setup();
    expect(editor.hasUnsavedChanges()).toBe(false);
    const input = element.querySelector('input[name="covered_to"]') as HTMLInputElement;
    input.value = '30/04/2025';
    input.dispatchEvent(new Event('input'));
    input.dispatchEvent(new Event('change'));
    await settle(fixture);
    expect(editor.hasUnsavedChanges()).toBe(true);
    click(element, 'button.save');
    const request = http.expectOne(URL);
    expect(request.request.body.covered_to).toBe('2025-04-30');
    expect(request.request.body.covered_from).toBeUndefined();
    request.flush({ seq: 5 });
    await vi.waitFor(() => expect(afterSave).toHaveBeenCalledWith('a'));
    await vi.waitFor(() => http.expectOne(URL).flush(ENTRIES));
  });

  it('uses Material fields for the coverage dates, amount and tickers', async () => {
    const none = await setup2({ ...ENTRIES, entries: [], blocks: [], covered_through: null });
    for (const name of ['covered_from', 'covered_to']) {
      const input = none.element.querySelector(`input[name="${name}"]`) as HTMLInputElement;
      expect(input.classList).toContain('mat-mdc-input-element');
      expect(input.closest('mat-form-field')?.querySelector('mat-datepicker-toggle')).toBeTruthy();
    }
    const broker = await setup(BROKER);
    broker.editor.select('e1');
    await settle(broker.fixture);
    const amount = broker.element.querySelector('input.amount') as HTMLInputElement;
    expect(amount.closest('mat-form-field')).toBeTruthy();
  });

  it('sends covered_from as a date-only value', async () => {
    const none = await setup2({ ...ENTRIES, entries: [], blocks: [], covered_through: null });
    const input = none.element.querySelector('input[name="covered_from"]') as HTMLInputElement;
    input.value = '02/01/2025';
    input.dispatchEvent(new Event('input'));
    input.dispatchEvent(new Event('change'));
    await settle(none.fixture);
    expect(none.editor.hasUnsavedChanges()).toBe(true);
  });

  it('shows a covered_to 422 under the input', async () => {
    const { fixture, element } = await setup();
    const input = element.querySelector('input[name="covered_to"]') as HTMLInputElement;
    input.value = '01/01/2025';
    input.dispatchEvent(new Event('input'));
    input.dispatchEvent(new Event('change'));
    await settle(fixture);
    click(element, 'button.save');
    http.expectOne(URL).flush(
      {
        detail: [
          {
            loc: ['body', 'covered_to'],
            msg: "Covered to can't be before the latest entry (01/03/2025).",
          },
        ],
      },
      { status: 422, statusText: 'Unprocessable' },
    );
    await settle(fixture);
    expect(element.querySelector('.covered-to-error')?.textContent).toContain(
      "Covered to can't be before the latest entry",
    );
  });

  it('shows trade columns on investment accounts', async () => {
    const http2 = await setup(BROKER);
    expect(headers(http2.element)).toEqual([
      'date',
      'balance',
      'change',
      'description',
      'type',
      'isin',
      'name',
      'shares',
      'price',
      'amount',
    ]);
    expect(cell(rows(http2.element)[0], 'type')?.textContent?.trim()).toBe('Buy');
  });

  it('shows trade columns on other accounts that have trades', async () => {
    const { element } = await setup({ ...BROKER, account: { ...BROKER.account, type: 'Current' } });
    expect(headers(element)).toContain('isin');
    expect(cell(rows(element)[0], 'isin')?.textContent?.trim()).toBe('XX0000000001');
  });

  it('recomputes the change column and highlights edited rows', async () => {
    const { fixture, editor, element } = await setup();
    editor.update('e2', 'balance', 160);
    await settle(fixture);
    const shown = rows(element);
    expect(shown.map((r) => cell(r, 'change')?.textContent?.trim())).toEqual([
      '-£40.00',
      '+£60.00',
      '',
    ]);
    expect(shown.map((r) => r.classList.contains('edited'))).toEqual([false, true, false]);
    expect(editor.hasUnsavedChanges()).toBe(true);
  });

  it('counts only the redated row when a date edit repositions it', async () => {
    const { fixture, editor, element } = await setup();
    editor.update('e1', 'date', '2025-03-05');
    await settle(fixture);
    const shown = rows(element);
    expect(shown.map((r) => r.getAttribute('row-id'))).toEqual(['e1', 'e3', 'e2']);
    expect(shown.map((r) => r.classList.contains('edited'))).toEqual([true, false, false]);
    expect(element.querySelector('.summary')?.textContent).toContain('Unsaved: 1 changed');
  });

  it('counts both rows of a same-date swap', async () => {
    const { fixture, editor, element } = await setup(BROKER);
    editor.select('e2');
    await settle(fixture);
    click(element, 'button.down');
    await settle(fixture);
    expect(rows(element).map((r) => r.classList.contains('edited'))).toEqual([true, true]);
    expect(element.querySelector('.summary')?.textContent).toContain('Unsaved: 2 changed');
  });

  it('keeps the stored time, and restores it when the original day is typed back', async () => {
    const timed: AccountEntries = {
      ...ENTRIES,
      entries: ENTRIES.entries.map((e) => (e.id === 2 ? { ...e, date: '2025-02-01T09:30:00' } : e)),
    };
    const { fixture, editor, element } = await setup(timed);
    editor.update('e2', 'date', '2025-02-10');
    await settle(fixture);
    expect(editor.hasUnsavedChanges()).toBe(true);
    editor.update('e2', 'date', '2025-02-01');
    await settle(fixture);
    expect(editor.hasUnsavedChanges()).toBe(false);
    expect(rows(element).map((r) => r.getAttribute('row-id'))).toEqual(['e3', 'e2', 'e1']);
    expect(rows(element)[1].classList).not.toContain('edited');

    editor.update('e2', 'description', 'Salary');
    await settle(fixture);
    click(element, 'button.save');
    const request = http.expectOne(URL);
    expect(request.request.body.entries[1]).toEqual({
      id: 2,
      date: '2025-02-01T09:30:00',
      balance: 150,
      description: 'Salary',
      trade: null,
    });
    request.flush({ seq: 5 });
    await vi.waitFor(() => http.expectOne(URL).flush(timed));
  });

  it('adds a row and saves the whole list oldest first', async () => {
    const { fixture, editor, element } = await setup();
    expect(editor.hasUnsavedChanges()).toBe(false);
    click(element, 'button.add');
    await settle(fixture);
    expect(editor.hasUnsavedChanges()).toBe(true);
    expect(rows(element)[0].classList).toContain('edited');

    click(element, 'button.save');
    const request = http.expectOne(URL);
    expect(request.request.method).toBe('PUT');
    const now = new Date();
    const today = toNaiveIso(new Date(now.getFullYear(), now.getMonth(), now.getDate()));
    expect(request.request.body).toEqual({
      base_update: 4,
      entries: [
        { id: 1, date: '2025-01-01T00:00:00', balance: 100, description: null, trade: null },
        { id: 2, date: '2025-02-01T00:00:00', balance: 150, description: 'Pay', trade: null },
        { id: 3, date: '2025-03-01T00:00:00', balance: 120, description: null, trade: null },
        { date: today, balance: 120, description: null, trade: null },
      ],
      new_tickers: {},
    });
    request.flush({ seq: 5 });
    await vi.waitFor(() => expect(afterSave).toHaveBeenCalledWith('a'));
    await vi.waitFor(() => http.expectOne(URL).flush(ENTRIES));
    await settle(fixture);
    expect(editor.hasUnsavedChanges()).toBe(false);
    await vi.waitFor(() => expect(rows(element)).toHaveLength(3)); // the removed row fades out
  });

  it('marks the cell a 422 names, mapping the sent index back to the row', async () => {
    const { fixture, element } = await setup();
    click(element, 'button.add');
    await settle(fixture);
    click(element, 'button.save');
    http.expectOne(URL).flush(
      {
        detail: [
          { loc: ['body', 'entries', 2, 'date'], msg: 'Dates must not go backwards.' },
          { loc: ['body'], msg: 'Something about the whole save.' },
        ],
      },
      { status: 422, statusText: 'Unprocessable' },
    );
    await settle(fixture);
    const shown = rows(element);
    // Sent oldest first, index 2 is id 3: shown second, below the new row.
    expect(shown[1].getAttribute('row-id')).toBe('e3');
    expect(cell(shown[1], 'date')?.classList).toContain('cell-error');
    expect(cell(shown[0], 'date')?.classList).not.toContain('cell-error');
    const errors = element.querySelector('.errors')?.textContent;
    expect(errors).toContain('1 Mar 2025, Date: Dates must not go backwards.');
    expect(element.querySelector('.form-error')?.textContent).toContain(
      'Something about the whole save.',
    );
  });

  it('shows a trade error on the buy/sell cell', async () => {
    const { fixture, editor, element } = await setup(BROKER);
    editor.update('e2', 'shares', 12);
    await settle(fixture);
    click(element, 'button.save');
    http.expectOne(URL).flush(
      {
        detail: [
          { loc: ['body', 'entries', 1, 'trade', 'type'], msg: 'Type must be Buy or Sell.' },
        ],
      },
      { status: 422, statusText: 'Unprocessable' },
    );
    await settle(fixture);
    expect(cell(rows(element)[0], 'type')?.classList).toContain('cell-error');
    expect(element.querySelector('.errors')?.textContent).toContain(
      'Buy/sell: Type must be Buy or Sell.',
    );
  });

  it('shows the stale conflict with Reload', async () => {
    const { fixture, editor, element } = await setup();
    editor.update('e1', 'description', 'Opening');
    await settle(fixture);
    click(element, 'button.save');
    http.expectOne(URL).flush({ detail: STALE_MESSAGE }, { status: 409, statusText: 'Conflict' });
    await settle(fixture);
    expect(element.querySelector('.form-error')?.textContent).toContain(STALE_MESSAGE);
    const open = vi.fn().mockReturnValue({ afterClosed: () => of(true) });
    TestBed.inject(MatDialog).open = open;
    click(element, 'button.reload');
    expect(open.mock.calls[0][1].data.title).toBe('Reload and lose your edits?');
    await vi.waitFor(() => expect(afterSave).toHaveBeenCalledWith('a'));
    await vi.waitFor(() => http.expectOne(URL).flush(ENTRIES));
    await settle(fixture);
    expect(editor.hasUnsavedChanges()).toBe(false);
  });

  it('keeps the edits when a stale Reload is cancelled', async () => {
    const { fixture, editor, element } = await setup();
    editor.update('e1', 'description', 'Opening');
    await settle(fixture);
    click(element, 'button.save');
    http.expectOne(URL).flush({ detail: STALE_MESSAGE }, { status: 409, statusText: 'Conflict' });
    await settle(fixture);
    const open = vi.fn().mockReturnValue({ afterClosed: () => of(undefined) });
    TestBed.inject(MatDialog).open = open;
    click(element, 'button.reload');
    expect(open).toHaveBeenCalled();
    expect(afterSave).not.toHaveBeenCalled();
    expect(editor.hasUnsavedChanges()).toBe(true);
  });

  it('cancel drops the edits by reloading', async () => {
    const { fixture, editor, element } = await setup();
    editor.update('e1', 'balance', 1);
    await settle(fixture);
    click(element, 'button.cancel');
    http.expectOne(URL).flush(ENTRIES);
    await settle(fixture);
    expect(editor.hasUnsavedChanges()).toBe(false);
  });

  it('asks before leaving with edits, and staying keeps them', async () => {
    const { fixture, editor, element } = await setup();
    editor.update('e1', 'description', 'Typed');
    await settle(fixture);

    const open = vi.fn().mockReturnValue({ afterClosed: () => of(undefined) });
    const leave = TestBed.runInInjectionContext(() => {
      TestBed.inject(MatDialog).open = open;
      return unsavedChangesGuard(
        fixture.componentInstance,
        {} as ActivatedRouteSnapshot,
        {} as RouterStateSnapshot,
        {} as RouterStateSnapshot,
      );
    });
    expect(await firstValueFrom(leave as Observable<boolean>)).toBe(false);
    expect(open).toHaveBeenCalled();
    expect(editor.hasUnsavedChanges()).toBe(true);
    expect(cell(rows(element)[2], 'description')?.textContent?.trim()).toBe('Typed');

    const event = new Event('beforeunload', { cancelable: true });
    window.dispatchEvent(event);
    expect(event.defaultPrevented).toBe(true);

    fixture.destroy();
    const after = new Event('beforeunload', { cancelable: true });
    window.dispatchEvent(after);
    expect(after.defaultPrevented).toBe(false);
  });

  it('moves rows only among entries of the same date', async () => {
    const { fixture, editor, element } = await setup(BROKER);
    editor.select('e2');
    await settle(fixture);
    expect((element.querySelector('button.up') as HTMLButtonElement).disabled).toBe(true);
    click(element, 'button.down');
    await settle(fixture);
    expect(rows(element).map((r) => r.getAttribute('row-id'))).toEqual(['e1', 'e2']);
    expect(editor.hasUnsavedChanges()).toBe(true);
    expect((element.querySelector('button.down') as HTMLButtonElement).disabled).toBe(true);

    const {
      fixture: other,
      editor: plain,
      element: el,
    } = await (async () => {
      fixture.destroy();
      return setup();
    })();
    plain.select('e2');
    await settle(other);
    expect((el.querySelector('button.up') as HTMLButtonElement).disabled).toBe(true);
    expect((el.querySelector('button.down') as HTMLButtonElement).disabled).toBe(true);
  });

  it('fills the balance from an amount, and from a trade', async () => {
    const { fixture, editor, element } = await setup(BROKER);
    editor.select('e1');
    await settle(fixture);
    const amount = element.querySelector('input.amount') as HTMLInputElement;
    amount.value = '-25';
    amount.dispatchEvent(new Event('input'));
    await settle(fixture);
    click(element, 'button.from-amount');
    await settle(fixture);
    // The oldest row has no previous balance.
    expect(cell(rows(element)[1], 'balance')?.textContent?.trim()).toBe('-£25.00');

    editor.update('e1', 'balance', 1000);
    editor.update('e2', 'type', 'Sell');
    editor.select('e2');
    await settle(fixture);
    click(element, 'button.from-amount');
    await settle(fixture);
    expect(cell(rows(element)[0], 'balance')?.textContent?.trim()).toBe('£1,200.00');
  });

  it('asks for the ticker of a new ISIN and sends it', async () => {
    const { fixture, editor, element } = await setup(BROKER);
    click(element, 'button.add');
    await settle(fixture);
    const key = rows(element)[0].getAttribute('row-id')!;
    editor.update(key, 'type', 'Buy');
    editor.update(key, 'isin', 'XX0000000002');
    editor.update(key, 'name', 'Fund Two');
    editor.update(key, 'shares', 5);
    editor.update(key, 'price', 10);
    editor.update(key, 'amount', 50);
    await settle(fixture);

    const ticker = element.querySelector('input.ticker') as HTMLInputElement;
    expect(ticker).not.toBeNull();
    expect(element.querySelector('.tickers')?.textContent).toContain('XX0000000002');
    expect(element.querySelector('.tickers')?.textContent).toContain(
      'No ticker: prices will fall back to the cost basis.',
    );
    ticker.value = 'TWO.L';
    ticker.dispatchEvent(new Event('input'));
    await settle(fixture);
    expect(element.querySelector('.tickers')?.textContent).not.toContain('No ticker');

    click(element, 'button.save');
    const request = http.expectOne(URL);
    expect(request.request.body.new_tickers).toEqual({ XX0000000002: 'TWO.L' });
    expect(request.request.body.entries.at(-1).trade).toEqual({
      isin: 'XX0000000002',
      name: 'Fund Two',
      type: 'Buy',
      shares: 5,
      price: 10,
      amount: 50,
    });
    request.flush({ seq: 5 });
    await vi.waitFor(() => http.expectOne(URL).flush(BROKER));
  });

  it('counts a typed ticker as unsaved and saves it alone through the tickers endpoint', async () => {
    const { fixture, editor, element } = await setup({ ...BROKER, tickers: {} });
    const ticker = element.querySelector('input.ticker') as HTMLInputElement;
    expect(ticker.name).toBe('XX0000000001');
    expect((element.querySelector('button.save') as HTMLButtonElement).disabled).toBe(true);
    ticker.value = ' ONE.L ';
    ticker.dispatchEvent(new Event('input'));
    await settle(fixture);
    expect(editor.hasUnsavedChanges()).toBe(true);
    expect(element.querySelector('.summary')?.textContent).toContain('Unsaved: 1 ticker');

    click(element, 'button.save');
    const request = http.expectOne('/api/books/a/tickers');
    expect(request.request.method).toBe('PUT');
    expect(request.request.body).toEqual({ base_update: 4, tickers: { XX0000000001: 'ONE.L' } });
    request.flush({ seq: 5 });
    await vi.waitFor(() => expect(afterSave).toHaveBeenCalledWith('a'));
    await vi.waitFor(() => http.expectOne(URL).flush(BROKER));
    await settle(fixture);
    expect(editor.hasUnsavedChanges()).toBe(false);
  });

  it('flags an unreadable Covered to date and blocks Save', async () => {
    const { fixture, editor, element } = await setup();
    const input = element.querySelector('input[name="covered_to"]') as HTMLInputElement;
    input.value = '99/99/2025';
    input.dispatchEvent(new Event('input'));
    input.dispatchEvent(new Event('change'));
    await settle(fixture);
    expect(element.querySelector('mat-error')?.textContent).toContain(
      'Enter a date as dd/mm/yyyy.',
    );
    expect((element.querySelector('button.save') as HTMLButtonElement).disabled).toBe(true);
    expect(editor.hasUnsavedChanges()).toBe(false);
  });
});
