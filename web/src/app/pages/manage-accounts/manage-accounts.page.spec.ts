import { provideHttpClient } from '@angular/common/http';
import {
  HttpTestingController,
  TestRequest,
  provideHttpClientTesting,
} from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { By } from '@angular/platform-browser';
import { MatTooltip } from '@angular/material/tooltip';
import { ActivatedRoute, convertToParamMap, provideRouter } from '@angular/router';
import { of } from 'rxjs';

import { BookService } from '../../core/book.service';
import { AccountListItem, AccountsList, BanksOut, STALE_MESSAGE } from '../../core/models';
import { BANK_PALETTE } from '../../shared/chart-theme';
import { ManageAccountsPage } from './manage-accounts.page';

function item(over: Partial<AccountListItem>): AccountListItem {
  return {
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
    entries: 3,
    covered_through: '2025-03-01',
    gaps: 0,
    gap_days: 0,
    assumed: false,
    ...over,
  };
}

const LIST: AccountsList = {
  base_update: 4,
  accounts: [
    item({}),
    item({
      uid: 'u2',
      account_id: 'Bank B',
      closed: true,
      entries: 2,
      gaps: 2,
      gap_days: 40,
      assumed: true,
    }),
    item({
      uid: 'u3',
      account_id: 'Bank C',
      closed: true,
      closed_date: '2025-06-30',
      covered_through: null,
    }),
  ],
};

const BANKS: BanksOut = {
  base_update: 4,
  banks: [
    { bank_uid: 'b-north', name: 'Northbank', color: '#2a78d6', holdings: false, accounts: 3 },
    { bank_uid: 'b-west', name: 'Westgate Bank', color: '#eb6834', holdings: false, accounts: 0 },
    { bank_uid: 'b-hold', name: 'Holdings', color: '#b8860b', holdings: true, accounts: 0 },
  ],
};

const overlay = () => document.querySelector('.cdk-overlay-container') as HTMLElement;

describe('ManageAccountsPage', () => {
  let http: HttpTestingController;
  const afterSave = vi.fn(() => of(undefined));
  /** Set before the component is created to use the real BookService. */
  let realBooks = false;

  beforeEach(() => {
    afterSave.mockClear();
    realBooks = false;
    TestBed.configureTestingModule({
      imports: [ManageAccountsPage],
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        provideRouter([]),
        {
          provide: BookService,
          useFactory: () => (realBooks ? new BookService() : { afterSave }),
        },
        {
          provide: ActivatedRoute,
          useValue: { snapshot: { paramMap: convertToParamMap({ bookId: 'a' }), parent: null } },
        },
      ],
    });
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    http.verify();
    document.querySelector('.cdk-overlay-container')?.replaceChildren();
  });

  async function setup() {
    const fixture = TestBed.createComponent(ManageAccountsPage);
    fixture.detectChanges();
    http.expectOne('/api/books/a/accounts').flush(LIST);
    await fixture.whenStable();
    fixture.detectChanges();
    currentFixture = fixture;
    return fixture;
  }

  function flushBanks(banks: BanksOut = BANKS) {
    http.expectOne('/api/books/a/banks').flush(banks);
  }

  let currentFixture: ComponentFixture<ManageAccountsPage>;
  async function openMenu(fixture: ComponentFixture<ManageAccountsPage>, row: number) {
    const rows = (fixture.nativeElement as HTMLElement).querySelectorAll('tr.account-row');
    (rows[row].querySelector('button.more') as HTMLButtonElement).click();
    await settle(fixture);
  }
  const menuItem = (cls: string) =>
    overlay().querySelector(`button.${cls}`) as HTMLButtonElement | null;
  function tooltipOf(el: Element): string | undefined {
    const de = currentFixture.debugElement
      .queryAll(By.directive(MatTooltip))
      .find((d) => d.nativeElement === el);
    return de?.injector.get(MatTooltip).message;
  }

  async function settle(fixture: { detectChanges(): void; whenStable(): Promise<unknown> }) {
    await fixture.whenStable();
    fixture.detectChanges();
  }

  it('lists accounts with their status', async () => {
    const fixture = await setup();
    const rows = Array.from(
      (fixture.nativeElement as HTMLElement).querySelectorAll('tr.account-row'),
    );
    expect(rows.map((r) => r.querySelector('.id')?.textContent?.trim())).toEqual([
      'Bank A',
      'Bank B',
      'Bank C',
    ]);
    expect(
      rows.map((r) => r.querySelector('.status')?.textContent?.trim().split(/\s+/)[0]),
    ).toEqual(['Active', 'Closed', 'Closed']);
  });

  it('status is a non-interactive chip, with the closed detail as tooltip and hidden text', async () => {
    const fixture = await setup();
    const chips = Array.from(
      (fixture.nativeElement as HTMLElement).querySelectorAll('tr.account-row mat-chip.status-chip'),
    );
    expect(chips.map((b) => b.textContent?.trim().replace(/\s+/g, ' '))).toEqual([
      'Active',
      'Closed Closed at last entry',
      'Closed Closed on 30/06/2025',
    ]);
    const active = currentFixture.debugElement
      .queryAll(By.directive(MatTooltip))
      .find((d) => d.nativeElement === chips[0])!;
    expect(active.injector.get(MatTooltip).disabled).toBe(true);
    expect(tooltipOf(chips[1])).toBe('Closed at last entry');
    expect(tooltipOf(chips[2])).toBe('Closed on 30/06/2025');
    expect(chips[1].querySelector('.visually-hidden')?.textContent?.trim()).toBe(
      'Closed at last entry',
    );
    expect(chips[0].querySelector('.visually-hidden')).toBeNull();
  });

  it('rows have a drag handle', async () => {
    const fixture = await setup();
    const handles = (fixture.nativeElement as HTMLElement).querySelectorAll(
      'tr.account-row button.drag-handle',
    );
    expect(handles.length).toBe(3);
    expect(handles[0].getAttribute('aria-label')).toBe('Drag to reorder');
  });

  it('drop reorders', async () => {
    const fixture = await setup();
    (fixture.componentInstance as unknown as { drop(e: object): void }).drop({
      previousIndex: 0,
      currentIndex: 2,
    });
    const request = http.expectOne('/api/books/a/accounts/order');
    expect(request.request.body).toEqual({ base_update: 4, account_uids: ['u2', 'u3', 'u1'] });
    request.flush({ seq: 5 });
    await vi.waitFor(() => expect(afterSave).toHaveBeenCalledWith('a'));
    http.expectOne('/api/books/a/accounts').flush(LIST);
  });

  it('drag start copies the placeholder cell widths onto the preview', () => {
    // As CDK builds it: the source row is moved to <body>, hidden; the placeholder and the
    // preview sit in the table body.
    const source = document.createElement('tr');
    source.style.display = 'none';
    document.body.append(source);
    const body = document.createElement('tbody');
    body.innerHTML =
      '<tr class="cdk-drag-placeholder"><td>a</td><td>b</td></tr>' +
      '<tr class="cdk-drag-preview"><td>a</td><td>b</td></tr>';
    document.body.append(body);
    const placeholder = body.querySelector('.cdk-drag-placeholder') as HTMLElement;
    Array.from(placeholder.children).forEach((c, i) => {
      (c as HTMLElement).getBoundingClientRect = () => ({ width: 40 + i * 10 }) as DOMRect;
    });
    const fixture = TestBed.createComponent(ManageAccountsPage);
    (
      fixture.componentInstance as unknown as { dragStarted(e: object): void }
    ).dragStarted({ source: { getPlaceholderElement: () => placeholder } });
    const cells = Array.from(body.querySelectorAll('.cdk-drag-preview > td')) as HTMLElement[];
    expect(cells.map((c) => c.style.width)).toEqual(['40px', '50px']);
    expect(cells.map((c) => c.style.minWidth)).toEqual(['40px', '50px']);
    source.remove();
    body.remove();
    http.expectOne('/api/books/a/accounts');
  });

  it('drop onto the same place saves nothing', async () => {
    const fixture = await setup();
    (fixture.componentInstance as unknown as { drop(e: object): void }).drop({
      previousIndex: 1,
      currentIndex: 1,
    });
    http.expectNone('/api/books/a/accounts/order');
  });

  it('reorders from the menu', async () => {
    const fixture = await setup();
    await openMenu(fixture, 0);
    expect(menuItem('move-up')).toBeNull();
    menuItem('move-down')!.click();
    const request = http.expectOne('/api/books/a/accounts/order');
    expect(request.request.body).toEqual({ base_update: 4, account_uids: ['u2', 'u1', 'u3'] });
  });

  it('hides Move down on the last row', async () => {
    const fixture = await setup();
    await openMenu(fixture, 2);
    expect(menuItem('move-down')).toBeNull();
    expect(menuItem('move-up')).not.toBeNull();
  });

  it('icon buttons have tooltips equal to their labels', async () => {
    const fixture = await setup();
    const row = (fixture.nativeElement as HTMLElement).querySelectorAll('tr.account-row')[1];
    const expected: Record<string, string> = {
      entries: 'Edit entries',
      declare: 'Declare coverage',
      'confirm-coverage': 'Confirm coverage',
      edit: 'Edit account',
      more: 'More actions',
    };
    for (const [cls, label] of Object.entries(expected)) {
      const el = row.querySelector(`.${cls}`) as Element;
      expect(el.getAttribute('aria-label')).toBe(label);
      expect(tooltipOf(el)).toBe(label);
    }
  });

  it('menu holds Close and Delete', async () => {
    const fixture = await setup();
    await openMenu(fixture, 0);
    expect(menuItem('toggle-closed')?.textContent).toContain('Close account');
    expect(menuItem('delete')?.textContent).toContain('Delete account');
  });

  it('shows Reopen account for a closed account', async () => {
    const fixture = await setup();
    await openMenu(fixture, 1);
    expect(menuItem('toggle-closed')?.textContent).toContain('Reopen account');
  });

  it('shows Covered to and Gaps columns', async () => {
    const fixture = await setup();
    const rows = Array.from(
      (fixture.nativeElement as HTMLElement).querySelectorAll('tr.account-row'),
    );
    expect(rows.map((r) => r.querySelector('.covered')?.textContent?.trim())).toEqual([
      '01/03/2025',
      '01/03/2025',
      '—',
    ]);
    expect(rows.map((r) => r.querySelector('.gaps')?.textContent?.trim().replace(/\s+/g, ' '))).toEqual([
      '—No gaps',
      'warning2 2 gaps, 40 days uncovered',
      '—No gaps',
    ]);
    const cells = (fixture.nativeElement as HTMLElement).querySelectorAll('tr.account-row .gaps');
    expect(cells[0].querySelector('.visually-hidden')?.textContent?.trim()).toBe('No gaps');
    expect(cells[1].querySelector('.visually-hidden')?.textContent?.trim()).toBe(
      '2 gaps, 40 days uncovered',
    );
    expect(cells[0].querySelector('mat-icon')).toBeNull();
    expect(cells[1].querySelector('mat-icon')?.textContent?.trim()).toBe('warning');
  });

  it('groups thousands in the entries count', async () => {
    const fixture = TestBed.createComponent(ManageAccountsPage);
    fixture.detectChanges();
    http
      .expectOne('/api/books/a/accounts')
      .flush({ base_update: 1, accounts: [item({ entries: 12345 })] });
    await settle(fixture);
    const cell = (fixture.nativeElement as HTMLElement).querySelector('tr.account-row td.num');
    expect(cell?.textContent?.trim()).toBe('12,345');
  });

  it('declares coverage, confirms a replacement, then resends with confirm and reloads', async () => {
    const fixture = await setup();
    (
      fixture.nativeElement.querySelector('tr.account-row button.declare') as HTMLButtonElement
    ).click();
    await settle(fixture);
    const save = () => overlay().querySelector('button.save') as HTMLButtonElement;
    expect(save().disabled).toBe(true);
    const type = (name: string, value: string) => {
      const input = overlay().querySelector(`[name="${name}"]`) as HTMLInputElement;
      input.value = value;
      input.dispatchEvent(new Event('input'));
      input.dispatchEvent(new Event('change'));
    };
    const picker = overlay().querySelector('[name="start"]') as HTMLInputElement;
    expect(picker.closest('mat-form-field')?.querySelector('mat-datepicker-toggle')).toBeTruthy();
    type('start', '01/01/2025');
    type('end', '01/02/2025');
    await settle(fixture);
    expect(save().disabled).toBe(false);
    save().click();
    const first = http.expectOne('/api/books/a/accounts/u1/coverage');
    expect(first.request.body).toEqual({
      base_update: 4,
      start: '2025-01-01',
      end: '2025-02-01',
      confirm: false,
    });
    first.flush(
      {
        detail:
          'Bank A: 01/01/2025 to 01/02/2025 is already covered. Declaring it replaces 2 entries.',
      },
      { status: 409, statusText: 'Conflict' },
    );
    await settle(fixture);
    expect(overlay().textContent).toContain('Declaring it replaces 2 entries.');
    (overlay().querySelector('button.confirm') as HTMLButtonElement).click();
    const second = await vi.waitFor(() => http.expectOne('/api/books/a/accounts/u1/coverage'));
    expect(second.request.body.confirm).toBe(true);
    second.flush({ seq: 5 });
    await vi.waitFor(() => expect(afterSave).toHaveBeenCalledWith('a'));
    http.expectOne('/api/books/a/accounts').flush(LIST);
  });

  it('confirms assumed coverage only for accounts that have it, then reloads', async () => {
    const fixture = await setup();
    const rows = Array.from(
      (fixture.nativeElement as HTMLElement).querySelectorAll('tr.account-row'),
    );
    expect(rows.map((r) => r.querySelector('button.confirm-coverage') !== null)).toEqual([
      false,
      true,
      false,
    ]);
    (rows[1].querySelector('button.confirm-coverage') as HTMLButtonElement).click();
    await settle(fixture);
    expect(overlay().textContent).toContain("Mark Bank B's assumed coverage as confirmed?");
    (overlay().querySelector('button.confirm') as HTMLButtonElement).click();
    const request = await vi.waitFor(() =>
      http.expectOne('/api/books/a/accounts/u2/coverage/confirm'),
    );
    expect(request.request.method).toBe('POST');
    expect(request.request.body).toEqual({ base_update: 4 });
    request.flush({ seq: 5 });
    await vi.waitFor(() => expect(afterSave).toHaveBeenCalledWith('a'));
    http.expectOne('/api/books/a/accounts').flush(LIST);
  });

  it('adds an account with the dialog values and base_update', async () => {
    const fixture = await setup();
    (fixture.nativeElement.querySelector('button.add') as HTMLButtonElement).click();
    await settle(fixture);
    flushBanks();
    const field = (name: string) =>
      overlay().querySelector(`[name="${name}"]`) as HTMLInputElement | HTMLSelectElement;
    field('account_id').value = 'Bank D';
    field('account_id').dispatchEvent(new Event('input'));
    (overlay().querySelector('mat-select[name="type"] .mat-mdc-select-trigger') as HTMLElement).click();
    await settle(fixture);
    const savings = Array.from(document.querySelectorAll<HTMLElement>('mat-option')).find((o) =>
      o.textContent?.includes('Savings'),
    );
    savings!.click();
    await settle(fixture);
    (overlay().querySelector('button.save') as HTMLButtonElement).click();

    const request = http.expectOne('/api/books/a/accounts');
    expect(request.request.method).toBe('POST');
    expect(request.request.body).toEqual({
      base_update: 4,
      account: {
        account_id: 'Bank D',
        bank_uid: null,
        account_number: null,
        type: 'Savings',
        currency: 'GBP',
        closed: false,
        closed_date: null,
      },
    });
    request.flush({ seq: 5 });
    await vi.waitFor(() => expect(afterSave).toHaveBeenCalledWith('a'));
    http.expectOne('/api/books/a/accounts').flush(LIST);
  });

  it('keeps the dialogs open on Escape and a backdrop click; Cancel closes them', async () => {
    const fixture = await setup();
    const escape = () =>
      document.body.dispatchEvent(
        new KeyboardEvent('keydown', { key: 'Escape', keyCode: 27, bubbles: true }),
      );
    const backdrop = () =>
      (overlay().querySelector('.cdk-overlay-backdrop') as HTMLElement | null)?.click();
    const cancel = () =>
      Array.from(overlay().querySelectorAll('button'))
        .find((b) => b.textContent?.trim() === 'Cancel')
        ?.click();

    for (const opener of ['add', 'toggle-closed']) {
      if (opener === 'add') {
        (fixture.nativeElement.querySelector('button.add') as HTMLButtonElement).click();
      } else {
        await openMenu(fixture, 0);
        menuItem('toggle-closed')!.click();
      }
      await settle(fixture);
      if (opener === 'add') {
        flushBanks();
      }
      expect(overlay().querySelector('mat-dialog-container')).not.toBeNull();
      escape();
      backdrop();
      await new Promise((resolve) => setTimeout(resolve, 200)); // a dialog closes asynchronously
      await settle(fixture);
      expect(overlay().querySelector('mat-dialog-container')).not.toBeNull();
      cancel();
      await vi.waitFor(() => expect(overlay().querySelector('mat-dialog-container')).toBeNull());
    }
  });

  async function openAdd(fixture: ComponentFixture<ManageAccountsPage>, banks: BanksOut = BANKS) {
    (fixture.nativeElement.querySelector('button.add') as HTMLButtonElement).click();
    await settle(fixture);
    flushBanks(banks);
    await settle(fixture);
    const id = overlay().querySelector('[name="account_id"]') as HTMLInputElement;
    id.value = 'Bank D';
    id.dispatchEvent(new Event('input'));
  }

  async function chooseBank(fixture: ComponentFixture<ManageAccountsPage>, label: string) {
    (overlay().querySelector('mat-select[name="bank"] .mat-mdc-select-trigger') as HTMLElement).click();
    await settle(fixture);
    Array.from(document.querySelectorAll<HTMLElement>('mat-option'))
      .find((o) => o.textContent?.trim() === label)!
      .click();
    await settle(fixture);
  }

  const bankOptions = () =>
    Array.from(document.querySelectorAll<HTMLElement>('mat-option')).map((o) => o.textContent?.trim());

  it('bank select lists No bank, open banks (not Holdings) and New bank…', async () => {
    const fixture = await setup();
    await openAdd(fixture);
    (overlay().querySelector('mat-select[name="bank"] .mat-mdc-select-trigger') as HTMLElement).click();
    await settle(fixture);
    expect(bankOptions()).toEqual(['No bank', 'Northbank', 'Westgate Bank', 'New bank…']);
  });

  it('choosing an existing bank sends bank_uid', async () => {
    const fixture = await setup();
    await openAdd(fixture);
    await chooseBank(fixture, 'Westgate Bank');
    (overlay().querySelector('button.save') as HTMLButtonElement).click();
    const request = http.expectOne('/api/books/a/accounts');
    expect(request.request.body.account.bank_uid).toBe('b-west');
    expect(request.request.body.account.new_bank).toBeUndefined();
    request.flush({ seq: 5 });
    await vi.waitFor(() => expect(afterSave).toHaveBeenCalledWith('a'));
    http.expectOne('/api/books/a/accounts').flush(LIST);
  });

  it('New bank… shows name and colour (pre-set to the first unused palette colour) and sends new_bank', async () => {
    const fixture = await setup();
    await openAdd(fixture);
    expect(overlay().querySelector('[name="new_bank_name"]')).toBeNull();
    await chooseBank(fixture, 'New bank…');
    const name = overlay().querySelector('[name="new_bank_name"]') as HTMLInputElement;
    expect(name).not.toBeNull();
    // Northbank and Westgate Bank use palette slots 0 and 1; Holdings doesn't count.
    expect(overlay().querySelector('button.swatch[aria-pressed="true"]')?.getAttribute('aria-label'))
      .toBe('Use colour ' + BANK_PALETTE[2]);
    name.value = ' Harbor ';
    name.dispatchEvent(new Event('input'));
    (overlay().querySelector('button.save') as HTMLButtonElement).click();
    const request = http.expectOne('/api/books/a/accounts');
    expect(request.request.body.account.bank_uid).toBeNull();
    expect(request.request.body.account.new_bank).toEqual({ name: 'Harbor', color: BANK_PALETTE[2] });
    request.flush({ seq: 5 });
    await vi.waitFor(() => expect(afterSave).toHaveBeenCalledWith('a'));
    http.expectOne('/api/books/a/accounts').flush(LIST);
  });

  it('422 on account.new_bank.name shows under the name field', async () => {
    const fixture = await setup();
    await openAdd(fixture);
    await chooseBank(fixture, 'New bank…');
    (overlay().querySelector('button.save') as HTMLButtonElement).click();
    http.expectOne('/api/books/a/accounts').flush(
      { detail: [{ loc: ['body', 'account', 'new_bank', 'name'], msg: 'Bank name is required.' }] },
      { status: 422, statusText: 'Unprocessable' },
    );
    await settle(fixture);
    const error = overlay().querySelector('p.new-bank-error');
    expect(error?.textContent).toContain('Bank name is required.');
    expect(overlay().querySelector('p.form-error')).toBeNull();
  });

  it('closing an account keeps its bank_uid', async () => {
    const fixture = await setup();
    await openMenu(fixture, 0);
    menuItem('toggle-closed')!.click();
    await settle(fixture);
    (overlay().querySelector('button.confirm') as HTMLButtonElement).click();
    const request = await vi.waitFor(() =>
      http.expectOne((r) => r.url === '/api/books/a/accounts/u1'),
    );
    expect(request.request.body.account.bank_uid).toBe('b-north');
    expect('bank' in request.request.body.account).toBe(false);
    request.flush({ seq: 5 });
    await vi.waitFor(() => expect(afterSave).toHaveBeenCalledWith('a'));
    http.expectOne('/api/books/a/accounts').flush(LIST);
  });

  it('shows the bank colour next to its name', async () => {
    const fixture = await setup();
    const cell = (fixture.nativeElement as HTMLElement).querySelector('tr.account-row td.mat-column-bank')!;
    expect(cell.textContent?.trim()).toBe('Northbank');
    expect((cell.querySelector('.swatch-dot') as HTMLElement).style.background).toContain('rgb(42, 120, 214)');
  });

  it('shows a 422 message under the matching field', async () => {
    const fixture = await setup();
    (fixture.nativeElement.querySelector('button.add') as HTMLButtonElement).click();
    await settle(fixture);
    flushBanks();
    (overlay().querySelector('button.save') as HTMLButtonElement).click();
    http
      .expectOne('/api/books/a/accounts')
      .flush(
        { detail: [{ loc: ['body', 'account', 'account_id'], msg: 'Account id is required.' }] },
        { status: 422, statusText: 'Unprocessable' },
      );
    await settle(fixture);
    const error = overlay().querySelector('p.field-error');
    expect(error?.textContent).toContain('Account id is required.');
  });

  it('asks twice to delete an account with entries, then deletes them too', async () => {
    const fixture = await setup();
    await openMenu(fixture, 0);
    menuItem('delete')!.click();
    await settle(fixture);
    (overlay().querySelector('button.confirm') as HTMLButtonElement).click();

    let first!: TestRequest;
    await vi.waitFor(() => {
      first = http.expectOne((r) => r.url === '/api/books/a/accounts/u1');
    });
    expect(first.request.params.get('with_entries')).toBe('false');
    first.flush(
      { detail: 'Account Bank A has 3 entries. Delete them too?' },
      { status: 409, statusText: 'Conflict' },
    );
    await vi.waitFor(() => {
      expect(overlay().querySelector('button.confirm')?.textContent).toContain(
        'Delete with its 3 entries',
      );
    });
    (overlay().querySelector('button.confirm') as HTMLButtonElement).click();
    let second!: TestRequest;
    await vi.waitFor(() => {
      second = http.expectOne((r) => r.url === '/api/books/a/accounts/u1');
    });
    expect(second.request.params.get('with_entries')).toBe('true');
    second.flush({ seq: 5 });
    await vi.waitFor(() => expect(afterSave).toHaveBeenCalledWith('a'));
    http.expectOne('/api/books/a/accounts').flush(LIST);
  });

  it('shows a Reload button on a stale conflict and reloads', async () => {
    const fixture = await setup();
    await openMenu(fixture, 0);
    menuItem('move-down')!.click();
    const request = http.expectOne('/api/books/a/accounts/order');
    expect(request.request.body).toEqual({ base_update: 4, account_uids: ['u2', 'u1', 'u3'] });
    request.flush({ detail: STALE_MESSAGE }, { status: 409, statusText: 'Conflict' });
    await settle(fixture);
    const element = fixture.nativeElement as HTMLElement;
    expect(element.querySelector('.error')?.textContent).toContain(STALE_MESSAGE);
    (element.querySelector('button.reload') as HTMLButtonElement).click();
    await vi.waitFor(() => expect(afterSave).toHaveBeenCalledWith('a'));
    http.expectOne('/api/books/a/accounts').flush(LIST);
  });

  it('reloads the list when the latest version cannot be built', async () => {
    realBooks = true;
    const fixture = await setup();
    await openMenu(fixture, 0);
    menuItem('move-down')!.click();
    http
      .expectOne('/api/books/a/accounts/order')
      .flush({ detail: STALE_MESSAGE }, { status: 409, statusText: 'Conflict' });
    await settle(fixture);
    (fixture.nativeElement.querySelector('button.reload') as HTMLButtonElement).click();
    http
      .expectOne('/api/books/a')
      .flush({ id: 'a', name: 'B', created_at: '', latest_update: 7, updates: 7 });
    http
      .expectOne('/api/books/a/versions/7/meta')
      .flush({ detail: 'No account has entries yet.' }, { status: 409, statusText: 'Conflict' });
    await vi.waitFor(() =>
      http.expectOne('/api/books/a/accounts').flush({ ...LIST, base_update: 7 }),
    );
    // The update list reloads too; flush it so the page can settle.
    TestBed.tick();
    http.match('/api/books/a/updates').forEach((r) => r.flush([]));
    await settle(fixture);
    expect(TestBed.inject(BookService).loadError()).toBe('No account has entries yet.');

    await openMenu(fixture, 0);
    menuItem('move-down')!.click();
    const next = http.expectOne('/api/books/a/accounts/order');
    expect(next.request.body.base_update).toBe(7);
    next.flush({ detail: STALE_MESSAGE }, { status: 409, statusText: 'Conflict' });
  });

  it('uses mat-select for type and currency, and a datepicker for the closed date', async () => {
    const fixture = await setup();
    (fixture.nativeElement.querySelector('button.add') as HTMLButtonElement).click();
    await settle(fixture);
    flushBanks();
    expect(overlay().querySelector('mat-form-field mat-select[name="type"]')).toBeTruthy();
    expect(overlay().querySelector('mat-form-field mat-select[name="currency"]')).toBeTruthy();
    expect(overlay().querySelector('select')).toBeNull();
    (overlay().querySelector('button[mat-dialog-close]') as HTMLButtonElement).click();
    await vi.waitFor(() => expect(overlay().querySelector('mat-dialog-container')).toBeNull());
    await openMenu(fixture, 0);
    menuItem('toggle-closed')!.click();
    await settle(fixture);
    const closed = overlay().querySelector('input[name="closed_date"]') as HTMLInputElement;
    expect(closed.type).toBe('text');
    expect(closed.closest('mat-form-field')?.querySelector('mat-datepicker-toggle')).toBeTruthy();
  });

  it('flags an unreadable date in the coverage and closed-date dialogs and blocks saving', async () => {
    const fixture = await setup();
    const bad = async (name: string) => {
      const input = overlay().querySelector(`[name="${name}"]`) as HTMLInputElement;
      input.value = 'soon';
      input.dispatchEvent(new Event('input'));
      input.dispatchEvent(new Event('change'));
      await settle(fixture);
      expect(overlay().querySelector('mat-error')?.textContent).toContain(
        'Enter a date as dd/mm/yyyy.',
      );
    };
    (
      fixture.nativeElement.querySelector('tr.account-row button.declare') as HTMLButtonElement
    ).click();
    await settle(fixture);
    const ok = (name: string, v: string) => {
      const input = overlay().querySelector(`[name="${name}"]`) as HTMLInputElement;
      input.value = v;
      input.dispatchEvent(new Event('input'));
      input.dispatchEvent(new Event('change'));
    };
    ok('start', '01/01/2025');
    ok('end', '01/02/2025');
    await settle(fixture);
    expect((overlay().querySelector('button.save') as HTMLButtonElement).disabled).toBe(false);
    await bad('end');
    expect((overlay().querySelector('button.save') as HTMLButtonElement).disabled).toBe(true);
    (overlay().querySelector('button[mat-dialog-close]') as HTMLButtonElement).click();
    await vi.waitFor(() => expect(overlay().querySelector('mat-dialog-container')).toBeNull());
    await openMenu(fixture, 0);
    menuItem('toggle-closed')!.click();
    await settle(fixture);
    await bad('closed_date');
    expect((overlay().querySelector('button.confirm') as HTMLButtonElement).disabled).toBe(true);
  });
});
