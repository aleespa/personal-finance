import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import {
  AccountEntries,
  AccountIn,
  AccountsList,
  BankEdit,
  BanksOut,
  BookInfo,
  EntryIn,
  ImportPreview,
  ImporterBody,
  ImportersList,
  TickersList,
  TryResult,
  UpdateInfo,
  User,
  VersionMeta,
} from './models';

@Injectable({ providedIn: 'root' })
export class ApiService {
  private readonly http = inject(HttpClient);

  me(): Observable<User> {
    return this.http.get<User>('/api/auth/me');
  }

  login(username: string, password: string): Observable<User> {
    return this.http.post<User>('/api/auth/login', { username, password });
  }

  logout(everywhere: boolean): Observable<void> {
    return this.http.post<void>(everywhere ? '/api/auth/logout-everywhere' : '/api/auth/logout', null);
  }

  changePassword(current: string, next: string): Observable<void> {
    return this.http.post<void>('/api/auth/password', {
      current_password: current,
      new_password: next,
    });
  }

  listBooks(): Observable<BookInfo[]> {
    return this.http.get<BookInfo[]>('/api/books');
  }

  getBook(id: string): Observable<BookInfo> {
    return this.http.get<BookInfo>(`/api/books/${id}`);
  }

  restoreBook(file: File): Observable<BookInfo> {
    const body = new FormData();
    body.append('file', file);
    return this.http.post<BookInfo>('/api/books/restore', body);
  }

  createBookFromWorkbook(file: File, name?: string): Observable<BookInfo> {
    const body = new FormData();
    body.append('file', file);
    if (name) {
      body.append('name', name);
    }
    return this.http.post<BookInfo>('/api/books/from-workbook', body);
  }

  renameBook(id: string, name: string): Observable<BookInfo> {
    return this.http.patch<BookInfo>(`/api/books/${id}`, { name });
  }

  deleteBook(id: string): Observable<void> {
    return this.http.delete<void>(`/api/books/${id}`);
  }

  versionMeta(id: string, seq: number): Observable<VersionMeta> {
    return this.http.get<VersionMeta>(`/api/books/${id}/versions/${seq}/meta`);
  }

  undo(id: string, seq: number): Observable<UpdateInfo> {
    return this.http.post<UpdateInfo>(`/api/books/${id}/updates/${seq}/undo`, null);
  }

  createBook(name: string): Observable<BookInfo> {
    return this.http.post<BookInfo>('/api/books', { name });
  }

  listBanks(id: string): Observable<BanksOut> {
    return this.http.get<BanksOut>(`/api/books/${id}/banks`);
  }

  editBank(id: string, uid: string, base: number | null, edit: BankEdit): Observable<UpdateInfo> {
    return this.http.patch<UpdateInfo>(`/api/books/${id}/banks/${uid}`, { base_update: base, ...edit });
  }

  listAccounts(id: string): Observable<AccountsList> {
    return this.http.get<AccountsList>(`/api/books/${id}/accounts`);
  }

  addAccount(id: string, base: number | null, account: AccountIn): Observable<UpdateInfo> {
    return this.http.post<UpdateInfo>(`/api/books/${id}/accounts`, {
      base_update: base,
      account,
    });
  }

  editAccount(
    id: string,
    uid: string,
    base: number | null,
    account: AccountIn,
  ): Observable<UpdateInfo> {
    return this.http.patch<UpdateInfo>(`/api/books/${id}/accounts/${uid}`, {
      base_update: base,
      account,
    });
  }

  deleteAccount(
    id: string,
    uid: string,
    base: number | null,
    withEntries: boolean,
  ): Observable<UpdateInfo> {
    const params: Record<string, string> = { with_entries: String(withEntries) };
    if (base !== null) {
      params['base_update'] = String(base);
    }
    return this.http.delete<UpdateInfo>(`/api/books/${id}/accounts/${uid}`, { params });
  }

  reorderAccounts(id: string, base: number | null, uids: string[]): Observable<UpdateInfo> {
    return this.http.put<UpdateInfo>(`/api/books/${id}/accounts/order`, {
      base_update: base,
      account_uids: uids,
    });
  }

  getEntries(id: string, uid: string): Observable<AccountEntries> {
    return this.http.get<AccountEntries>(`/api/books/${id}/accounts/${uid}/entries`);
  }

  saveEntries(
    id: string,
    uid: string,
    base: number | null,
    entries: EntryIn[],
    newTickers: Record<string, string | null>,
    coverage: { covered_from?: string; covered_to?: string } = {},
  ): Observable<UpdateInfo> {
    return this.http.put<UpdateInfo>(`/api/books/${id}/accounts/${uid}/entries`, {
      base_update: base,
      entries,
      new_tickers: newTickers,
      ...coverage,
    });
  }

  /** Dates are YYYY-MM-DD. */
  declareCoverage(
    id: string,
    uid: string,
    base: number | null,
    start: string,
    end: string,
    confirm: boolean,
  ): Observable<UpdateInfo> {
    return this.http.post<UpdateInfo>(`/api/books/${id}/accounts/${uid}/coverage`, {
      base_update: base,
      start,
      end,
      confirm,
    });
  }

  /**
   * Removes an account's coverage block starting on `start` (YYYY-MM-DD), every later block and
   * their entries. Without `confirm` the server answers 409 with what would be removed.
   */
  removeCoverage(
    id: string,
    uid: string,
    base: number | null,
    start: string,
    confirm: boolean,
  ): Observable<UpdateInfo> {
    return this.http.post<UpdateInfo>(`/api/books/${id}/accounts/${uid}/coverage/remove`, {
      base_update: base,
      start,
      confirm,
    });
  }

  getTickers(id: string): Observable<TickersList> {
    return this.http.get<TickersList>(`/api/books/${id}/tickers`);
  }

  saveTickers(
    id: string,
    base: number | null,
    tickers: Record<string, string | null>,
  ): Observable<UpdateInfo> {
    return this.http.put<UpdateInfo>(`/api/books/${id}/tickers`, {
      base_update: base,
      tickers,
    });
  }

  importers(id: string): Observable<ImportersList> {
    return this.http.get<ImportersList>(`/api/books/${id}/importers`);
  }

  addImporter(id: string, body: ImporterBody): Observable<UpdateInfo> {
    return this.http.post<UpdateInfo>(`/api/books/${id}/importers`, body);
  }

  saveImporter(id: string, uid: string, body: ImporterBody): Observable<UpdateInfo> {
    return this.http.patch<UpdateInfo>(`/api/books/${id}/importers/${uid}`, body);
  }

  deleteImporter(id: string, uid: string, base: number | null): Observable<UpdateInfo> {
    const params: Record<string, string> = base === null ? {} : { base_update: String(base) };
    return this.http.delete<UpdateInfo>(`/api/books/${id}/importers/${uid}`, { params });
  }

  /** Runs a script on a file without saving anything. */
  tryImporter(
    id: string,
    source: string,
    file: File,
    routes?: Record<string, string> | null,
    account?: string | null,
  ): Observable<TryResult> {
    const body = new FormData();
    body.append('source', source);
    body.append('file', file);
    if (routes) {
      body.append('routes', JSON.stringify(routes));
    }
    if (account) {
      body.append('account_uid', account);
    }
    return this.http.post<TryResult>(`/api/books/${id}/importers/try`, body);
  }

  /** `form` has the fields of the import request (file, importer_uid, base_update, ...). */
  previewImport(id: string, form: FormData): Observable<ImportPreview> {
    return this.http.post<ImportPreview>(`/api/books/${id}/imports/preview`, form);
  }

  confirmImport(id: string, form: FormData): Observable<UpdateInfo> {
    return this.http.post<UpdateInfo>(`/api/books/${id}/imports`, form);
  }
}
