import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';

import { ApiService } from '../core/api.service';
import { User } from '../core/models';
import { errorMessage } from './errors';

/** Asks for the password again; closes with the user, or undefined when dismissed. */
@Component({
  selector: 'app-sign-in-dialog',
  imports: [MatButtonModule, MatDialogModule, MatFormFieldModule, MatInputModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <h2 mat-dialog-title>Sign in again</h2>
    <form (submit)="submit($event, password.value)">
      <mat-dialog-content>
        <p>Your session ended. Sign in to carry on where you were.</p>
        <input type="text" autocomplete="username" [value]="username" hidden readonly />
        <mat-form-field class="field">
          <mat-label>Password for {{ username }}</mat-label>
          <input matInput #password type="password" autocomplete="current-password" required />
        </mat-form-field>
        @if (error(); as message) {
          <p class="error" role="alert">{{ message }}</p>
        }
      </mat-dialog-content>
      <mat-dialog-actions align="end">
        <button matButton type="button" mat-dialog-close>Go to login</button>
        <button matButton="filled" type="submit" [disabled]="busy()">Sign in</button>
      </mat-dialog-actions>
    </form>
  `,
  styles: `
    .field {
      width: 100%;
    }
    .error {
      margin: 0;
      color: var(--mat-sys-error);
    }
  `,
})
export class SignInDialog {
  protected readonly username = inject<string>(MAT_DIALOG_DATA);
  private readonly dialogRef = inject<MatDialogRef<SignInDialog, User>>(MatDialogRef);
  private readonly api = inject(ApiService);
  protected readonly busy = signal(false);
  protected readonly error = signal<string | null>(null);

  protected submit(event: Event, password: string): void {
    event.preventDefault();
    this.busy.set(true);
    this.error.set(null);
    this.api.login(this.username, password).subscribe({
      next: (user) => this.dialogRef.close(user),
      error: (error: unknown) => {
        this.busy.set(false);
        this.error.set(errorMessage(error));
      },
    });
  }
}
