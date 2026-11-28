import { ChangeDetectionStrategy, Component } from '@angular/core';

@Component({
  selector: 'app-manage-accounts-page',
  template: '<h1>Accounts</h1>',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ManageAccountsPage {}
