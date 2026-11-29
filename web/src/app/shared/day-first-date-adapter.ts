import { Injectable } from '@angular/core';
import { DateAdapter, NativeDateAdapter, provideNativeDateAdapter } from '@angular/material/core';

/**
 * The native adapter reads typed dates with `Date.parse`, which takes 05/01/2026 as the 1st of
 * May. This one reads day first (dd/mm/yyyy, with `/`, `.` or `-`) and ISO (yyyy-mm-dd), and
 * rejects anything else, as the workbooks and the importers do.
 */
@Injectable()
export class DayFirstDateAdapter extends NativeDateAdapter {
  constructor() {
    super();
  }

  override parse(value: unknown): Date | null {
    if (typeof value !== 'string') {
      return super.parse(value);
    }
    const text = value.trim();
    if (!text) {
      return null;
    }
    const dmy = /^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})$/.exec(text);
    const iso = /^(\d{4})-(\d{1,2})-(\d{1,2})$/.exec(text);
    const parts = dmy ? [+dmy[3], +dmy[2], +dmy[1]] : iso ? [+iso[1], +iso[2], +iso[3]] : null;
    if (!parts) {
      return this.invalid();
    }
    const [year, month, day] = parts as [number, number, number];
    const date = new Date(year, month - 1, day);
    const real =
      date.getFullYear() === year && date.getMonth() === month - 1 && date.getDate() === day;
    return real ? date : this.invalid();
  }
}

/** Provides the date adapter for a component with datepickers (the locale comes from the app). */
export function provideDayFirstDateAdapter() {
  return [provideNativeDateAdapter(), { provide: DateAdapter, useClass: DayFirstDateAdapter }];
}
