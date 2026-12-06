import { ChangeDetectionStrategy, Component } from '@angular/core';

import { BankCardsComponent } from './bank-cards.component';

/** The Book's banks: balances, accounts and colours (editable on the latest version). */
@Component({
  selector: 'app-banks-page',
  imports: [BankCardsComponent],
  template: `<app-bank-cards />`,
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class BanksPage {}
