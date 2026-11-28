import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';

export interface NameDialogData {
  title: string;
  label: string;
  confirmLabel: string;
}

/** Asks for a name; closes with the trimmed name, or undefined when cancelled. */
@Component({
  selector: 'app-name-dialog',
  imports: [MatButtonModule, MatDialogModule, MatFormFieldModule, MatInputModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <h2 mat-dialog-title>{{ data.title }}</h2>
    <mat-dialog-content>
      <mat-form-field class="name-field">
        <mat-label>{{ data.label }}</mat-label>
        <input
          matInput
          autocomplete="off"
          [value]="name()"
          (input)="name.set($any($event.target).value)"
          (keydown.enter)="name().trim() && dialogRef.close(name().trim())"
        />
      </mat-form-field>
    </mat-dialog-content>
    <mat-dialog-actions align="end">
      <button matButton mat-dialog-close>Cancel</button>
      <button
        matButton="filled"
        class="confirm"
        [mat-dialog-close]="name().trim()"
        [disabled]="!name().trim()"
      >
        {{ data.confirmLabel }}
      </button>
    </mat-dialog-actions>
  `,
  styles: '.name-field { width: 100%; }',
})
export class NameDialog {
  protected readonly data = inject<NameDialogData>(MAT_DIALOG_DATA);
  protected readonly dialogRef = inject<MatDialogRef<NameDialog, string>>(MatDialogRef);
  protected readonly name = signal('');
}
