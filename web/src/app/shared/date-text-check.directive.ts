import { Directive, Injector, inject, output, signal } from '@angular/core';
import { DateAdapter, ErrorStateMatcher } from '@angular/material/core';
import { MatInput } from '@angular/material/input';

/**
 * Put on a `matDatepicker` input that has no forms control. A typed date that can't be read
 * puts the field in its error state (the page shows a `mat-error`) and reports `invalid`, so the
 * page can keep the last good value and block saving instead of silently clearing it.
 */
@Directive({
  selector: 'input[pfDateText]',
  exportAs: 'pfDateText',
  providers: [{ provide: ErrorStateMatcher, useExisting: DateTextCheck }],
  host: {
    '(input)': 'check($any($event.target).value)',
    '(dateChange)': 'picked($any($event).value)',
  },
})
export class DateTextCheck implements ErrorStateMatcher {
  private readonly adapter = inject<DateAdapter<unknown>>(DateAdapter);

  // Looked up when needed: the input itself asks this class for its error matcher.
  private readonly injector = inject(Injector);

  readonly invalid = signal(false);
  readonly invalidChange = output<boolean>();

  isErrorState(): boolean {
    return this.invalid();
  }

  /** A date was chosen or typed correctly; an unreadable one reports null, which isn't a pick. */
  picked(date: unknown): void {
    if (date !== null) {
      this.set(false);
    }
  }

  check(text: string): void {
    const typed = (text ?? '').trim();
    let bad = false;
    if (typed) {
      const date = this.adapter.parse(typed, null);
      bad = date === null || !this.adapter.isValid(date);
    }
    this.set(bad);
  }

  private set(bad: boolean): void {
    if (bad !== this.invalid()) {
      this.invalid.set(bad);
      this.invalidChange.emit(bad);
      // Without a forms control the field only re-reads the error state when asked.
      this.injector.get(MatInput).updateErrorState();
    }
  }
}

export const DATE_TEXT_ERROR = 'Enter a date as dd/mm/yyyy.';
