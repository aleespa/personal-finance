import { HttpErrorResponse } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatIconModule } from '@angular/material/icon';
import { MatInputModule } from '@angular/material/input';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { Router } from '@angular/router';

import { ApiService } from '../../core/api.service';
import { errorMessage } from '../../shared/errors';

interface UploadError {
  heading: string;
  problems: string[];
}

@Component({
  selector: 'app-new-book-page',
  imports: [
    MatButtonModule,
    MatCardModule,
    MatFormFieldModule,
    MatIconModule,
    MatInputModule,
    MatProgressSpinnerModule,
  ],
  templateUrl: './new-book.page.html',
  styleUrl: './new-book.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class NewBookPage {
  private readonly api = inject(ApiService);
  private readonly router = inject(Router);

  protected readonly uploading = signal(false);
  protected readonly dragging = signal(false);
  protected readonly fileName = signal<string | null>(null);
  /** What the user typed in the Name field; empty means use the file's name. */
  protected readonly name = signal('');
  protected readonly error = signal<UploadError | null>(null);

  protected onFileSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    input.value = '';
    if (file) {
      this.upload(file);
    }
  }

  protected onDragOver(event: DragEvent): void {
    event.preventDefault();
    this.dragging.set(true);
  }

  protected onDrop(event: DragEvent): void {
    event.preventDefault();
    this.dragging.set(false);
    const file = event.dataTransfer?.files[0];
    if (file) {
      this.upload(file);
    }
  }

  upload(file: File): void {
    if (this.uploading()) {
      return;
    }
    this.fileName.set(file.name);
    this.error.set(null);
    this.uploading.set(true);
    const name = this.name().trim() || file.name.replace(/\.[^.]*$/, '');
    this.api.createBookFromWorkbook(file, name).subscribe({
      next: (book) => {
        this.router.navigateByUrl(`/books/${book.id}/overview`).then(
          (navigated) => {
            if (!navigated) {
              this.uploading.set(false);
            }
          },
          () => {
            this.uploading.set(false);
            this.error.set({
              heading: 'The Book was created but could not be opened. Find it in the Books list.',
              problems: [],
            });
          },
        );
      },
      error: (error: unknown) => {
        this.uploading.set(false);
        this.error.set(toUploadError(error));
      },
    });
  }
}

/**
 * Validation errors arrive as "Sheet 'X' has problems:\n- problem\n- problem"
 * (see personal_finance/schemas.py). Show the first line as a heading and the
 * rest as a list.
 */
export function toUploadError(error: unknown): UploadError {
  const message = errorMessage(error) ?? 'Upload failed.';
  if (!(error instanceof HttpErrorResponse) || error.status !== 422) {
    return { heading: message, problems: [] };
  }
  const [heading, ...rest] = message.split('\n');
  return {
    heading,
    problems: rest.map((line) => line.replace(/^-\s*/, '')).filter((line) => line.length > 0),
  };
}
