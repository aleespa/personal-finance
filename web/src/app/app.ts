import { DatePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule, MatIconRegistry } from '@angular/material/icon';
import { MatMenuModule } from '@angular/material/menu';
import { MatSelectModule } from '@angular/material/select';
import { MatSnackBar } from '@angular/material/snack-bar';
import { MatTabsModule } from '@angular/material/tabs';
import { MatToolbarModule } from '@angular/material/toolbar';
import { MatTooltipModule } from '@angular/material/tooltip';
import { Router, RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';

import { BookService } from './core/book.service';
import { ThemeService } from './core/theme.service';
import { errorMessage } from './shared/errors';

@Component({
  selector: 'app-root',
  imports: [
    DatePipe,
    MatButtonModule,
    MatIconModule,
    MatMenuModule,
    MatSelectModule,
    MatTabsModule,
    MatToolbarModule,
    MatTooltipModule,
    RouterLink,
    RouterLinkActive,
    RouterOutlet,
  ],
  templateUrl: './app.html',
  styleUrl: './app.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class App {
  protected readonly books = inject(BookService);
  private readonly router = inject(Router);
  private readonly snackBar = inject(MatSnackBar);
  protected readonly theme = inject(ThemeService);

  protected readonly tabs = [
    { path: 'overview', label: 'Overview' },
    { path: 'accounts', label: 'Accounts' },
    { path: 'investments', label: 'Investments', holdingsOnly: true },
    { path: 'transactions', label: 'Transactions' },
    { path: 'history', label: 'History' },
  ];

  /** Editing applies to the latest version, so the menu is hidden on a past one. */
  protected readonly canManage = computed(
    () => this.books.book() !== null && (this.books.meta() === null || this.books.isLatest()),
  );

  /** Versions the picker offers: every update that has not been undone. */
  protected readonly versions = computed(() =>
    (this.books.updates.hasValue() ? this.books.updates.value() : []).filter((u) => !u.undone),
  );

  /** Show the chosen version; the latest is the default, so it drops `v`. */
  protected selectVersion(seq: number): void {
    void this.router.navigate([], {
      queryParams: { v: seq === this.books.book()?.latest_update ? null : seq },
      queryParamsHandling: 'merge',
    });
  }

  /**
   * Drops `v` when the URL has one (the resolver then loads the latest);
   * otherwise the URL wouldn't change, so load the latest directly.
   */
  protected goToLatest(): void {
    const book = this.books.book();
    if (!book) {
      return;
    }
    const tree = this.router.parseUrl(this.router.url);
    if ('v' in tree.queryParams) {
      delete tree.queryParams['v'];
      void this.router.navigateByUrl(tree);
    } else {
      this.books.showLatest(book.id).subscribe({
        error: (error: unknown) =>
          this.snackBar.open(errorMessage(error) ?? 'Could not load the latest version.', 'Close'),
      });
    }
  }

  constructor() {
    // index.html loads the Material Symbols font.
    inject(MatIconRegistry).setDefaultFontSetClass('material-symbols-outlined');
  }
}
