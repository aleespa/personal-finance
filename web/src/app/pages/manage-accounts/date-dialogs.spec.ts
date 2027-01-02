import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { MatDialog } from '@angular/material/dialog';

import { CloseAccountDialog } from './account-form.dialog';
import { DeclareCoverageDialog } from './declare-coverage.dialog';

describe('date fields in dialogs', () => {
  beforeEach(() =>
    TestBed.configureTestingModule({
      providers: [provideHttpClient(), provideHttpClientTesting()],
    }),
  );

  async function typeInto(
    dialog: Parameters<MatDialog['open']>[0],
    data: unknown,
    selector: string,
  ) {
    const ref = TestBed.inject(MatDialog).open(dialog, { data });
    void ref;
    await new Promise((resolve) => setTimeout(resolve, 20));
    const input = document.querySelector(selector) as HTMLInputElement;
    input.value = '30/04/2025';
    input.dispatchEvent(new Event('input'));
    input.dispatchEvent(new Event('change'));
    await new Promise((resolve) => setTimeout(resolve, 20));
    input.value = '30/0';
    input.dispatchEvent(new Event('input'));
    await new Promise((resolve) => setTimeout(resolve, 20));
    return input;
  }

  afterEach(() => TestBed.inject(MatDialog).closeAll());

  it('declare coverage keeps partly typed text', async () => {
    const input = await typeInto(
      DeclareCoverageDialog,
      {
        bookId: 'a',
        base: 1,
        uid: 'u1',
        accounts: [{ uid: 'u1', id: 'Bank A', covered_through: null }],
      },
      'mat-dialog-content input',
    );
    expect(input.value).toBe('30/0');
  });

  it('close account keeps partly typed text', async () => {
    const input = await typeInto(
      CloseAccountDialog,
      { account: { closed: false, account_id: 'Bank A' } },
      'mat-dialog-content input',
    );
    expect(input.value).toBe('30/0');
  });

  it('declare coverage starts the day after the chosen account is covered to', async () => {
    const ref = TestBed.inject(MatDialog).open(DeclareCoverageDialog, {
      data: {
        bookId: 'a',
        base: 1,
        uid: 'u1',
        accounts: [
          { uid: 'u1', id: 'Bank A', covered_through: '2026-12-31' },
          { uid: 'u2', id: 'Bank B', covered_through: '2026-11-30' },
        ],
      },
    });
    const settle = () => new Promise((resolve) => setTimeout(resolve, 20));
    await settle();
    expect(ref.componentInstance['start']()).toBe('2027-01-01');
    expect(document.querySelector('.covered')?.textContent).toContain('Covered to 31/12/2026');
    ref.componentInstance['choose']('u2');
    await settle();
    expect(ref.componentInstance['start']()).toBe('2026-12-01');

    ref.componentInstance['end'].set('2026-12-31');
    ref.componentInstance['save'](false);
    const request = TestBed.inject(HttpTestingController).expectOne(
      '/api/books/a/accounts/u2/coverage',
    );
    expect(request.request.body).toEqual({
      base_update: 1,
      start: '2026-12-01',
      end: '2026-12-31',
      confirm: false,
    });
  });
});
