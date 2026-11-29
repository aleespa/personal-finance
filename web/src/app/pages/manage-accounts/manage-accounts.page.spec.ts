import { provideHttpClient } from '@angular/common/http';
import {
  HttpTestingController,
  TestRequest,
  provideHttpClientTesting,
} from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { ActivatedRoute, convertToParamMap, provideRouter } from '@angular/router';
import { of } from 'rxjs';

import { BookService } from '../../core/book.service';
import { AccountListItem, AccountsList, STALE_MESSAGE } from '../../core/models';
import { ManageAccountsPage } from './manage-accounts.page';

function item(over: Partial<AccountListItem>): AccountListItem {
  return {
    uid: 'u1',
    account_id: 'Bank A',
    bank: 'Northbank',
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
    return fixture;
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
    expect(rows.map((r) => r.querySelector('.status')?.textContent?.trim())).toEqual([
      'Active',
      'Closed (at last entry)',
      'Closed 2025-06-30',
    ]);
    expect(rows[0].querySelector('.up')).toBeNull();
    expect(rows[2].querySelector('.down')).toBeNull();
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
    expect(rows.map((r) => r.querySelector('.gaps')?.textContent?.trim())).toEqual([
      '0',
      '2 (40 days)',
      '0',
    ]);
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
    };
    type('start', '2025-01-01');
    type('end', '2025-02-01');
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
    const field = (name: string) =>
      overlay().querySelector(`[name="${name}"]`) as HTMLInputElement | HTMLSelectElement;
    field('account_id').value = 'Bank D';
    field('account_id').dispatchEvent(new Event('input'));
    field('type').value = 'Savings';
    field('type').dispatchEvent(new Event('change'));
    (overlay().querySelector('button.save') as HTMLButtonElement).click();

    const request = http.expectOne('/api/books/a/accounts');
    expect(request.request.method).toBe('POST');
    expect(request.request.body).toEqual({
      base_update: 4,
      account: {
        account_id: 'Bank D',
        bank: null,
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

    for (const opener of ['button.add', 'button.toggle-closed']) {
      (fixture.nativeElement.querySelector(opener) as HTMLButtonElement).click();
      await settle(fixture);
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

  it('shows a 422 message under the matching field', async () => {
    const fixture = await setup();
    (fixture.nativeElement.querySelector('button.add') as HTMLButtonElement).click();
    await settle(fixture);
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
    (fixture.nativeElement.querySelector('button.delete') as HTMLButtonElement).click();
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
    (fixture.nativeElement.querySelector('button.down') as HTMLButtonElement).click();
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
    (fixture.nativeElement.querySelector('button.down') as HTMLButtonElement).click();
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

    (fixture.nativeElement.querySelector('button.down') as HTMLButtonElement).click();
    const next = http.expectOne('/api/books/a/accounts/order');
    expect(next.request.body.base_update).toBe(7);
    next.flush({ detail: STALE_MESSAGE }, { status: 409, statusText: 'Conflict' });
  });
});
