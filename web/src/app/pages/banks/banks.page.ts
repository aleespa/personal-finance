import { ChangeDetectionStrategy, Component } from '@angular/core';

import { BanksCardComponent } from './banks-card.component';

/** The Book's banks: balances, accounts and colours (editable on the latest version). */
@Component({
  selector: 'app-banks-page',
  imports: [BanksCardComponent],
  template: `<app-banks-card />`,
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class BanksPage {}
