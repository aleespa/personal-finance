import { ChangeDetectionStrategy, Component } from '@angular/core';

@Component({
  selector: 'app-tickers-page',
  template: '<h1>Tickers</h1>',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class TickersPage {}
