import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { ActivatedRoute, convertToParamMap, provideRouter } from '@angular/router';
import { of } from 'rxjs';

import { Clipboard } from '@angular/cdk/clipboard';
import { MatDialog } from '@angular/material/dialog';
import { BookService } from '../../core/book.service';
import { AccountsList, ImportersList, STALE_MESSAGE, TryResult } from '../../core/models';
import { ImportersPage } from './importers.page';

const ACCOUNTS = {
  base_update: 4,
  accounts: [
    { uid: 'u1', account_id: 'Current A', type: 'Current' },
    { uid: 'u2', account_id: 'Savings B', type: 'Savings' },
    { uid: 'u3', account_id: 'Broker C', type: 'Investment' },
  ],
} as unknown as AccountsList;

const LIST: ImportersList = {
  base_update: 4,
  importers: [
    {
      importer_uid: 'i1',
      name: 'Northbank CSV',
      source: 'def parse(file):\n    pass\n',
      account_uid: 'u1',
      routes: null,
    },
    {
      importer_uid: 'i2',
      name: 'Eastbank export',
      source: 'def parse(file):\n    return 1\n',
      account_uid: null,
      routes: { X1: 'u2' },
    },
  ],
};

describe('ImportersPage', () => {
  let http: HttpTestingController;
  const afterSave = vi.fn(() => of(undefined));

  beforeEach(() => {
    afterSave.mockClear();
    TestBed.configureTestingModule({
      imports: [ImportersPage],
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        provideRouter([]),
        { provide: BookService, useValue: { afterSave } },
        {
          provide: ActivatedRoute,
          useValue: { snapshot: { paramMap: convertToParamMap({ bookId: 'a' }), parent: null } },
        },
      ],
    });
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  async function setup() {
    const fixture = TestBed.createComponent(ImportersPage);
    fixture.detectChanges();
    http.expectOne('/api/books/a/importers').flush(LIST);
    http.expectOne('/api/books/a/accounts').flush(ACCOUNTS);
    await fixture.whenStable();
    fixture.detectChanges();
    return fixture;
  }

  type F = { nativeElement: unknown; detectChanges(): void; whenStable(): Promise<unknown> };
  const el = (f: F) => f.nativeElement as HTMLElement;
  const q = <T extends HTMLElement>(f: F, sel: string) => el(f).querySelector(sel) as T;
  const qa = (f: F, sel: string) => Array.from(el(f).querySelectorAll(sel));

  async function settle(f: F) {
    f.detectChanges();
    await f.whenStable();
    f.detectChanges();
  }

  async function click(f: F, sel: string) {
    q<HTMLButtonElement>(f, sel).click();
    await settle(f);
  }

  function type(input: HTMLInputElement | HTMLTextAreaElement, value: string) {
    input.value = value;
    input.dispatchEvent(new Event('input'));
  }

  /** Opens a mat-select and clicks the option with this text. */
  async function chooseOption(f: F, select: HTMLElement, label: string) {
    select.querySelector<HTMLElement>('.mat-mdc-select-trigger')!.click();
    await settle(f);
    const option = Array.from(document.querySelectorAll<HTMLElement>('mat-option')).find((o) =>
      o.textContent?.includes(label),
    );
    option!.click();
    await settle(f);
  }

  /** Opens an importer from the list; they are sorted by name, so 0 is Eastbank, 1 Northbank. */
  async function pick(f: F, index: number) {
    (qa(f, 'button.edit-importer')[index] as HTMLButtonElement).click();
    await settle(f);
  }

  async function tryWith(fixture: F, result: TryResult) {
    const input = q<HTMLInputElement>(fixture, 'input.file');
    const file = new File(['a,b'], 'x.csv');
    Object.defineProperty(input, 'files', { value: [file], configurable: true });
    input.dispatchEvent(new Event('change'));
    await settle(fixture);
    await click(fixture, 'button.try');
    const req = http.expectOne('/api/books/a/importers/try');
    expect((req.request.body as FormData).get('source')).toContain('def parse');
    req.flush(result);
    await settle(fixture);
  }

  it('lists importers in a table', async () => {
    const fixture = await setup();
    const rows = qa(fixture, 'table.mat-mdc-table tbody tr').map((r) =>
      Array.from(r.querySelectorAll('td')).map((c) => c.textContent?.trim()),
    );
    expect(rows[0].slice(0, 2)).toEqual(['Eastbank export', 'Routing, 1 value']);
    expect(rows[1].slice(0, 2)).toEqual(['Northbank CSV', 'Current A']);
    expect(q(fixture, 'button.edit-importer').getAttribute('aria-label')).toBe('Edit importer');
    expect(q(fixture, 'button.delete-importer').getAttribute('aria-label')).toBe('Delete importer');
  });

  it('edit opens the editor in place of the table, and Back returns', async () => {
    const fixture = await setup();
    await pick(fixture, 1);
    expect(q(fixture, 'table.importers-table')).toBeNull();
    expect(q(fixture, 'button.new')).toBeNull();
    expect(q(fixture, '.editor h2').textContent).toContain('Edit Northbank CSV');
    await click(fixture, 'button.back');
    expect(q(fixture, '.editor')).toBeNull();
    expect(q(fixture, 'table.importers-table')).not.toBeNull();
    expect(q(fixture, 'button.new')).not.toBeNull();
  });

  it('Back asks before discarding unsaved changes', async () => {
    const fixture = await setup();
    await pick(fixture, 1);
    type(q<HTMLInputElement>(fixture, 'input.name'), 'Changed');
    await settle(fixture);
    const open = vi
      .spyOn(TestBed.inject(MatDialog), 'open')
      .mockReturnValue({ afterClosed: () => of(false) } as never);
    await click(fixture, 'button.back');
    expect(open).toHaveBeenCalled();
    expect(q(fixture, '.editor')).not.toBeNull();
    open.mockReturnValue({ afterClosed: () => of(true) } as never);
    await click(fixture, 'button.back');
    expect(q(fixture, '.editor')).toBeNull();
  });

  it('deletes from the table after confirming', async () => {
    const fixture = await setup();
    const open = vi
      .spyOn(TestBed.inject(MatDialog), 'open')
      .mockReturnValue({ afterClosed: () => of(true) } as never);
    await click(fixture, 'button.delete-importer');
    expect(open).toHaveBeenCalled();
    const req = http.expectOne((r) => r.url === '/api/books/a/importers/i2');
    expect(req.request.method).toBe('DELETE');
    req.flush({});
    await fixture.whenStable();
    expect(afterSave).toHaveBeenCalledWith('a');
    http.expectOne('/api/books/a/importers').flush(LIST);
  });

  it('shows an empty state with a New importer button', async () => {
    const fixture = TestBed.createComponent(ImportersPage);
    fixture.detectChanges();
    http.expectOne('/api/books/a/importers').flush({ base_update: 4, importers: [] });
    http.expectOne('/api/books/a/accounts').flush(ACCOUNTS);
    await fixture.whenStable();
    fixture.detectChanges();
    expect(q(fixture, '.empty').textContent).toContain(
      'No importers yet. Create one to turn a bank file into entries.',
    );
    expect(q(fixture, 'table.importers-table')).toBeNull();
    expect(qa(fixture, 'button.new').length).toBe(1);
    expect(qa(fixture, 'header button.new').length).toBe(0);
  });

  it('fills the template for a new importer', async () => {
    const fixture = await setup();
    await click(fixture, 'button.new');
    const source = q<HTMLTextAreaElement>(fixture, 'textarea.source').value;
    expect(source).toContain('def parse(file');
    expect(source).toContain('from pf_import import');
    expect(source).toContain('file.csv()');
  });

  it('shows the columns and rows of a try', async () => {
    const fixture = await setup();
    await pick(fixture, 1);
    await tryWith(fixture, {
      columns: ['Date', 'Amount'],
      rows: [{ Date: '2026-01-02', Amount: 5 }],
      row_count: 1,
      error: null,
      unmapped_values: [],
      problems: [],
    });
    expect(q(fixture, '.columns').textContent).toContain('Date');
    expect(q(fixture, '.columns').textContent).toContain('Amount');
    expect(qa(fixture, 'table.try-rows tbody tr').length).toBe(1);
    expect(q(fixture, 'table.try-rows').textContent).toContain('2026-01-02');
  });

  it('shows a script error with its line', async () => {
    const fixture = await setup();
    await pick(fixture, 1);
    await tryWith(fixture, {
      columns: [],
      rows: [],
      row_count: 0,
      error: { message: 'boom', line: 7 },
      unmapped_values: [],
      problems: [],
    });
    const text = q(fixture, '.try-error').textContent ?? '';
    expect(text).toContain('boom');
    expect(text).toContain('7');
  });

  it('offers unmapped values as new routing rows', async () => {
    const fixture = await setup();
    await pick(fixture, 0);
    expect(qa(fixture, 'tr.route-row').length).toBe(1);
    await tryWith(fixture, {
      columns: ['Account'],
      rows: [],
      row_count: 0,
      error: null,
      unmapped_values: ['Y2'],
      problems: [],
    });
    await click(fixture, 'button.unmapped');
    const rows = qa(fixture, 'tr.route-row');
    expect(rows.length).toBe(2);
    expect((rows[1].querySelector('input.route-value') as HTMLInputElement).value).toBe('Y2');
  });

  it('saves with base_update and reloads through afterSave', async () => {
    const fixture = await setup();
    await pick(fixture, 1);
    type(q<HTMLInputElement>(fixture, 'input.name'), 'Northbank v2');
    await settle(fixture);
    await click(fixture, 'button.save');
    const req = http.expectOne('/api/books/a/importers/i1');
    expect(req.request.method).toBe('PATCH');
    expect(req.request.body).toEqual({
      base_update: 4,
      name: 'Northbank v2',
      source: 'def parse(file):\n    pass\n',
      account_uid: 'u1',
      routes: null,
    });
    req.flush({});
    await fixture.whenStable();
    expect(afterSave).toHaveBeenCalledWith('a');
    http.expectOne('/api/books/a/importers').flush(LIST);
  });

  it('shows 422 messages next to the source', async () => {
    const fixture = await setup();
    await pick(fixture, 1);
    type(q<HTMLInputElement>(fixture, 'input.name'), 'Northbank v2');
    await settle(fixture);
    await click(fixture, 'button.save');
    http
      .expectOne('/api/books/a/importers/i1')
      .flush(
        { detail: [{ loc: ['body', 'source'], msg: 'Line 3: bad syntax' }] },
        { status: 422, statusText: 'Unprocessable' },
      );
    await settle(fixture);
    expect(q(fixture, '.source-errors').textContent).toContain('Line 3: bad syntax');
  });

  it('guards leaving with unsaved changes', async () => {
    const fixture = await setup();
    await pick(fixture, 1);
    const page = fixture.componentInstance as unknown as { hasUnsavedChanges(): boolean };
    expect(page.hasUnsavedChanges()).toBe(false);
    type(q<HTMLTextAreaElement>(fixture, 'textarea.source'), 'changed');
    await settle(fixture);
    expect(page.hasUnsavedChanges()).toBe(true);
  });

  it('refuses to save half-filled or repeated routing rows', async () => {
    const fixture = await setup();
    await pick(fixture, 0);
    await click(fixture, 'button.add-route');
    await settle(fixture);
    const values = qa(fixture, 'input.route-value') as HTMLInputElement[];
    type(values[1], 'X1');
    await settle(fixture);
    await click(fixture, 'button.save');
    expect(q(fixture, '.other-errors').textContent).toContain('needs both a value and an account');
    await chooseOption(fixture, qa(fixture, 'mat-select.route-account')[1] as HTMLElement, 'Current A');
    await click(fixture, 'button.save');
    expect(q(fixture, '.other-errors').textContent).toContain("'X1' is listed twice");
    http.expectNone('/api/books/a/importers/i2');
  });

  it('labels each routing row control distinctly', async () => {
    const fixture = await setup();
    await pick(fixture, 0);
    expect(q(fixture, 'mat-select.route-account').getAttribute('aria-label')).toBe('Account for X1');
    expect(q(fixture, 'input.route-value').getAttribute('aria-label')).toBe('Value of row 1');
  });

  it('keeps the draft when reloading after the Book changed', async () => {
    const fixture = await setup();
    await pick(fixture, 1);
    type(q<HTMLInputElement>(fixture, 'input.name'), 'Typed name');
    await settle(fixture);
    await click(fixture, 'button.save');
    http
      .expectOne('/api/books/a/importers/i1')
      .flush({ detail: STALE_MESSAGE }, { status: 409, statusText: 'Conflict' });
    await settle(fixture);
    await click(fixture, 'button.reload');
    http.expectOne('/api/books/a/importers').flush({ ...LIST, base_update: 9 });
    await settle(fixture);
    expect(q<HTMLInputElement>(fixture, 'input.name').value).toBe('Typed name');
    await click(fixture, 'button.save');
    const req = http.expectOne('/api/books/a/importers/i1');
    expect((req.request.body as { base_update: number }).base_update).toBe(9);
  });

  it('sorts by name through a header, ascending by default', async () => {
    const fixture = await setup();
    const names = () => qa(fixture, 'table.importers-table tbody tr').map((r) => r.querySelector('td')?.textContent?.trim());
    expect(q(fixture, 'th[mat-sort-header]')).not.toBeNull();
    expect(names()).toEqual(['Eastbank export', 'Northbank CSV']);
    q(fixture, 'th[mat-sort-header]').click();
    await settle(fixture);
    expect(names()).toEqual(['Northbank CSV', 'Eastbank export']);
  });

  it('shows the header New importer button only when there are importers', async () => {
    const fixture = await setup();
    expect(qa(fixture, 'header button.new').length).toBe(1);
  });

  it('uses Material controls for the target, routes and source', async () => {
    const fixture = await setup();
    await pick(fixture, 1);
    const group = q(fixture, 'mat-button-toggle-group');
    expect(group.getAttribute('aria-label')).toBe('Target');
    expect(qa(fixture, 'mat-button-toggle').map((t) => t.textContent?.trim())).toEqual([
      'One account',
      'Routing table',
    ]);
    expect(q(fixture, 'mat-form-field mat-select.account')).toBeTruthy();
    const source = q<HTMLTextAreaElement>(fixture, 'mat-form-field textarea.source');
    expect(source.classList).toContain('mat-mdc-input-element');
    expect(q(fixture, 'mat-form-field:has(textarea.source) mat-label').textContent).toContain(
      'Script',
    );
  });

  it('shows routing controls as matInput and mat-select, and switches mode', async () => {
    const fixture = await setup();
    await pick(fixture, 0);
    expect(q(fixture, 'mat-form-field input.route-value.mat-mdc-input-element')).toBeTruthy();
    expect(q(fixture, 'mat-form-field mat-select.route-account')).toBeTruthy();
    (qa(fixture, 'mat-button-toggle button')[0] as HTMLElement).click();
    await settle(fixture);
    expect(q(fixture, 'mat-select.account')).toBeTruthy();
    expect(q(fixture, 'table.routes')).toBeNull();
  });

  it('saves the account picked in a mat-select', async () => {
    const fixture = await setup();
    await pick(fixture, 1);
    await chooseOption(fixture, q(fixture, 'mat-select.account'), 'Savings B');
    await click(fixture, 'button.save');
    const req = http.expectOne('/api/books/a/importers/i1');
    expect((req.request.body as { account_uid: string }).account_uid).toBe('u2');
    req.flush({ seq: 5 });
    await settle(fixture);
    http.expectOne('/api/books/a/importers').flush(LIST);
  });

  const failed: TryResult = {
    columns: [],
    rows: [],
    row_count: 0,
    error: { message: 'boom', line: 7 },
    unmapped_values: [],
    problems: [],
  };

  it('copies a script error with the script that ran, not later edits', async () => {
    const copy = vi.spyOn(TestBed.inject(Clipboard), 'copy').mockReturnValue(true);
    const fixture = await setup();
    await pick(fixture, 1);
    await tryWith(fixture, failed);
    type(q<HTMLTextAreaElement>(fixture, 'textarea.source'), 'edited');
    await settle(fixture);
    await click(fixture, 'button.copy-problems');
    const text = copy.mock.calls[0][0];
    expect(text).toContain('Line 7: boom');
    expect(text).toContain('def parse(file):\n    pass');
    expect(text).not.toContain('edited');
  });

  it('shows and copies problems with the rows, next to the rows', async () => {
    const copy = vi.spyOn(TestBed.inject(Clipboard), 'copy').mockReturnValue(true);
    const fixture = await setup();
    await pick(fixture, 1);
    await tryWith(fixture, {
      ...failed,
      columns: ['Date'],
      rows: [{ Date: '2026-01-02' }],
      row_count: 1,
      error: null,
      problems: ['Rows must be oldest first; row 2 is earlier than row 1.'],
    });
    expect(q(fixture, '.try-problems').textContent).toContain('Rows must be oldest first');
    expect(qa(fixture, 'table.try-rows tbody tr').length).toBe(1);
    await click(fixture, 'button.copy-problems');
    expect(copy.mock.calls[0][0]).toContain('Rows must be oldest first');
  });

  it('sends the chosen account with a try', async () => {
    const fixture = await setup();
    await pick(fixture, 1);
    const input = q<HTMLInputElement>(fixture, 'input.file');
    Object.defineProperty(input, 'files', { value: [new File(['a'], 'x.csv')] });
    input.dispatchEvent(new Event('change'));
    await settle(fixture);
    await click(fixture, 'button.try');
    const body = http.expectOne('/api/books/a/importers/try').request.body as FormData;
    expect(body.get('account_uid')).toBe('u1');
    expect(body.get('routes')).toBeNull();
  });

  it('opens the prompt for what the target holds', async () => {
    const open = vi.spyOn(TestBed.inject(MatDialog), 'open').mockReturnValue({} as never);
    const data = () => (open.mock.lastCall![1] as { data: unknown }).data;
    const fixture = await setup();
    await pick(fixture, 1);
    await click(fixture, 'button.show-prompt');
    expect(data()).toEqual({ bookId: 'a', content: 'cash', routed: false });
    await chooseOption(fixture, q(fixture, 'mat-select.account'), 'Broker C');
    await click(fixture, 'button.show-prompt');
    expect(data()).toEqual({ bookId: 'a', content: 'investment', routed: false });
  });

  it('asks for both layouts when a routing table mixes accounts', async () => {
    const open = vi.spyOn(TestBed.inject(MatDialog), 'open').mockReturnValue({} as never);
    const fixture = await setup();
    await pick(fixture, 0);
    await click(fixture, 'button.add-route');
    await chooseOption(fixture, qa(fixture, 'mat-select.route-account')[1] as HTMLElement, 'Broker C');
    await click(fixture, 'button.show-prompt');
    expect((open.mock.lastCall![1] as { data: unknown }).data).toEqual({
      bookId: 'a',
      content: 'both',
      routed: true,
    });
  });
});
