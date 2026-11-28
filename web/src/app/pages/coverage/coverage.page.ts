import { ChangeDetectionStrategy, Component } from '@angular/core';

@Component({
  selector: 'app-coverage-page',
  template: '<h1>Coverage</h1>',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class CoveragePage {}
