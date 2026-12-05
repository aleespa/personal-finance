import { HttpErrorResponse } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MAT_DIALOG_DATA, MatDialogModule, MatDialogRef } from '@angular/material/dialog';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatDatepickerModule } from '@angular/material/datepicker';
import { MatInputModule } from '@angular/material/input';
import { MatSelectModule } from '@angular/material/select';

import { ApiService } from '../../core/api.service';
import { BankColorPickerComponent } from '../../shared/bank-color-picker.component';
import { BANK_PALETTE } from '../../shared/chart-theme';
import {
  ACCOUNT_TYPES,
  AccountIn,
  AccountOut,
  BankOut,
  CURRENCIES,
  FieldError,
  STALE_MESSAGE,
} from '../../core/models';
import { parseIsoDate, toIsoDate } from '../../shared/dates';
import { DateTextCheck } from '../../shared/date-text-check.directive';
import { provideDayFirstDateAdapter } from '../../shared/day-first-date-adapter';
import { errorMessage } from '../../shared/errors';

export interface AccountFormData {
  bookId: string;
  base: number | null;
  /** Absent when adding. */
  account?: AccountOut;
}

function isAccountField(error: FieldError): boolean {
  return error.loc.length === 3 && error.loc[0] === 'body' && error.loc[1] === 'account';
}

function isNewBankField(error: FieldError): boolean {
  return error.loc.length === 4 && error.loc[0] === 'body' && error.loc[1] === 'account'
    && error.loc[2] === 'new_bank';
}

/** The bank select's value for "create a new bank". */
const NEW_BANK = '__new__';

/** Mirrors books/banks.default_color: the first palette colour no bank uses (Holdings aside). */
export function defaultBankColor(banks: readonly BankOut[]): string {
  const own = banks.filter((b) => !b.holdings);
  const used = new Set(own.map((b) => b.color.toLowerCase()));
  return BANK_PALETTE.find((c) => !used.has(c)) ?? BANK_PALETTE[own.length % BANK_PALETTE.length];
}

/** Closes with `true` after a save, `'reload'` when the Book changed, else undefined. */
@Component({
  selector: 'app-account-form-dialog',
  imports: [
    BankColorPickerComponent,
    MatButtonModule,
    MatDialogModule,
    MatFormFieldModule,
    MatInputModule,
    MatSelectModule,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <h2 mat-dialog-title>{{ data.account ? 'Edit account' : 'Add account' }}</h2>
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
        <mat-label>Account id</mat-label>
        <input
          matInput
          name="account_id"
          autocomplete="off"
          [value]="accountId()"
          (input)="accountId.set(value($event))"
        />
      </mat-form-field>
      @for (message of fieldErrors()['account_id'] ?? []; track message) {
        <p class="error field-error">{{ message }}</p>
      }

      <mat-form-field>
        <mat-label>Bank</mat-label>
        <mat-select name="bank" [value]="bank()" (selectionChange)="bank.set($event.value)">
          <mat-option [value]="null">No bank</mat-option>
          @for (option of banks(); track option.bank_uid) {
            <mat-option [value]="option.bank_uid">{{ option.name }}</mat-option>
          }
          <mat-option [value]="newBank">New bank…</mat-option>
        </mat-select>
      </mat-form-field>
      @for (message of fieldErrors()['bank_uid'] ?? []; track message) {
        <p class="error field-error">{{ message }}</p>
      }
      @if (bank() === newBank) {
        <mat-form-field>
          <mat-label>New bank name</mat-label>
          <input
            matInput
            name="new_bank_name"
            autocomplete="off"
            [value]="newBankName()"
            (input)="newBankName.set(value($event))"
          />
        </mat-form-field>
        @for (message of newBankErrors()['name'] ?? []; track message) {
          <p class="error new-bank-error">{{ message }}</p>
        }
        <div class="new-bank-color">
          <span class="label">Colour</span>
          <app-bank-color-picker [(value)]="newBankColor" />
        </div>
        @for (message of newBankErrors()['color'] ?? []; track message) {
          <p class="error new-bank-error">{{ message }}</p>
        }
      }

      <mat-form-field>
        <mat-label>Account number</mat-label>
        <input
          matInput
          name="account_number"
          autocomplete="off"
          [value]="accountNumber()"
          (input)="accountNumber.set(value($event))"
        />
      </mat-form-field>
      @for (message of fieldErrors()['account_number'] ?? []; track message) {
        <p class="error field-error">{{ message }}</p>
      }

      <mat-form-field>
        <mat-label>Type</mat-label>
        <mat-select name="type" [value]="type()" (selectionChange)="type.set($event.value)">
          @for (option of types; track option) {
            <mat-option [value]="option">{{ option }}</mat-option>
          }
        </mat-select>
      </mat-form-field>
      @for (message of fieldErrors()['type'] ?? []; track message) {
        <p class="error field-error">{{ message }}</p>
      }

      <mat-form-field>
        <mat-label>Currency</mat-label>
        <mat-select
          name="currency"
          [value]="currency()"
          (selectionChange)="currency.set($event.value)"
        >
          @for (option of currencies; track option) {
            <mat-option [value]="option">{{ option }}</mat-option>
          }
        </mat-select>
      </mat-form-field>
      @for (message of fieldErrors()['currency'] ?? []; track message) {
        <p class="error field-error">{{ message }}</p>
      }
    </mat-dialog-content>
    <mat-dialog-actions align="end">
      <button matButton type="button" mat-dialog-close>Cancel</button>
      <button matButton="filled" type="button" class="save" [disabled]="saving()" (click)="save()">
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
    .new-bank-color {
      display: flex;
      flex-direction: column;
      gap: 8px;
      margin-bottom: 16px;
    }
    .new-bank-color .label {
      font: var(--mat-sys-body-small);
      color: var(--mat-sys-on-surface-variant);
    }
  `,
})
export class AccountFormDialog {
  protected readonly data = inject<AccountFormData>(MAT_DIALOG_DATA);
  protected readonly dialogRef =
    inject<MatDialogRef<AccountFormDialog, true | 'reload'>>(MatDialogRef);
  private readonly api = inject(ApiService);

  protected readonly types = ACCOUNT_TYPES;
  protected readonly currencies = CURRENCIES;

  protected readonly accountId = signal(this.data.account?.account_id ?? '');
  protected readonly newBank = NEW_BANK;
  /** Open banks the account can join (not Holdings), loaded when the dialog opens. */
  protected readonly banks = signal<BankOut[]>([]);
  /** A bank uid, null for no bank, or NEW_BANK. */
  protected readonly bank = signal<string | null>(this.data.account?.bank_uid ?? null);
  protected readonly newBankName = signal('');
  protected readonly newBankColor = signal<string>(BANK_PALETTE[0]);
  protected readonly accountNumber = signal(this.data.account?.account_number ?? '');
  protected readonly type = signal<string>(this.data.account?.type ?? ACCOUNT_TYPES[0]);
  protected readonly currency = signal<string>(this.data.account?.currency ?? CURRENCIES[0]);

  protected readonly saving = signal(false);
  protected readonly stale = signal<string | null>(null);
  private readonly errors = signal<FieldError[]>([]);
  private readonly otherError = signal<string | null>(null);

  protected readonly fieldErrors = computed(() => {
    const byField: Record<string, string[]> = {};
    for (const error of this.errors().filter(isAccountField)) {
      (byField[String(error.loc[2])] ??= []).push(error.msg);
    }
    return byField;
  });

  protected readonly newBankErrors = computed(() => {
    const byField: Record<string, string[]> = {};
    for (const error of this.errors().filter(isNewBankField)) {
      (byField[String(error.loc[3])] ??= []).push(error.msg);
    }
    return byField;
  });

  protected readonly formErrors = computed(() => {
    const messages = this.errors()
      .filter((e) => !isAccountField(e) && !isNewBankField(e))
      .map((e) => e.msg);
    const other = this.otherError();
    return other ? [...messages, other] : messages;
  });

  constructor() {
    this.api.listBanks(this.data.bookId).subscribe({
      next: (list) => {
        this.banks.set(list.banks.filter((b) => !b.holdings));
        this.newBankColor.set(defaultBankColor(list.banks));
      },
      error: (error: unknown) => this.otherError.set(errorMessage(error)),
    });
  }

  protected value(event: Event): string {
    return (event.target as HTMLInputElement).value;
  }

  protected save(): void {
    const existing = this.data.account;
    const account: AccountIn = {
      account_id: this.accountId().trim(),
      bank_uid: this.bank() === NEW_BANK ? null : this.bank(),
      ...(this.bank() === NEW_BANK
        ? { new_bank: { name: this.newBankName().trim(), color: this.newBankColor() } }
        : {}),
      account_number: this.accountNumber().trim() || null,
      type: this.type(),
      currency: this.currency(),
      closed: existing?.closed ?? false,
      closed_date: existing?.closed_date ?? null,
    };
    this.errors.set([]);
    this.otherError.set(null);
    this.stale.set(null);
    this.saving.set(true);
    const request = existing
      ? this.api.editAccount(this.data.bookId, existing.uid, this.data.base, account)
      : this.api.addAccount(this.data.bookId, this.data.base, account);
    request.subscribe({
      next: () => this.dialogRef.close(true),
      error: (error: unknown) => {
        this.saving.set(false);
        const http = error instanceof HttpErrorResponse ? error : null;
        const detail = (http?.error as { detail?: unknown } | null)?.detail;
        if (http?.status === 422 && Array.isArray(detail)) {
          this.errors.set(detail as FieldError[]);
        } else if (http?.status === 409 && detail === STALE_MESSAGE) {
          this.stale.set(STALE_MESSAGE);
        } else {
          this.otherError.set(errorMessage(error));
        }
      },
    });
  }
}

export interface CloseAccountData {
  account: AccountOut;
}

export interface CloseAccountResult {
  closed: boolean;
  closed_date: string | null;
}

/** Closes or reopens an account; closes with the new state, or undefined when cancelled. */
@Component({
  selector: 'app-close-account-dialog',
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
    <h2 mat-dialog-title>
      {{ data.account.closed ? 'Reopen' : 'Close' }} {{ data.account.account_id }}?
    </h2>
    <mat-dialog-content>
      @if (data.account.closed) {
        <p>The account becomes active again.</p>
      } @else {
        <mat-form-field>
          <mat-label>Closed date (optional)</mat-label>
          <input
            matInput
            name="closed_date"
            pfDateText
            (invalidChange)="dateBad.set($event)"
            placeholder="dd/mm/yyyy"
            [matDatepicker]="picker"
            [value]="dateValue()"
            (dateChange)="
              dateBad() && !$event.value ? null : date.set($event.value ? iso($event.value) : '')
            "
          />
          <mat-datepicker-toggle matIconSuffix [for]="picker" />
          <mat-datepicker #picker />
          <mat-error>Enter a date as dd/mm/yyyy.</mat-error>
          <mat-hint>Leave blank to close at the last entry.</mat-hint>
        </mat-form-field>
      }
    </mat-dialog-content>
    <mat-dialog-actions align="end">
      <button matButton type="button" mat-dialog-close>Cancel</button>
      <button
        matButton="filled"
        type="button"
        class="confirm"
        [disabled]="dateBad()"
        (click)="confirm()"
      >
        {{ data.account.closed ? 'Reopen' : 'Close account' }}
      </button>
    </mat-dialog-actions>
  `,
})
export class CloseAccountDialog {
  protected readonly data = inject<CloseAccountData>(MAT_DIALOG_DATA);
  private readonly dialogRef =
    inject<MatDialogRef<CloseAccountDialog, CloseAccountResult>>(MatDialogRef);
  protected readonly date = signal('');
  // Stable Date: a new one per change detection would rewrite the typed text.
  protected readonly dateValue = computed(() => (this.date() ? this.parse(this.date()) : null));
  protected readonly dateBad = signal(false);
  protected readonly parse = parseIsoDate;
  protected readonly iso = toIsoDate;

  protected confirm(): void {
    if (this.data.account.closed) {
      this.dialogRef.close({ closed: false, closed_date: null });
    } else {
      this.dialogRef.close({ closed: true, closed_date: this.date() || null });
    }
  }
}
