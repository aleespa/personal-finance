import { BreakpointObserver } from '@angular/cdk/layout';
import { DatePipe } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  computed,
  inject,
  linkedSignal,
  signal,
} from '@angular/core';
import { takeUntilDestroyed, toSignal } from '@angular/core/rxjs-interop';
import { MatButtonModule } from '@angular/material/button';
import { MatDialog } from '@angular/material/dialog';
import { MatDividerModule } from '@angular/material/divider';
import { MatIconModule, MatIconRegistry } from '@angular/material/icon';
import { MatListModule } from '@angular/material/list';
import { MatMenuModule } from '@angular/material/menu';
import { MatSelectModule } from '@angular/material/select';
import { MatSidenavModule } from '@angular/material/sidenav';
import { MatSnackBar } from '@angular/material/snack-bar';
import { MatToolbarModule } from '@angular/material/toolbar';
import { MatTooltipModule } from '@angular/material/tooltip';
import {
  NavigationEnd,
  Router,
  RouterLink,
  RouterLinkActive,
  RouterOutlet,
} from '@angular/router';
import { filter, map } from 'rxjs';

import { AuthService } from './core/auth.service';
import { BookService } from './core/book.service';
import { ThemeService } from './core/theme.service';
import { ChangePasswordDialog } from './shared/change-password.dialog';
import { errorMessage } from './shared/errors';

@Component({
  selector: 'app-root',
  imports: [
    DatePipe,
    MatButtonModule,
    MatDividerModule,
    MatIconModule,
    MatListModule,
    MatMenuModule,
    MatSelectModule,
    MatSidenavModule,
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
  protected readonly auth = inject(AuthService);
  protected readonly books = inject(BookService);
  private readonly dialog = inject(MatDialog);
  private readonly router = inject(Router);
  private readonly snackBar = inject(MatSnackBar);
  protected readonly theme = inject(ThemeService);

  protected readonly dashboardPages = [
    { path: 'overview', label: 'Overview' },
    { path: 'banks', label: 'Banks' },
    { path: 'accounts', label: 'Accounts' },
    { path: 'investments', label: 'Investments', holdingsOnly: true },
  ];

  /** Narrow screens: the side menu is an overlay behind the toolbar's menu button. */
  protected readonly narrow = toSignal(
    inject(BreakpointObserver)
      .observe('(max-width: 899px)')
      .pipe(map((state) => state.matches)),
    { initialValue: false },
  );
  protected readonly navOpen = linkedSignal(() => !this.narrow());

  protected readonly dashboardOpen = signal(false);
  protected readonly manageOpen = signal(false);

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

  protected changePassword(username: string): void {
    this.dialog
      .open<ChangePasswordDialog, string, true>(ChangePasswordDialog, { data: username })
      .afterClosed()
      .subscribe((changed) => {
        if (changed) {
          this.snackBar.open('Password changed. Your other sessions were signed out.', 'OK', {
            duration: 6000,
          });
        }
      });
  }

  /** Choosing a page closes the overlay menu. */
  protected closeIfOver(): void {
    if (this.narrow()) {
      this.navOpen.set(false);
    }
  }

  /** Expands the group holding the page being shown; other groups keep their state. */
  private expandActiveGroup(url: string): void {
    const segments = this.router.parseUrl(url).root.children['primary']?.segments ?? [];
    if (segments[0]?.path !== 'books' || segments.length < 3) {
      return;
    }
    const section = segments[2].path;
    if (section === 'manage') {
      this.manageOpen.set(true);
    } else if (['overview', 'banks', 'accounts', 'investments'].includes(section)) {
      this.dashboardOpen.set(true);
    }
  }

  constructor() {
    this.expandActiveGroup(this.router.url);
    this.router.events
      .pipe(
        filter((event): event is NavigationEnd => event instanceof NavigationEnd),
        takeUntilDestroyed(),
      )
      .subscribe((event) => this.expandActiveGroup(event.urlAfterRedirects));
    // index.html loads the Material Symbols font.
    inject(MatIconRegistry).setDefaultFontSetClass('material-symbols-outlined');
  }
}
