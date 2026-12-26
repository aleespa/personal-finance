import { HttpClient, provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { Component } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { MatDialog } from '@angular/material/dialog';
import { Router, provideRouter } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { Subject } from 'rxjs';

import { LoginPage } from '../pages/login/login.page';
import { authGuard } from './auth.guard';
import { authInterceptor } from './auth.interceptor';
import { AuthService } from './auth.service';
import { User } from './models';

@Component({ template: 'private' })
class PrivatePage {}

const ROBIN: User = { username: 'robin', can_run_importers: true };
const EXPIRED = { status: 401, statusText: 'Unauthorized' };

describe('signing in', () => {
  let http: HttpTestingController;
  let auth: AuthService;
  let router: Router;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideRouter([
          { path: 'login', component: LoginPage },
          { path: 'books', component: PrivatePage, canActivate: [authGuard] },
          { path: 'books/x', component: PrivatePage, canActivate: [authGuard] },
        ]),
        provideHttpClient(withInterceptors([authInterceptor])),
        provideHttpClientTesting(),
      ],
    });
    http = TestBed.inject(HttpTestingController);
    auth = TestBed.inject(AuthService);
    router = TestBed.inject(Router);
  });

  afterEach(() => http.verify());

  const tick = () => new Promise((resolve) => setTimeout(resolve));

  it('sends visitors to login and back to the page they wanted', async () => {
    const harness = await RouterTestingHarness.create();
    const opened = harness.navigateByUrl('/books/x?v=2');
    await tick();
    http.expectOne('/api/auth/me').flush({ detail: 'Sign in.' }, EXPIRED);
    await opened;
    expect(router.url).toBe('/login?next=%2Fbooks%2Fx%3Fv%3D2');

    const page = harness.routeNativeElement!;
    const [name, password] = Array.from(page.querySelectorAll('input'));
    name.value = 'robin';
    password.value = 'wrong';
    page.querySelector('form')!.dispatchEvent(new Event('submit'));
    http.expectOne('/api/auth/login').flush({ detail: 'Wrong username or password.' }, EXPIRED);
    await harness.fixture.whenStable();
    expect(page.querySelector('[role=alert]')?.textContent).toBe('Wrong username or password.');

    password.value = 'right';
    page.querySelector('form')!.dispatchEvent(new Event('submit'));
    const login = http.expectOne('/api/auth/login');
    expect(login.request.body).toEqual({ username: 'robin', password: 'right' });
    login.flush(ROBIN);
    await tick();
    expect(router.url).toBe('/books/x?v=2');
    expect(auth.user()).toEqual(ROBIN);
  });

  it('keeps a session after a reload', async () => {
    const opened = router.navigateByUrl('/books');
    await tick();
    http.expectOne('/api/auth/me').flush(ROBIN);
    await opened;
    expect(router.url).toBe('/books');
    await router.navigateByUrl('/books/x'); // no second request
  });

  it('asks once for the password when a session ends, then repeats the requests', () => {
    auth.user.set(ROBIN);
    const closed = new Subject<User | undefined>();
    const open = vi
      .spyOn(TestBed.inject(MatDialog), 'open')
      .mockReturnValue({ afterClosed: () => closed } as never);
    const client = TestBed.inject(HttpClient);
    const results: unknown[] = [];
    client.get('/api/a').subscribe((r) => results.push(r));
    client.put('/api/b', { rows: [1] }).subscribe((r) => results.push(r));
    http.expectOne('/api/a').flush(null, EXPIRED);
    http.expectOne('/api/b').flush(null, EXPIRED);
    expect(open).toHaveBeenCalledTimes(1);

    closed.next(ROBIN);
    closed.complete();
    http.expectOne('/api/a').flush('A');
    const again = http.expectOne('/api/b');
    expect(again.request.body).toEqual({ rows: [1] });
    again.flush('B');
    expect(results).toEqual(['A', 'B']);
  });

  it('goes to login when the dialog is dismissed, and the request fails', async () => {
    auth.user.set(ROBIN);
    const closed = new Subject<undefined>();
    vi.spyOn(TestBed.inject(MatDialog), 'open').mockReturnValue({
      afterClosed: () => closed,
    } as never);
    const failed = vi.fn();
    TestBed.inject(HttpClient).get('/api/a').subscribe({ error: failed });
    http.expectOne('/api/a').flush(null, EXPIRED);
    closed.next(undefined);
    closed.complete();
    await tick();
    expect(failed).toHaveBeenCalled();
    expect(router.url).toBe('/login');
  });

  it('signs out after leaving the page', async () => {
    auth.user.set(ROBIN);
    await auth.signOut();
    expect(router.url).toBe('/login');
    http.expectOne('/api/auth/logout').flush(null);
    expect(auth.user()).toBeNull();
  });

  it('stays signed in when an editor keeps the user on the page', async () => {
    auth.user.set(ROBIN);
    vi.spyOn(router, 'navigateByUrl').mockResolvedValue(false);
    await auth.signOut(true);
    expect(auth.user()).toEqual(ROBIN);
  });
});
