import { provideHttpClient } from '@angular/common/http';
import { provideHttpClientTesting } from '@angular/common/http/testing';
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
      { bookId: 'a', base: 1, uid: 'u1', accountId: 'Bank A' },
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
});
