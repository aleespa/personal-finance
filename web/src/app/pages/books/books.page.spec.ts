import { provideHttpClient } from '@angular/common/http';
import {
  HttpTestingController,
  TestRequest,
  provideHttpClientTesting,
} from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { BookInfo } from '../../core/models';
import { BooksPage } from './books.page';

const BOOKS: BookInfo[] = [
  { id: 'a', name: 'Household', created_at: '2026-01-01T00:00:00', latest_update: 2, updates: 2 },
  { id: 'b', name: 'Empty', created_at: '2026-02-01T00:00:00', latest_update: null, updates: 0 },
];

describe('BooksPage', () => {
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      imports: [BooksPage],
      providers: [provideHttpClient(), provideHttpClientTesting(), provideRouter([])],
    });
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  async function setup(books: BookInfo[] = BOOKS) {
    const fixture = TestBed.createComponent(BooksPage);
    fixture.detectChanges();
    http.expectOne('/api/books').flush(books);
    await fixture.whenStable();
    fixture.detectChanges();
    return fixture;
  }

  it('lists the Books', async () => {
    const fixture = await setup();
    const rows = Array.from((fixture.nativeElement as HTMLElement).querySelectorAll('tr.book-row'));
    expect(rows.map((r) => r.querySelector('.name')?.textContent?.trim())).toEqual([
      'Household',
      'Empty',
    ]);
  });

  it('shows an empty state with a New Book button', async () => {
    const fixture = await setup([]);
    const element = fixture.nativeElement as HTMLElement;
    expect(element.textContent).toContain('New Book from workbook');
    expect(element.querySelectorAll('tr.book-row').length).toBe(0);
  });

  it('keeps delete disabled until the exact name is typed, then deletes', async () => {
    const fixture = await setup();
    const element = fixture.nativeElement as HTMLElement;
    (element.querySelector('button.delete') as HTMLButtonElement).click();
    await fixture.whenStable();

    const confirm = () =>
      document.querySelector('.cdk-overlay-container button.confirm') as HTMLButtonElement;
    const input = document.querySelector('.cdk-overlay-container input') as HTMLInputElement;
    expect(confirm().disabled).toBe(true);

    input.value = 'household';
    input.dispatchEvent(new Event('input'));
    await fixture.whenStable();
    expect(confirm().disabled).toBe(true);

    input.value = 'Household';
    input.dispatchEvent(new Event('input'));
    await fixture.whenStable();
    expect(confirm().disabled).toBe(false);

    confirm().click();
    let request!: TestRequest;
    await vi.waitFor(() => {
      request = http.expectOne('/api/books/a');
    });
    expect(request.request.method).toBe('DELETE');
    request.flush(null);
    await fixture.whenStable();
    fixture.detectChanges();

    expect(element.querySelectorAll('tr.book-row').length).toBe(1);
  });
});
