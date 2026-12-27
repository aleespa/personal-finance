import { HttpErrorResponse } from '@angular/common/http';

import { FieldError, STALE_MESSAGE } from '../core/models';

/** What FastAPI put in `detail`: a message, or a list of field errors. */
function detailOf(error: HttpErrorResponse): unknown {
  return (error.error as { detail?: unknown } | null)?.detail;
}

/** A user-facing message for a failed API call. FastAPI puts it in `detail`. */
export function errorMessage(error: unknown): string | null {
  if (!error) {
    return null;
  }
  if (error instanceof HttpErrorResponse) {
    const detail = detailOf(error);
    if (typeof detail === 'string') {
      return detail;
    }
    if (Array.isArray(detail) && detail.every((d) => typeof d?.msg === 'string')) {
      return detail.map((d: { msg: string }) => d.msg).join(' ');
    }
    if (error.status === 0) {
      return 'Could not reach the server. Is it still running?';
    }
  }
  return 'Something went wrong. Please try again.';
}

/** The field errors of a refused (422) write, or null for any other failure. */
export function fieldErrors(error: unknown): FieldError[] | null {
  const detail = error instanceof HttpErrorResponse && error.status === 422 && detailOf(error);
  return Array.isArray(detail) ? (detail as FieldError[]) : null;
}

/** The Book changed since the page loaded it, so the write was refused (409). */
export function isStale(error: unknown): boolean {
  return (
    error instanceof HttpErrorResponse && error.status === 409 && detailOf(error) === STALE_MESSAGE
  );
}

/** What a write asks the user to confirm (a 409 that isn't stale), or null. */
export function confirmationNeeded(error: unknown): string | null {
  if (!(error instanceof HttpErrorResponse) || error.status !== 409 || isStale(error)) {
    return null;
  }
  const detail = detailOf(error);
  return typeof detail === 'string' ? detail : null;
}
