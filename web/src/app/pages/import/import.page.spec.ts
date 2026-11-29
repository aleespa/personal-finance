import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { MAT_DATE_LOCALE } from '@angular/material/core';
import { MatDialog } from '@angular/material/dialog';
import { MatSnackBar } from '@angular/material/snack-bar';
import { ActivatedRoute, Router, convertToParamMap, provideRouter } from '@angular/router';
import { of } from 'rxjs';

import { BookService } from '../../core/book.service';
import {
  AccountImportPreview,
  ImportPreview,
  ImportersList,
  STALE_MESSAGE,
} from '../../core/models';
import { ImportPage } from './import.page';

const LIST: ImportersList = {
  base_update: 4,
  importers: [
    { importer_uid: 'i1', name: 'Northbank CSV', source: '', account_uid: 'u1', routes: null },
  ],
};

const INFO = { seq: 5, kind: 'import', summary: 'Imported 1 entry', created_at: '', as_of: '', undone: false };

function account(extra: Partial<AccountImportPreview> = {}): AccountImportPreview {
  return {
    account_uid: 'u1',
    account_id: 'Current A',
    rows: [
      {
        date: '2026-01-02',
        description: 'Coffee',
        amount: -3.5,
        balance: 96.5,
        external_id: null,
        trade: null,
      },
    ],
    row_count: 1,
    replaced: 2,
    overlap_message: null,
    opening_balance: 100,
    needs_opening_balance: false,
    closing_balance: 96.5,
    next_entry_balance: 90,
    ...extra,
  };
}

function preview(extra: Partial<ImportPreview> = {}): ImportPreview {
  return {
    start: '2026-01-01',
    end: '2026-01-31',
    accounts: [account()],
    missing_tickers: [],
    errors: [],
    overlaps: false,
    ...extra,
  };
}

describe('ImportPage', () => {
  let http: HttpTestingController;
  const afterSave = vi.fn(() => of(undefined));
  const snack = vi.fn();
  const navigate = vi.fn(() => Promise.resolve(true));

  beforeEach(() => {
    afterSave.mockClear();
    snack.mockClear();
    navigate.mockClear();
    TestBed.configureTestingModule({
      imports: [ImportPage],
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        provideRouter([]),
        { provide: MAT_DATE_LOCALE, useValue: 'en-GB' },
        { provide: BookService, useValue: { afterSave } },
        { provide: MatSnackBar, useValue: { open: snack } },
        {
          provide: ActivatedRoute,
          useValue: { snapshot: { paramMap: convertToParamMap({ bookId: 'a' }), parent: null } },
        },
      ],
    });
    TestBed.inject(Router).navigate = navigate as never;
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  type F = { nativeElement: unknown; detectChanges(): void; whenStable(): Promise<unknown> };
  const el = (f: F) => f.nativeElement as HTMLElement;
  const q = <T extends HTMLElement>(f: F, sel: string) => el(f).querySelector(sel) as T;

  async function settle(f: F) {
    f.detectChanges();
    await f.whenStable();
    f.detectChanges();
  }

  async function setup() {
    const fixture = TestBed.createComponent(ImportPage);
    fixture.detectChanges();
    http.expectOne('/api/books/a/importers').flush(LIST);
    await settle(fixture);
    return fixture;
  }

  async function pickImporter(f: F) {
    q<HTMLElement>(f, 'mat-select.importer .mat-mdc-select-trigger').click();
    await settle(f);
    (document.querySelector('mat-option') as HTMLElement).click();
    await settle(f);
  }

  function drop(f: F, files: File[] | undefined, type = 'drop') {
    const event = new Event(type, { bubbles: true, cancelable: true });
    Object.defineProperty(event, 'dataTransfer', { value: files ? { files } : null });
    q(f, '.drop-zone').dispatchEvent(event);
    return event;
  }

  async function choose(f: F, result: ImportPreview) {
    await pickImporter(f);
    const input = q<HTMLInputElement>(f, 'input.file');
    Object.defineProperty(input, 'files', {
      value: [new File(['a,b'], 'x.csv')],
      configurable: true,
    });
    input.dispatchEvent(new Event('change'));
    await settle(f);
    const req = http.expectOne('/api/books/a/imports/preview');
    const body = req.request.body as FormData;
    expect(body.get('importer_uid')).toBe('i1');
    expect(body.get('base_update')).toBe('4');
    expect((body.get('file') as File).name).toBe('x.csv');
    req.flush(result);
    await settle(f);
  }

  async function typeInto(f: F, sel: string, value: string) {
    const input = q<HTMLInputElement>(f, sel);
    input.value = value;
    input.dispatchEvent(new Event('input'));
    input.dispatchEvent(new Event('change'));
    await new Promise((r) => setTimeout(r, 450));
  }

  it('previews when an importer and a file are chosen, and fills the range', async () => {
    const fixture = await setup();
    await choose(fixture, preview());
    expect(q<HTMLInputElement>(fixture, 'input.start').value).toBe('01/01/2026');
    expect(q<HTMLInputElement>(fixture, 'input.end').value).toBe('31/01/2026');
  });

  it('previews again when the range changes', async () => {
    const fixture = await setup();
    await choose(fixture, preview());
    await typeInto(fixture, 'input.start', '05/01/2026');
    const req = http.expectOne('/api/books/a/imports/preview');
    expect((req.request.body as FormData).get('start')).toBe('2026-01-05');
    expect((req.request.body as FormData).get('end')).toBe('2026-01-31');
    req.flush(preview({ start: '2026-01-05' }));
    await settle(fixture);
  });

  it('shows each account section', async () => {
    const fixture = await setup();
    await choose(
      fixture,
      preview({ accounts: [account({ overlap_message: 'Replaces 2 entries.' })], overlaps: true }),
    );
    const text = q(fixture, 'section.account').textContent ?? '';
    expect(text).toContain('Current A');
    expect(text).toContain('Rows');
    expect(text).toContain('Replaced');
    expect(text).toContain('Replaces 2 entries.');
    expect(text).toContain('100.00');
    expect(text).toContain('96.50');
    expect(text).toContain('90.00');
    expect(text).toContain('02/01/2026');
    expect(text).toContain('-3.50');
  });

  it('asks for a missing opening balance and previews again with it', async () => {
    const fixture = await setup();
    await choose(
      fixture,
      preview({ accounts: [account({ opening_balance: null, needs_opening_balance: true })] }),
    );
    expect(q<HTMLButtonElement>(fixture, 'button.confirm').disabled).toBe(true);
    await typeInto(fixture, 'input.opening', '50');
    const req = http.expectOne('/api/books/a/imports/preview');
    expect(JSON.parse((req.request.body as FormData).get('opening_balances') as string)).toEqual({
      u1: 50,
    });
    req.flush(preview());
    await settle(fixture);
  });

  it('shows fields for missing tickers and sends them', async () => {
    const fixture = await setup();
    await choose(fixture, preview({ missing_tickers: ['XX0000000001'] }));
    await typeInto(fixture, 'input.ticker', 'FAKE.L');
    const req = http.expectOne('/api/books/a/imports/preview');
    expect(JSON.parse((req.request.body as FormData).get('tickers') as string)).toEqual({
      XX0000000001: 'FAKE.L',
    });
    req.flush(preview());
    await settle(fixture);
  });

  it('keeps Confirm enabled with missing tickers left blank', async () => {
    const fixture = await setup();
    await choose(fixture, preview({ missing_tickers: ['XX0000000001'] }));
    expect(q<HTMLButtonElement>(fixture, 'button.confirm').disabled).toBe(false);
  });

  it('lists errors and disables Confirm', async () => {
    const fixture = await setup();
    await choose(fixture, preview({ errors: ['row(s) 3: bad date'] }));
    expect(q(fixture, '.errors').textContent).toContain('row(s) 3: bad date');
    expect(q<HTMLButtonElement>(fixture, 'button.confirm').disabled).toBe(true);
  });

  it('confirms, reloads the Book, shows the summary and opens History', async () => {
    const fixture = await setup();
    await choose(fixture, preview());
    q<HTMLButtonElement>(fixture, 'button.confirm').click();
    await settle(fixture);
    const req = http.expectOne('/api/books/a/imports');
    expect((req.request.body as FormData).get('confirm')).toBe('false');
    req.flush(INFO);
    await settle(fixture);
    expect(afterSave).toHaveBeenCalledWith('a');
    expect(snack).toHaveBeenCalledWith('Imported 1 entry', 'Dismiss', expect.anything());
    expect(navigate).toHaveBeenCalledWith(['/books', 'a', 'history']);
  });

  it('asks before confirming over overlaps and then sends confirm=true', async () => {
    const fixture = await setup();
    await choose(
      fixture,
      preview({ accounts: [account({ overlap_message: 'Replaces 2 entries.' })], overlaps: true }),
    );
    const spy = vi
      .spyOn(TestBed.inject(MatDialog), 'open')
      .mockReturnValue({ afterClosed: () => of(true) } as never);
    q<HTMLButtonElement>(fixture, 'button.confirm').click();
    await settle(fixture);
    expect(JSON.stringify(spy.mock.calls[0][1])).toContain('Replaces 2 entries.');
    const req = http.expectOne('/api/books/a/imports');
    expect((req.request.body as FormData).get('confirm')).toBe('true');
    req.flush(INFO);
    await settle(fixture);
  });

  it('offers a reload when the Book changed since the preview', async () => {
    const fixture = await setup();
    await choose(fixture, preview());
    q<HTMLButtonElement>(fixture, 'button.confirm').click();
    await settle(fixture);
    http
      .expectOne('/api/books/a/imports')
      .flush({ detail: STALE_MESSAGE }, { status: 409, statusText: 'Conflict' });
    await settle(fixture);
    expect(q(fixture, '.error').textContent).toContain('This Book changed since the preview.');
    q<HTMLButtonElement>(fixture, 'button.reload').click();
    await settle(fixture);
    http.expectOne('/api/books/a/importers').flush({ ...LIST, base_update: 5 });
    await settle(fixture);
    const req = http.expectOne('/api/books/a/imports/preview');
    expect((req.request.body as FormData).get('base_update')).toBe('5');
    req.flush(preview());
    await settle(fixture);
  });

  it('shows 422 messages from confirm', async () => {
    const fixture = await setup();
    await choose(fixture, preview());
    q<HTMLButtonElement>(fixture, 'button.confirm').click();
    await settle(fixture);
    http
      .expectOne('/api/books/a/imports')
      .flush(
        { detail: [{ loc: ['body'], msg: 'row(s) 2: bad' }] },
        { status: 422, statusText: 'Unprocessable' },
      );
    await settle(fixture);
    expect(q(fixture, '.errors').textContent).toContain('row(s) 2: bad');
  });

  it('shows trade columns when a row is a trade', async () => {
    const fixture = await setup();
    const trade = { isin: 'XS1', name: 'Fund', type: 'Buy', shares: 2, price: 10.5, amount: 21 };
    const rows = [{ ...account().rows[0], trade }];
    await choose(fixture, preview({ accounts: [account({ rows })] }));
    const text = q(fixture, 'table.rows').textContent ?? '';
    expect(text).toContain('ISIN');
    expect(text).toContain('XS1');
    expect(text).toContain('Buy');
  });

  it('disables Confirm while a changed input waits to be previewed', async () => {
    const fixture = await setup();
    await choose(fixture, preview());
    expect(q<HTMLButtonElement>(fixture, 'button.confirm').disabled).toBe(false);
    q<HTMLInputElement>(fixture, 'input.start').value = '05/01/2026';
    q<HTMLInputElement>(fixture, 'input.start').dispatchEvent(new Event('input'));
    q<HTMLInputElement>(fixture, 'input.start').dispatchEvent(new Event('change'));
    await settle(fixture);
    expect(q<HTMLButtonElement>(fixture, 'button.confirm').disabled).toBe(true);
    await new Promise((r) => setTimeout(r, 450));
    http.expectOne('/api/books/a/imports/preview').flush(preview());
    await settle(fixture);
    expect(q<HTMLButtonElement>(fixture, 'button.confirm').disabled).toBe(false);
  });

  it('importer is a mat-select', async () => {
    const fixture = await setup();
    expect(q(fixture, 'mat-form-field mat-select.importer')).toBeTruthy();
  });

  it('dates are matInput fields with a datepicker toggle', async () => {
    const fixture = await setup();
    await choose(fixture, preview());
    for (const sel of ['input.start', 'input.end']) {
      const input = q<HTMLInputElement>(fixture, sel);
      expect(input.type).toBe('text');
      expect(input.classList).toContain('mat-mdc-input-element');
      expect(input.closest('mat-form-field')?.querySelector('mat-datepicker-toggle')).toBeTruthy();
    }
  });

  it('sends the typed range as ISO dates, reading dd/mm/yyyy day first', async () => {
    const fixture = await setup();
    await choose(fixture, preview());
    await typeInto(fixture, 'input.end', '09/02/2026');
    const req = http.expectOne('/api/books/a/imports/preview');
    expect((req.request.body as FormData).get('end')).toBe('2026-02-09');
    req.flush(preview({ end: '2026-02-09' }));
    await settle(fixture);
  });

  it('labels the empty drop zone for choosing or dropping a file', async () => {
    const fixture = await setup();
    expect(q(fixture, '.drop-zone').getAttribute('aria-label')).toBe(
      'Drop a bank file here or choose one',
    );
  });

  it('stops the browser opening a file dropped outside the zone, only while alive', async () => {
    const fixture = await setup();
    const outside = new Event('drop', { cancelable: true });
    document.dispatchEvent(outside);
    expect(outside.defaultPrevented).toBe(true);
    const over = new Event('dragover', { cancelable: true });
    document.dispatchEvent(over);
    expect(over.defaultPrevented).toBe(true);
    fixture.destroy();
    const after = new Event('drop', { cancelable: true });
    document.dispatchEvent(after);
    expect(after.defaultPrevented).toBe(false);
  });

  it('names an import with no rows "Save empty import"', async () => {
    const fixture = await setup();
    await choose(fixture, preview({ accounts: [account({ row_count: 0, rows: [] })] }));
    expect(q(fixture, 'button.confirm').textContent).toContain('Save empty import');
  });

  it('account preview shows stat tiles', async () => {
    const fixture = await setup();
    await choose(fixture, preview());
    const tiles = Array.from(el(fixture).querySelectorAll('.stat')).map((t) => t.textContent);
    const all = tiles.join('|');
    expect(tiles.length).toBe(5);
    for (const t of ['Rows', 'Replaced', 'Opening balance', 'Closing balance', 'Next entry']) {
      expect(all).toContain(t);
    }
    expect(all).toContain('100.00');
    expect(all).toContain('96.50');
  });

  it('confirm button counts entries', async () => {
    const fixture = await setup();
    await choose(fixture, preview());
    expect(q(fixture, 'button.confirm').textContent).toContain('Import 1 entry');
  });

  describe('drop zone', () => {
    async function ready() {
      const f = await setup();
      await pickImporter(f);
      return f;
    }

    it('accepts a dropped file', async () => {
      const f = await ready();
      const e = drop(f, [new File(['a'], 'd.csv')]);
      expect(e.defaultPrevented).toBe(true);
      await settle(f);
      const req = http.expectOne('/api/books/a/imports/preview');
      expect(((req.request.body as FormData).get('file') as File).name).toBe('d.csv');
      req.flush(preview());
      await settle(f);
    });

    it('takes the first dropped file', async () => {
      const f = await ready();
      drop(f, [new File(['a'], 'one.csv'), new File(['b'], 'two.csv')]);
      await settle(f);
      const req = http.expectOne('/api/books/a/imports/preview');
      expect(((req.request.body as FormData).get('file') as File).name).toBe('one.csv');
      req.flush(preview());
      await settle(f);
    });

    it('ignores drops without files', async () => {
      const f = await ready();
      drop(f, []);
      drop(f, undefined);
      await settle(f);
      http.expectNone('/api/books/a/imports/preview');
    });

    it('highlights while dragging over', async () => {
      const f = await ready();
      const e = drop(f, undefined, 'dragover');
      expect(e.defaultPrevented).toBe(true);
      await settle(f);
      expect(q(f, '.drop-zone').classList).toContain('over');
      drop(f, undefined, 'dragleave');
      await settle(f);
      expect(q(f, '.drop-zone').classList).not.toContain('over');
      drop(f, undefined, 'dragover');
      drop(f, [], 'drop');
      await settle(f);
      expect(q(f, '.drop-zone').classList).not.toContain('over');
    });

    it('opens the file picker on click and on Enter/Space', async () => {
      const f = await ready();
      const click = vi.spyOn(q<HTMLInputElement>(f, 'input.file'), 'click');
      const zone = q(f, '.drop-zone');
      expect(zone.getAttribute('role')).toBe('button');
      expect(zone.getAttribute('tabindex')).toBe('0');
      zone.click();
      zone.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', cancelable: true }));
      zone.dispatchEvent(new KeyboardEvent('keydown', { key: ' ', cancelable: true }));
      expect(click).toHaveBeenCalledTimes(3);
    });

    it('keeps the highlight when the pointer moves onto a child, clears it when leaving', async () => {
      const f = await ready();
      const zone = q(f, '.drop-zone');
      drop(f, undefined, 'dragover');
      const leave = (related: Node | null) => {
        const e = new Event('dragleave', { bubbles: true });
        Object.defineProperty(e, 'relatedTarget', { value: related });
        zone.dispatchEvent(e);
      };
      leave(zone.firstElementChild);
      await settle(f);
      expect(zone.classList).toContain('over');
      leave(document.body);
      await settle(f);
      expect(zone.classList).not.toContain('over');
    });

    it('resets the file input so the same file can be chosen again', async () => {
      const f = await ready();
      const input = q<HTMLInputElement>(f, 'input.file');
      const set = vi.fn();
      Object.defineProperty(input, 'value', { set, get: () => '', configurable: true });
      Object.defineProperty(input, 'files', { value: [new File(['a'], 'a.csv')], configurable: true });
      input.dispatchEvent(new Event('change'));
      expect(set).toHaveBeenCalledWith('');
      await settle(f);
      http.expectOne('/api/books/a/imports/preview').flush(preview());
      await settle(f);
    });

    it('labels the zone with the chosen file', async () => {
      const f = await ready();
      expect(q(f, '.drop-zone').getAttribute('aria-label')).toBe('Drop a bank file here or choose one');
      drop(f, [new File(['a'], 'd.csv')]);
      await settle(f);
      expect(q(f, '.drop-zone').getAttribute('aria-label')).toBe('Change bank file, d.csv chosen');
      http.expectOne('/api/books/a/imports/preview').flush(preview());
      await settle(f);
    });

    it('shows the file name and size', async () => {
      const f = await ready();
      drop(f, [new File(['x'.repeat(1536)], 'data.csv')]);
      await settle(f);
      expect(q(f, '.drop-zone').textContent).toContain('data.csv (1.5 KB)');
      http.expectOne('/api/books/a/imports/preview').flush(preview());
      await settle(f);
    });
  });

  it('renders the preview rows as a mat-table', async () => {
    const fixture = await setup();
    await choose(fixture, preview());
    expect(q(fixture, 'table.rows.mat-mdc-table')).not.toBeNull();
    expect(q(fixture, 'table.rows.data-table')).toBeNull();
  });

  it('flags a typed date that is not a date, keeps the range and blocks Confirm', async () => {
    const fixture = await setup();
    await choose(fixture, preview());
    const input = q<HTMLInputElement>(fixture, 'input.start');
    input.value = 'tomorrow';
    input.dispatchEvent(new Event('input'));
    input.dispatchEvent(new Event('change'));
    await new Promise((r) => setTimeout(r, 450));
    await settle(fixture);
    http.expectNone('/api/books/a/imports/preview');
    expect(q(fixture, 'mat-error').textContent).toContain('Enter a date as dd/mm/yyyy.');
    expect(q<HTMLButtonElement>(fixture, 'button.confirm').disabled).toBe(true);
    input.value = '03/01/2026';
    input.dispatchEvent(new Event('input'));
    input.dispatchEvent(new Event('change'));
    await new Promise((r) => setTimeout(r, 450));
    http.expectOne('/api/books/a/imports/preview').flush(preview({ start: '2026-01-03' }));
    await settle(fixture);
    expect(el(fixture).querySelector('mat-error')).toBeNull();
  });
});
