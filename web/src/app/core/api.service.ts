import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable } from 'rxjs';

import { BookInfo, UpdateInfo, VersionMeta } from './models';

@Injectable({ providedIn: 'root' })
export class ApiService {
  private readonly http = inject(HttpClient);

  listBooks(): Observable<BookInfo[]> {
    return this.http.get<BookInfo[]>('/api/books');
  }

  getBook(id: string): Observable<BookInfo> {
    return this.http.get<BookInfo>(`/api/books/${id}`);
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
}
