import { ChangeDetectionStrategy, Component, model } from '@angular/core';

import { BANK_PALETTE } from './chart-theme';

/** Eight palette quick picks plus any colour from the native picker. */
@Component({
  selector: 'app-bank-color-picker',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="swatches" role="group" aria-label="Palette colours">
      @for (color of palette; track color) {
        <button
          type="button"
          class="swatch"
          [style.background]="color"
          [attr.aria-label]="'Use colour ' + color"
          [attr.aria-pressed]="value().toLowerCase() === color"
          (click)="value.set(color)"
        ></button>
      }
    </div>
    <label class="custom">
      <span>Any colour</span>
      <input type="color" [value]="value()" (input)="value.set($any($event.target).value)" />
    </label>
  `,
  styles: `
    :host { display: flex; flex-direction: column; gap: 12px; }
    .swatches { display: flex; flex-wrap: wrap; gap: 8px; }
    .swatch {
      width: 32px; height: 32px; border-radius: 50%; cursor: pointer;
      border: 2px solid var(--mat-sys-outline-variant);
    }
    .swatch[aria-pressed='true'] { outline: 3px solid var(--mat-sys-primary); outline-offset: 2px; }
    .custom { display: flex; align-items: center; gap: 8px; }
    .custom input { width: 48px; height: 32px; padding: 0; border: none; background: none; cursor: pointer; }
  `,
})
export class BankColorPickerComponent {
  readonly value = model.required<string>();
  protected readonly palette = BANK_PALETTE;
}
