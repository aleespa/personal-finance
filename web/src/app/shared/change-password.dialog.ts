import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';

import { ApiService } from '../core/api.service';
import { errorMessage } from './errors';

/** Changes the signed-in user's password; closes with `true` once changed. */
@Component({
  selector: 'app-change-password-dialog',
  imports: [MatButtonModule, MatDialogModule, MatFormFieldModule, MatInputModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <h2 mat-dialog-title>Change password</h2>
    <form (submit)="submit($event, current.value, next.value, repeat.value)">
      <mat-dialog-content>
        <input type="text" autocomplete="username" [value]="username" hidden readonly />
        <mat-form-field class="field">
          <mat-label>Current password</mat-label>
          <input matInput #current type="password" autocomplete="current-password" required />
        </mat-form-field>
        <mat-form-field class="field">
          <mat-label>New password</mat-label>
          <input matInput #next type="password" autocomplete="new-password" required />
          <mat-hint>At least 12 characters</mat-hint>
        </mat-form-field>
        <mat-form-field class="field">
          <mat-label>Repeat new password</mat-label>
          <input matInput #repeat type="password" autocomplete="new-password" required />
        </mat-form-field>
        @if (error(); as message) {
          <p class="error" role="alert">{{ message }}</p>
        }
      </mat-dialog-content>
      <mat-dialog-actions align="end">
        <button matButton type="button" mat-dialog-close>Cancel</button>
        <button matButton="filled" type="submit" [disabled]="busy()">Change password</button>
      </mat-dialog-actions>
    </form>
  `,
  styles: `
    .field {
      width: 100%;
      margin-bottom: 8px;
    }
    .error {
      margin: 0;
      color: var(--mat-sys-error);
    }
  `,
})
export class ChangePasswordDialog {
  protected readonly username = inject<string>(MAT_DIALOG_DATA);
  private readonly dialogRef = inject<MatDialogRef<ChangePasswordDialog, true>>(MatDialogRef);
  private readonly api = inject(ApiService);
  protected readonly busy = signal(false);
  protected readonly error = signal<string | null>(null);

  protected submit(event: Event, current: string, next: string, repeat: string): void {
    event.preventDefault();
    if (next !== repeat) {
      this.error.set("The new passwords don't match.");
      return;
    }
    this.busy.set(true);
    this.error.set(null);
    this.api.changePassword(current, next).subscribe({
      next: () => this.dialogRef.close(true),
      error: (error: unknown) => {
        this.busy.set(false);
        this.error.set(errorMessage(error));
      },
    });
  }
}
