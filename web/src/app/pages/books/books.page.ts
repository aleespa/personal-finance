import { ChangeDetectionStrategy, Component } from '@angular/core';

/** Placeholder until the Books list lands. */
@Component({
  selector: 'app-books-page',
  template: '<h1>Books</h1>',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class BooksPage {}
