import { HttpErrorResponse } from '@angular/common/http';
import { Injectable, inject, signal } from '@angular/core';
import { MatDialog } from '@angular/material/dialog';
import { MatSnackBar } from '@angular/material/snack-bar';
import { Router } from '@angular/router';
import { Observable, catchError, finalize, map, of, shareReplay, tap, throwError } from 'rxjs';

import { SignInDialog } from '../shared/sign-in.dialog';
import { ApiService } from './api.service';
import { User } from './models';

/** Who is signed in. The session itself is a cookie that scripts can't read. */
@Injectable({ providedIn: 'root' })
export class AuthService {
  private readonly api = inject(ApiService);
  private readonly dialog = inject(MatDialog);
  private readonly router = inject(Router);
  private readonly snackBar = inject(MatSnackBar);

  readonly user = signal<User | null>(null);

  private askingAgain?: Observable<boolean>;

  /** Asks the server who is signed in; null when nobody is. */
  load(): Observable<User | null> {
    return this.api.me().pipe(
      catchError((error: unknown) =>
        error instanceof HttpErrorResponse && error.status === 401
          ? of(null)
          : throwError(() => error),
      ),
      tap((user) => this.user.set(user)),
    );
  }

  signIn(username: string, password: string): Observable<User> {
    return this.api.login(username, password).pipe(tap((user) => this.user.set(user)));
  }

  /**
   * The session ended while a page is open: asks for the password in a dialog, so nothing on the
   * page is lost. Requests that fail together share one dialog. Emits false when dismissed.
   */
  signInAgain(): Observable<boolean> {
    const user = this.user();
    if (!user) {
      void this.router.navigateByUrl('/login');
      return of(false);
    }
    this.askingAgain ??= this.dialog
      .open<SignInDialog, string, User>(SignInDialog, { data: user.username, disableClose: true })
      .afterClosed()
      .pipe(
        map((again) => {
          if (again) {
            this.user.set(again);
          } else {
            void this.router.navigateByUrl('/login');
          }
          return again !== undefined;
        }),
        finalize(() => (this.askingAgain = undefined)),
        shareReplay(1),
      );
    return this.askingAgain;
  }

  /** Leaves the page first, so an editor with unsaved changes can still ask. */
  async signOut(everywhere = false): Promise<void> {
    if (!(await this.router.navigateByUrl('/login'))) {
      return;
    }
    this.api.logout(everywhere).subscribe({
      next: () => this.user.set(null),
      error: (error: unknown) => {
        if (error instanceof HttpErrorResponse && error.status === 401) {
          this.user.set(null);
          return;
        }
        this.snackBar.open('Could not sign out. You are still signed in.', 'Close');
        void this.router.navigateByUrl('/books');
      },
    });
  }
}
