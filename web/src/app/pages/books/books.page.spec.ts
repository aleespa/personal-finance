import { provideHttpClient } from '@angular/common/http';
import {
  HttpTestingController,
  TestRequest,
  provideHttpClientTesting,
} from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { Router, provideRouter } from '@angular/router';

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

  it('creates an empty Book from a name and opens its History', async () => {
    const fixture = await setup();
    const router = TestBed.inject(Router);
    const navigate = vi.spyOn(router, 'navigateByUrl').mockResolvedValue(true);
    (
      (fixture.nativeElement as HTMLElement).querySelector('button.new-empty') as HTMLButtonElement
    ).click();
    await fixture.whenStable();
    const input = document.querySelector('.cdk-overlay-container input') as HTMLInputElement;
    input.value = '  Savings ';
    input.dispatchEvent(new Event('input'));
    await fixture.whenStable();
    (document.querySelector('.cdk-overlay-container button.confirm') as HTMLButtonElement).click();
    let request!: TestRequest;
    await vi.waitFor(() => {
      request = http.expectOne('/api/books');
    });
    expect(request.request.method).toBe('POST');
    expect(request.request.body).toEqual({ name: 'Savings' });
    request.flush({ id: 'new', name: 'Savings', created_at: '', latest_update: null, updates: 0 });
    await fixture.whenStable();
    expect(navigate).toHaveBeenCalledWith('/books/new/history');
  });

  describe('rename', () => {
    async function startRename() {
      const fixture = await setup();
      const element = fixture.nativeElement as HTMLElement;
      (element.querySelector('button.rename-button') as HTMLButtonElement).click();
      fixture.detectChanges();
      await fixture.whenStable();
      const input = element.querySelector('input.rename') as HTMLInputElement;
      return { fixture, element, input };
    }

    it('is a compact Material field', async () => {
      const { input } = await startRename();
      expect(input.classList).toContain('mat-mdc-input-element');
      expect(input.closest('mat-form-field')).toBeTruthy();
    });

    it('focuses the input', async () => {
      const { input } = await startRename();
      expect(document.activeElement).toBe(input);
    });

    it('sends one PATCH on Enter, and none on the following blur', async () => {
      const { fixture, input } = await startRename();
      input.value = 'Renamed';
      input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' }));
      fixture.detectChanges();
      input.dispatchEvent(new Event('blur'));
      const request = http.expectOne('/api/books/a');
      expect(request.request.method).toBe('PATCH');
      request.flush({ ...BOOKS[0], name: 'Renamed' });
      await fixture.whenStable();
      fixture.detectChanges();
      expect(
        (fixture.nativeElement as HTMLElement).querySelector('.name')?.textContent?.trim(),
      ).toBe('Renamed');
    });

    it('sends nothing on Escape and keeps the name', async () => {
      const { fixture, element, input } = await startRename();
      input.value = 'Renamed';
      input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
      fixture.detectChanges();
      input.dispatchEvent(new Event('blur'));
      http.expectNone('/api/books/a');
      expect(element.querySelector('.name')?.textContent?.trim()).toBe('Household');
    });

    it('saves once on blur', async () => {
      const { fixture, input } = await startRename();
      input.value = 'Renamed';
      input.dispatchEvent(new Event('blur'));
      fixture.detectChanges();
      input.dispatchEvent(new Event('blur'));
      http.expectOne('/api/books/a').flush({ ...BOOKS[0], name: 'Renamed' });
      await fixture.whenStable();
    });
  });

  it('renders a mat-table sortable by name and created, in API order by default', async () => {
    const fixture = await setup();
    const element = fixture.nativeElement as HTMLElement;
    expect(element.querySelector('table.mat-mdc-table')).not.toBeNull();
    expect(element.querySelector('table.data-table')).toBeNull();
    const names = () =>
      Array.from(element.querySelectorAll('tr.book-row .name')).map((c) => c.textContent?.trim());
    expect(names()).toEqual(['Household', 'Empty']);
    expect(element.querySelectorAll('th[mat-sort-header]').length).toBe(2);
    (element.querySelector('th[mat-sort-header]') as HTMLElement).click();
    await fixture.whenStable();
    fixture.detectChanges();
    expect(names()).toEqual(['Empty', 'Household']);
  });

  describe('backups', () => {
    function pick(fixture: { nativeElement: unknown }, name = 'household.pfbook.zip') {
      const input = (fixture.nativeElement as HTMLElement).querySelector(
        'input.restore-file',
      ) as HTMLInputElement;
      const file = new File(['zip'], name, { type: 'application/zip' });
      Object.defineProperty(input, 'files', { value: [file], configurable: true });
      input.dispatchEvent(new Event('change'));
      return { input, file };
    }

    it('links each Book to its backup', async () => {
      const fixture = await setup();
      const links = Array.from(
        (fixture.nativeElement as HTMLElement).querySelectorAll('tr.book-row a.backup'),
      ) as HTMLAnchorElement[];
      expect(links.map((a) => a.getAttribute('href'))).toEqual([
        '/api/books/a/backup',
        '/api/books/b/backup',
      ]);
      expect(links.every((a) => a.hasAttribute('download'))).toBe(true);
      expect(links[0].getAttribute('aria-label')).toBe('Download backup');
    });

    it('restores a backup and opens the new Book', async () => {
      const fixture = await setup();
      const navigate = vi.spyOn(TestBed.inject(Router), 'navigateByUrl').mockResolvedValue(true);
      const { file } = pick(fixture);
      const request = http.expectOne('/api/books/restore');
      expect(request.request.method).toBe('POST');
      expect((request.request.body as FormData).get('file')).toBe(file);
      request.flush({ id: 'c', name: 'Household', created_at: '', latest_update: 3, updates: 3 });
      await fixture.whenStable();
      expect(navigate).toHaveBeenCalledWith('/books/c/overview');
    });

    it('shows the reason a restore failed and allows picking the same file again', async () => {
      const fixture = await setup();
      const { input } = pick(fixture);
      const button = (fixture.nativeElement as HTMLElement).querySelector(
        'button.restore',
      ) as HTMLButtonElement;
      fixture.detectChanges();
      expect(button.disabled).toBe(true);
      expect(button.textContent).toContain('Restoring…');
      http
        .expectOne('/api/books/restore')
        .flush(
          { detail: 'This file is not a Book backup.' },
          { status: 422, statusText: 'Unprocessable Entity' },
        );
      await fixture.whenStable();
      fixture.detectChanges();
      expect(
        (fixture.nativeElement as HTMLElement).querySelector('.error')?.textContent?.trim(),
      ).toBe('This file is not a Book backup.');
      expect(input.value).toBe('');
      expect(button.disabled).toBe(false);
      expect(button.textContent).toContain('Restore from backup');
    });

    it('offers restore on the empty state', async () => {
      const fixture = await setup([]);
      const button = (fixture.nativeElement as HTMLElement).querySelector('.empty button.restore');
      expect(button?.textContent).toContain('Restore from backup');
    });
  });
});
