import { TestBed } from '@angular/core/testing';
import { MatDialog } from '@angular/material/dialog';
import { ActivatedRouteSnapshot, RouterStateSnapshot } from '@angular/router';
import { Observable, firstValueFrom, of } from 'rxjs';

import { unsavedChangesGuard } from './unsaved-changes.guard';

describe('unsavedChangesGuard', () => {
  function run(unsaved: boolean, answer?: boolean) {
    const open = vi.fn().mockReturnValue({ afterClosed: () => of(answer) });
    TestBed.configureTestingModule({ providers: [{ provide: MatDialog, useValue: { open } }] });
    const result = TestBed.runInInjectionContext(() =>
      unsavedChangesGuard(
        { hasUnsavedChanges: () => unsaved },
        {} as ActivatedRouteSnapshot,
        {} as RouterStateSnapshot,
        {} as RouterStateSnapshot,
      ),
    );
    return { open, result: firstValueFrom(result as Observable<boolean>) };
  }

  it('lets the user leave without asking when nothing is unsaved', async () => {
    const { open, result } = run(false);
    expect(await result).toBe(true);
    expect(open).not.toHaveBeenCalled();
  });

  it('asks when there are unsaved changes and follows the answer', async () => {
    const stay = run(true, undefined);
    expect(await stay.result).toBe(false);
    expect(stay.open.mock.calls[0][1].data.message).toBe(
      'You have unsaved changes. Leave without saving?',
    );
  });

  it('leaves when confirmed', async () => {
    expect(await run(true, true).result).toBe(true);
  });
});
