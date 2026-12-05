import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { Observable } from 'rxjs';

import { ApiService } from './api.service';
import { AccountIn, EntryIn } from './models';

const ACCOUNT: AccountIn = {
  account_id: 'Bank A',
  bank_uid: 'b-north',
  account_number: null,
  type: 'Current',
  currency: 'GBP',
  closed: false,
  closed_date: null,
};

describe('ApiService editing calls', () => {
  let api: ApiService;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [provideHttpClient(), provideHttpClientTesting()] });
    api = TestBed.inject(ApiService);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => http.verify());

  function expectCall(url: string, method: string, body: unknown) {
    const req = http.expectOne((r) => r.urlWithParams === url && r.method === method);
    expect(req.request.body).toEqual(body);
    req.flush({});
  }

  it('creates an empty Book', () => {
    api.createBook('Household').subscribe();
    expectCall('/api/books', 'POST', { name: 'Household' });
  });

  it('lists accounts', () => {
    api.listAccounts('b1').subscribe();
    expectCall('/api/books/b1/accounts', 'GET', null);
  });

  it('adds, edits and reorders accounts with the base update', () => {
    api.addAccount('b1', 3, ACCOUNT).subscribe();
    expectCall('/api/books/b1/accounts', 'POST', { base_update: 3, account: ACCOUNT });
    api.editAccount('b1', 'u1', null, ACCOUNT).subscribe();
    expectCall('/api/books/b1/accounts/u1', 'PATCH', { base_update: null, account: ACCOUNT });
    api.reorderAccounts('b1', 3, ['u2', 'u1']).subscribe();
    expectCall('/api/books/b1/accounts/order', 'PUT', {
      base_update: 3,
      account_uids: ['u2', 'u1'],
    });
  });

  it('deletes an account with query parameters', () => {
    api.deleteAccount('b1', 'u1', 3, true).subscribe();
    expectCall('/api/books/b1/accounts/u1?with_entries=true&base_update=3', 'DELETE', null);
  });

  it('reads and saves entries', () => {
    api.getEntries('b1', 'u1').subscribe();
    expectCall('/api/books/b1/accounts/u1/entries', 'GET', null);
    const entries: EntryIn[] = [{ date: '2025-02-28T00:00:00', balance: 10 }];
    api.saveEntries('b1', 'u1', 3, entries, { X: null }).subscribe();
    expectCall('/api/books/b1/accounts/u1/entries', 'PUT', {
      base_update: 3,
      entries,
      new_tickers: { X: null },
    });
  });

  it('reads and saves tickers', () => {
    api.getTickers('b1').subscribe();
    expectCall('/api/books/b1/tickers', 'GET', null);
    api.saveTickers('b1', 3, { X: 'XYZ.L' }).subscribe();
    expectCall('/api/books/b1/tickers', 'PUT', { base_update: 3, tickers: { X: 'XYZ.L' } });
  });

  it('manages importers', () => {
    const body = { base_update: 3, name: 'N', source: 's', account_uid: 'u1', routes: null };
    api.importers('b1').subscribe();
    expectCall('/api/books/b1/importers', 'GET', null);
    api.addImporter('b1', body).subscribe();
    expectCall('/api/books/b1/importers', 'POST', body);
    api.saveImporter('b1', 'i1', body).subscribe();
    expectCall('/api/books/b1/importers/i1', 'PATCH', body);
    api.deleteImporter('b1', 'i1', 3).subscribe();
    expectCall('/api/books/b1/importers/i1?base_update=3', 'DELETE', null);
  });

  it('sends multipart bodies for try, preview and confirm', () => {
    const file = new File(['a'], 'a.csv');
    api.tryImporter('b1', 'src', file, { X: 'u1' }).subscribe();
    const req = http.expectOne('/api/books/b1/importers/try');
    expect(req.request.method).toBe('POST');
    const form = req.request.body as FormData;
    expect(form).toBeInstanceOf(FormData);
    expect(form.get('source')).toBe('src');
    expect(form.get('routes')).toBe('{"X":"u1"}');
    expect((form.get('file') as File).name).toBe('a.csv');
    req.flush({});

    for (const [call, url] of [
      [() => api.previewImport('b1', new FormData()), '/api/books/b1/imports/preview'],
      [() => api.confirmImport('b1', new FormData()), '/api/books/b1/imports'],
    ] as [() => Observable<unknown>, string][]) {
      call().subscribe();
      const r = http.expectOne(url);
      expect(r.request.method).toBe('POST');
      expect(r.request.body).toBeInstanceOf(FormData);
      r.flush({});
    }
  });
});
