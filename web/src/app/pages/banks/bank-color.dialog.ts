import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';

import { ApiService } from '../../core/api.service';
import { BankColorPickerComponent } from '../../shared/bank-color-picker.component';
import { errorMessage } from '../../shared/errors';

export interface BankColorDialogData {
  bookId: string;
  bankUid: string;
  base: number | null;
  name: string;
  color: string;
}

/** Changes a bank's colour; closes with true once saved. */
@Component({
  selector: 'app-bank-color-dialog',
  imports: [BankColorPickerComponent, MatButtonModule, MatDialogModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <h2 mat-dialog-title>Colour of {{ data.name }}</h2>
    <mat-dialog-content>
      <app-bank-color-picker [(value)]="color" />
      @if (error(); as message) {
        <p class="error" role="alert">{{ message }}</p>
      }
    </mat-dialog-content>
    <mat-dialog-actions align="end">
      <button matButton mat-dialog-close>Cancel</button>
      <button
        matButton="filled"
        class="save"
        [disabled]="saving() || color().toLowerCase() === data.color.toLowerCase()"
        (click)="save()"
      >
        Save
      </button>
    </mat-dialog-actions>
  `,
  styles: '.error { color: var(--mat-sys-error); margin: 12px 0 0; }',
})
export class BankColorDialog {
  protected readonly data = inject<BankColorDialogData>(MAT_DIALOG_DATA);
  private readonly dialogRef = inject<MatDialogRef<BankColorDialog, boolean>>(MatDialogRef);
  private readonly api = inject(ApiService);

  protected readonly color = signal(this.data.color);
  protected readonly error = signal<string | null>(null);
  protected readonly saving = signal(false);

  protected save(): void {
    this.saving.set(true);
    this.error.set(null);
    this.api
      .editBank(this.data.bookId, this.data.bankUid, this.data.base, { color: this.color() })
      .subscribe({
        next: () => this.dialogRef.close(true),
        error: (error) => {
          this.saving.set(false);
          this.error.set(errorMessage(error));
        },
      });
  }
}
