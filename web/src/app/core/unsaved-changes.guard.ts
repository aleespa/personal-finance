import { DOCUMENT, DestroyRef, inject } from '@angular/core';
import { CanDeactivateFn } from '@angular/router';
import { MatDialog } from '@angular/material/dialog';
import { map, of } from 'rxjs';

import { ConfirmDialog } from '../shared/confirm-dialog.component';

/** Asks before leaving a page that has edits it hasn't saved. */
export const unsavedChangesGuard: CanDeactivateFn<{ hasUnsavedChanges(): boolean }> = (
  component,
) =>
  !component.hasUnsavedChanges()
    ? of(true)
    : inject(MatDialog)
        .open(ConfirmDialog, {
          data: {
            title: 'Unsaved changes',
            message: 'You have unsaved changes. Leave without saving?',
            confirmLabel: 'Leave',
          },
        })
        .afterClosed()
        .pipe(map((confirmed) => confirmed === true));

/** Has the browser ask before the tab is closed or reloaded with edits. Call in a constructor. */
export function warnBeforeUnload(hasUnsavedChanges: () => boolean): void {
  const window = inject(DOCUMENT).defaultView;
  const onBeforeUnload = (event: BeforeUnloadEvent) => {
    if (hasUnsavedChanges()) {
      event.preventDefault();
      event.returnValue = '';
    }
  };
  window?.addEventListener('beforeunload', onBeforeUnload);
  inject(DestroyRef).onDestroy(() => window?.removeEventListener('beforeunload', onBeforeUnload));
}
