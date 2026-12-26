import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  afterNextRender,
  inject,
  signal,
  viewChild,
} from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { ActivatedRoute, Router } from '@angular/router';

import { AuthService } from '../../core/auth.service';
import { errorMessage } from '../../shared/errors';

@Component({
  selector: 'app-login-page',
  imports: [MatButtonModule, MatCardModule, MatFormFieldModule, MatInputModule],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <mat-card class="login" appearance="outlined">
      <h1>Sign in</h1>
      <form (submit)="submit($event, username.value, password.value)">
        <mat-form-field>
          <mat-label>Username</mat-label>
          <input
            matInput
            #username
            name="username"
            autocomplete="username"
            autocapitalize="none"
            spellcheck="false"
            required
          />
        </mat-form-field>
        <mat-form-field>
          <mat-label>Password</mat-label>
          <input
            matInput
            #password
            name="password"
            type="password"
            autocomplete="current-password"
            required
          />
        </mat-form-field>
        @if (error(); as message) {
          <p class="error" role="alert">{{ message }}</p>
        }
        <button matButton="filled" type="submit" [disabled]="busy()">Sign in</button>
      </form>
    </mat-card>
  `,
  styles: `
    .login {
      max-width: 400px;
      margin: 10vh auto 0;
      padding: 32px;
    }
    h1 {
      margin: 0 0 24px;
      font: var(--mat-sys-headline-small);
    }
    form {
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    .error {
      margin: 0 0 8px;
      color: var(--mat-sys-error);
    }
  `,
})
export class LoginPage {
  private readonly auth = inject(AuthService);
  private readonly router = inject(Router);
  private readonly route = inject(ActivatedRoute);
  private readonly usernameField = viewChild.required<ElementRef<HTMLInputElement>>('username');

  protected readonly busy = signal(false);
  protected readonly error = signal<string | null>(null);

  constructor() {
    afterNextRender(() => this.usernameField().nativeElement.focus());
  }

  // The fields are read on submit: browsers may fill them in without input events.
  protected submit(event: Event, username: string, password: string): void {
    event.preventDefault();
    this.busy.set(true);
    this.error.set(null);
    this.auth.signIn(username, password).subscribe({
      // The router only opens the app's own pages, so `next` can't lead elsewhere.
      next: () =>
        void this.router.navigateByUrl(this.route.snapshot.queryParamMap.get('next') ?? '/books'),
      error: (error: unknown) => {
        this.busy.set(false);
        this.error.set(errorMessage(error));
      },
    });
  }
}
