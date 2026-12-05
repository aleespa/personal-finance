import { Component, signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';

import { BankColorPickerComponent } from './bank-color-picker.component';
import { BANK_PALETTE } from './chart-theme';

@Component({
  imports: [BankColorPickerComponent],
  template: `<app-bank-color-picker [(value)]="color" />`,
})
class Host {
  readonly color = signal('#123456');
}

describe('BankColorPickerComponent', () => {
  it('picker: clicking a palette swatch sets value; the native input sets value', async () => {
    const fixture = TestBed.createComponent(Host);
    fixture.detectChanges();
    const el = fixture.nativeElement as HTMLElement;
    const swatches = el.querySelectorAll<HTMLButtonElement>('button.swatch');
    expect(swatches.length).toBe(8);
    swatches[2].click();
    expect(fixture.componentInstance.color()).toBe(BANK_PALETTE[2]);
    fixture.detectChanges();
    expect(swatches[2].getAttribute('aria-pressed')).toBe('true');

    const input = el.querySelector<HTMLInputElement>('input[type=color]')!;
    input.value = '#abcdef';
    input.dispatchEvent(new Event('input'));
    expect(fixture.componentInstance.color()).toBe('#abcdef');
  });
});
