import { Component } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { MatDatepickerModule } from '@angular/material/datepicker';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';

import { DateTextCheck } from './date-text-check.directive';

const DATE_TEXT_ERROR = 'Enter a date as dd/mm/yyyy.';
import { provideDayFirstDateAdapter } from './day-first-date-adapter';

@Component({
  imports: [DateTextCheck, MatDatepickerModule, MatFormFieldModule, MatInputModule],
  providers: [provideDayFirstDateAdapter()],
  template: `
    <mat-form-field>
      <input matInput pfDateText [matDatepicker]="p" />
      <mat-datepicker #p />
      <mat-error>${DATE_TEXT_ERROR}</mat-error>
    </mat-form-field>
  `,
})
class Host {}

describe('DateTextCheck', () => {
  async function type(text: string) {
    const fixture = TestBed.createComponent(Host);
    fixture.detectChanges();
    const input = fixture.nativeElement.querySelector('input') as HTMLInputElement;
    input.value = text;
    input.dispatchEvent(new Event('input'));
    input.dispatchEvent(new Event('change'));
    fixture.detectChanges();
    await fixture.whenStable();
    fixture.detectChanges();
    return fixture.nativeElement as HTMLElement;
  }

  it('shows the error for text that is not a date', async () => {
    const el = await type('31/02/2026');
    expect(el.querySelector('mat-error')?.textContent).toContain(DATE_TEXT_ERROR);
  });

  it('waits for blur or change before showing the error', async () => {
    const fixture = TestBed.createComponent(Host);
    fixture.detectChanges();
    const input = fixture.nativeElement.querySelector('input') as HTMLInputElement;
    input.value = '31/02/2026';
    input.dispatchEvent(new Event('input'));
    fixture.detectChanges();
    await fixture.whenStable();
    expect(fixture.nativeElement.querySelector('mat-error')).toBeNull();
    input.dispatchEvent(new Event('blur'));
    fixture.detectChanges();
    await fixture.whenStable();
    expect(fixture.nativeElement.querySelector('mat-error')).not.toBeNull();
  });

  it('shows no error for a date or an empty box', async () => {
    expect((await type('05/01/2026')).querySelector('mat-error')).toBeNull();
    expect((await type('')).querySelector('mat-error')).toBeNull();
  });
});
