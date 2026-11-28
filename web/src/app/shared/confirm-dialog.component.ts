import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MAT_DIALOG_DATA, MatDialogModule } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';

export interface ConfirmDialogData {
  title: string;
  message: string;
  confirmLabel: string;
  /** When set, the confirm button stays disabled until this exact text is typed. */
  requireText?: string;
}

/** Confirms an action; closes with `true` on confirm and undefined otherwise. */
@Component({
  selector: 'app-confirm-dialog',
  imports: [MatButtonModule, MatDialogModule, MatFormFieldModule, MatInputModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <h2 mat-dialog-title>{{ data.title }}</h2>
    <mat-dialog-content>
      <p>{{ data.message }}</p>
      @if (data.requireText !== undefined) {
        <mat-form-field class="confirm-field">
          <mat-label>Type "{{ data.requireText }}" to confirm</mat-label>
          <input matInput autocomplete="off" [value]="typed()" (input)="onInput($event)" />
        </mat-form-field>
      }
    </mat-dialog-content>
    <mat-dialog-actions align="end">
      <button matButton mat-dialog-close>Cancel</button>
      <button matButton="filled" class="confirm" [mat-dialog-close]="true" [disabled]="!allowed()">
        {{ data.confirmLabel }}
      </button>
    </mat-dialog-actions>
  `,
  styles: '.confirm-field { width: 100%; }',
})
export class ConfirmDialog {
  protected readonly data = inject<ConfirmDialogData>(MAT_DIALOG_DATA);
  protected readonly typed = signal('');
  protected readonly allowed = computed(
    () => this.data.requireText === undefined || this.typed() === this.data.requireText,
  );

  protected onInput(event: Event): void {
    this.typed.set((event.target as HTMLInputElement).value);
  }
}
