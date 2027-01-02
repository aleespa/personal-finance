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
import { MatSelectModule } from '@angular/material/select';

import { ApiService } from '../../core/api.service';
import { FieldError, STALE_MESSAGE } from '../../core/models';
import { ConfirmDialog } from '../../shared/confirm-dialog.component';
import { nextIsoDay, parseIsoDate, toIsoDate } from '../../shared/dates';
import { DateTextCheck } from '../../shared/date-text-check.directive';
import { provideDayFirstDateAdapter } from '../../shared/day-first-date-adapter';
import { confirmationNeeded, errorMessage, fieldErrors, isStale } from '../../shared/errors';
import { formatDmy } from '../../shared/format';

export interface CoverageAccount {
  uid: string;
  id: string;
  covered_through: string | null;
}

export interface DeclareCoverageData {
  bookId: string;
  base: number | null;
  /** The accounts to choose from; with only one there is nothing to choose. */
  accounts: CoverageAccount[];
  /** The account chosen at first, null for none. */
  uid: string | null;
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
    MatSelectModule,
  ],
  providers: [provideDayFirstDateAdapter()],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <h2 mat-dialog-title>
      Declare coverage{{ data.accounts.length === 1 ? ' for ' + data.accounts[0].id : '' }}
    </h2>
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
      @if (data.accounts.length > 1) {
        <mat-form-field subscriptSizing="dynamic" class="account">
          <mat-label>Account</mat-label>
          <mat-select [value]="uid()" (valueChange)="choose($event)">
            @for (a of data.accounts; track a.uid) {
              <mat-option [value]="a.uid">{{ a.id }}</mat-option>
            }
          </mat-select>
        </mat-form-field>
      }
      @if (account()?.covered_through; as through) {
        <p class="covered">Covered to {{ dmy(through) }}</p>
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
        [disabled]="saving() || !account() || !start() || !end() || startBad() || endBad()"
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
    /* Room for the outlined field's floating label. */
    .account {
      margin-top: 8px;
    }
    .covered {
      margin: 4px 0 16px;
      color: var(--mat-sys-on-surface-variant);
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

  protected readonly uid = signal(
    this.data.accounts.length === 1 ? this.data.accounts[0].uid : this.data.uid,
  );
  protected readonly account = computed(() => this.data.accounts.find((a) => a.uid === this.uid()));
  /** Starts the day after the account's coverage, so declaring carries on from it. */
  protected readonly start = signal(this.nextStart());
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

  protected readonly dmy = formatDmy;

  protected choose(uid: string): void {
    this.uid.set(uid);
    this.start.set(this.nextStart());
    this.startBad.set(false);
    this.errors.set([]);
  }

  private nextStart(): string {
    const through = this.account()?.covered_through;
    return through ? nextIsoDay(through) : '';
  }

  protected iso(date: Date | null): string {
    return date ? toIsoDate(date) : '';
  }

  protected save(confirm: boolean): void {
    const account = this.account();
    if (!account) {
      return;
    }
    this.errors.set([]);
    this.otherError.set(null);
    this.stale.set(null);
    this.saving.set(true);
    this.api
      .declareCoverage(
        this.data.bookId,
        account.uid,
        this.data.base,
        this.start(),
        this.end(),
        confirm,
      )
      .subscribe({
        next: () => this.dialogRef.close(true),
        error: (error: unknown) => {
          this.saving.set(false);
          const problems = fieldErrors(error);
          const question = confirm ? null : confirmationNeeded(error);
          if (problems) {
            this.errors.set(problems);
          } else if (isStale(error)) {
            this.stale.set(STALE_MESSAGE);
          } else if (question !== null) {
            this.dialog
              .open(ConfirmDialog, {
                data: {
                  title: `Replace coverage for ${account.id}?`,
                  message: question,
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
