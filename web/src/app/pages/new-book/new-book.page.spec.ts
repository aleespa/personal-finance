import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { Router, provideRouter } from '@angular/router';

import { BookInfo } from '../../core/models';
import { NewBookPage } from './new-book.page';

const BOOK: BookInfo = {
  id: 'abc',
  name: 'book',
  created_at: '2026-01-01T00:00:00',
  latest_update: 1,
  updates: 1,
};

describe('NewBookPage', () => {
  let http: HttpTestingController;
  let router: Router;

  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [NewBookPage],
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    });
    http = TestBed.inject(HttpTestingController);
    router = TestBed.inject(Router);
    vi.spyOn(router, 'navigateByUrl').mockResolvedValue(true);
  });

  afterEach(() => http.verify());

  function setup() {
    const fixture = TestBed.createComponent(NewBookPage);
    const file = new File(['x'], 'book.xlsx');
    fixture.componentInstance.upload(file);
    const request = http.expectOne('/api/books/from-workbook');
    expect(request.request.method).toBe('POST');
    expect((request.request.body as FormData).get('file')).toBe(file);
    expect((request.request.body as FormData).get('name')).toBe('book');
    return { fixture, request };
  }

  it('creates the Book and opens its overview', () => {
    const { request } = setup();
    request.flush(BOOK);

    expect(router.navigateByUrl).toHaveBeenCalledWith('/books/abc/overview');
  });

  it('lists validation problems', async () => {
    const { fixture, request } = setup();
    request.flush(
      { detail: "Sheet 'Bank A' has problems:\n- 'Balance' is blank in Excel row(s) 3\n- 'Date' is blank" },
      { status: 422, statusText: 'Unprocessable Entity' },
    );
    await fixture.whenStable();

    const element = fixture.nativeElement as HTMLElement;
    expect(element.querySelector('.error-heading')?.textContent).toContain(
      "Sheet 'Bank A' has problems:",
    );
    const items = Array.from(element.querySelectorAll('li')).map((li) => li.textContent?.trim());
    expect(items).toEqual(["'Balance' is blank in Excel row(s) 3", "'Date' is blank"]);
    expect(router.navigateByUrl).not.toHaveBeenCalled();
  });

  it('shows a single message for non-validation errors', async () => {
    const { fixture, request } = setup();
    request.flush(null, { status: 500, statusText: 'Server Error' });
    await fixture.whenStable();

    const element = fixture.nativeElement as HTMLElement;
    expect(element.querySelector('.error-heading')?.textContent).toContain('Something went wrong');
    expect(element.querySelectorAll('li').length).toBe(0);
  });

  it('stops the spinner when the new Book cannot be opened', async () => {
    vi.mocked(router.navigateByUrl).mockRejectedValue(new Error('resolver failed'));
    const { fixture, request } = setup();
    request.flush(BOOK);
    await fixture.whenStable();
    fixture.detectChanges();

    const element = fixture.nativeElement as HTMLElement;
    expect(element.querySelector('mat-spinner')).toBeNull();
    expect(element.querySelector('.error-heading')?.textContent).toContain(
      'The Book was created but could not be opened.',
    );
  });
});
