import { inject } from '@angular/core';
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
