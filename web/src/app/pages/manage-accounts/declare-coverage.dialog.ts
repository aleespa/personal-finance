import { HttpErrorResponse } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import {
  MAT_DIALOG_DATA,
  MatDialog,
  MatDialogModule,
  MatDialogRef,
} from '@angular/material/dialog';
import { MatDatepickerModule } from '@angular/material/datepicker';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';

import { ApiService } from '../../core/api.service';
import { FieldError, STALE_MESSAGE } from '../../core/models';
import { ConfirmDialog } from '../../shared/confirm-dialog.component';
import { parseIsoDate, toIsoDate } from '../../shared/dates';
import { DateTextCheck } from '../../shared/date-text-check.directive';
import { provideDayFirstDateAdapter } from '../../shared/day-first-date-adapter';
import { errorMessage } from '../../shared/errors';

export interface DeclareCoverageData {
  bookId: string;
  base: number | null;
  uid: string;
  accountId: string;
}

/** Closes with `true` after a save, `'reload'` when the Book changed, else undefined. */
@Component({
  selector: 'app-declare-coverage-dialog',
  imports: [
    DateTextCheck,
    MatButtonModule,
    MatDatepickerModule,
    MatDialogModule,
    MatFormFieldModule,
    MatInputModule,
  ],
  providers: [provideDayFirstDateAdapter()],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <h2 mat-dialog-title>Declare coverage for {{ data.accountId }}</h2>
    <mat-dialog-content class="form">
      @if (stale()) {
        <p class="error stale" role="alert">
          {{ stale() }}
          <button matButton type="button" class="reload" (click)="dialogRef.close('reload')">
            Reload
          </button>
        </p>
      }
      @for (message of formErrors(); track message) {
        <p class="error form-error" role="alert">{{ message }}</p>
      }
      <mat-form-field>
        <mat-label>Start</mat-label>
        <input
          matInput
          name="start"
          pfDateText
          (invalidChange)="startBad.set($event)"
          placeholder="dd/mm/yyyy"
          [matDatepicker]="startPicker"
          [value]="startDate()"
          (dateChange)="startBad() && !$event.value ? null : start.set(iso($event.value))"
        />
        <mat-datepicker-toggle matIconSuffix [for]="startPicker" />
        <mat-datepicker #startPicker />
        <mat-error>Enter a date as dd/mm/yyyy.</mat-error>
      </mat-form-field>
      @for (message of fieldErrors()['start'] ?? []; track message) {
        <p class="error field-error">{{ message }}</p>
      }
      <mat-form-field>
        <mat-label>End</mat-label>
        <input
          matInput
          name="end"
          pfDateText
          (invalidChange)="endBad.set($event)"
          placeholder="dd/mm/yyyy"
          [matDatepicker]="endPicker"
          [value]="endDate()"
          (dateChange)="endBad() && !$event.value ? null : end.set(iso($event.value))"
        />
        <mat-datepicker-toggle matIconSuffix [for]="endPicker" />
        <mat-datepicker #endPicker />
        <mat-error>Enter a date as dd/mm/yyyy.</mat-error>
      </mat-form-field>
      @for (message of fieldErrors()['end'] ?? []; track message) {
        <p class="error field-error">{{ message }}</p>
      }
    </mat-dialog-content>
    <mat-dialog-actions align="end">
      <button matButton type="button" mat-dialog-close>Cancel</button>
      <button
        matButton="filled"
        type="button"
        class="save"
        [disabled]="saving() || !start() || !end() || startBad() || endBad()"
        (click)="save(false)"
      >
        Save
      </button>
    </mat-dialog-actions>
  `,
  styles: `
    .form {
      display: flex;
      flex-direction: column;
      min-width: 320px;
    }
    .error {
      color: var(--mat-sys-error);
      margin: 0 0 8px;
    }
  `,
})
export class DeclareCoverageDialog {
  protected readonly data = inject<DeclareCoverageData>(MAT_DIALOG_DATA);
  protected readonly dialogRef =
    inject<MatDialogRef<DeclareCoverageDialog, true | 'reload'>>(MatDialogRef);
  private readonly api = inject(ApiService);
  private readonly dialog = inject(MatDialog);

  protected readonly start = signal('');
  protected readonly end = signal('');
  protected readonly startBad = signal(false);
  protected readonly endBad = signal(false);
  protected readonly saving = signal(false);
  protected readonly stale = signal<string | null>(null);
  private readonly errors = signal<FieldError[]>([]);
  private readonly otherError = signal<string | null>(null);

  protected readonly fieldErrors = computed(() => {
    const byField: Record<string, string[]> = {};
    for (const error of this.errors().filter((e) => e.loc.length === 2)) {
      (byField[String(error.loc[1])] ??= []).push(error.msg);
    }
    return byField;
  });

  protected readonly formErrors = computed(() => {
    const messages = this.errors()
      .filter((e) => e.loc.length !== 2)
      .map((e) => e.msg);
    const other = this.otherError();
    return other ? [...messages, other] : messages;
  });

  // Stable Date objects: a new one per change detection would rewrite the typed text.
  protected readonly startDate = computed(() => (this.start() ? parseIsoDate(this.start()) : null));
  protected readonly endDate = computed(() => (this.end() ? parseIsoDate(this.end()) : null));

  protected iso(date: Date | null): string {
    return date ? toIsoDate(date) : '';
  }

  protected save(confirm: boolean): void {
    this.errors.set([]);
    this.otherError.set(null);
    this.stale.set(null);
    this.saving.set(true);
    this.api
      .declareCoverage(
        this.data.bookId,
        this.data.uid,
        this.data.base,
        this.start(),
        this.end(),
        confirm,
      )
      .subscribe({
        next: () => this.dialogRef.close(true),
        error: (error: unknown) => {
          this.saving.set(false);
          const http = error instanceof HttpErrorResponse ? error : null;
          const detail = (http?.error as { detail?: unknown } | null)?.detail;
          if (http?.status === 422 && Array.isArray(detail)) {
            this.errors.set(detail as FieldError[]);
          } else if (http?.status === 409 && detail === STALE_MESSAGE) {
            this.stale.set(STALE_MESSAGE);
          } else if (http?.status === 409 && !confirm && typeof detail === 'string') {
            this.dialog
              .open(ConfirmDialog, {
                data: {
                  title: `Replace coverage for ${this.data.accountId}?`,
                  message: detail,
                  confirmLabel: 'Replace',
                },
              })
              .afterClosed()
              .subscribe((confirmed) => {
                if (confirmed === true) {
                  this.save(true);
                }
              });
          } else {
            this.otherError.set(errorMessage(error));
          }
        },
      });
  }
}
