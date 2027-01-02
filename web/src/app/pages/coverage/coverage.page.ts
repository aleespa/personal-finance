import { httpResource } from '@angular/common/http';
import {
  ChangeDetectionStrategy,
  Component,
  computed,
  effect,
  inject,
  signal,
  untracked,
} from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatCardModule } from '@angular/material/card';
import { MatDialog } from '@angular/material/dialog';
import { Router } from '@angular/router';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';

import { ApiService } from '../../core/api.service';
import { BookService } from '../../core/book.service';
import { CoverageTable } from '../../core/models';
import { ConfirmDialog } from '../../shared/confirm-dialog.component';
import { CoverageLegendComponent } from '../../shared/coverage-legend.component';
import { cascade } from '../../shared/coverage-timeline';
import {
  CoverageSelection,
  CoverageTimelineComponent,
} from '../../shared/coverage-timeline.component';
import { confirmationNeeded, errorMessage } from '../../shared/errors';
import { formatDmy } from '../../shared/format';
import { valueOf } from '../../shared/resource';
import {
  DeclareCoverageData,
  DeclareCoverageDialog,
} from '../manage-accounts/declare-coverage.dialog';

@Component({
  selector: 'app-coverage-page',
  imports: [
    CoverageLegendComponent,
    CoverageTimelineComponent,
    MatButtonModule,
    MatCardModule,
    MatIconModule,
    MatProgressSpinnerModule,
  ],
  template: `
    <header class="page-header">
      <h1>Coverage</h1>
      @if (book.isLatest() && table.hasValue()) {
        <button matButton="tonal" class="declare" (click)="declare()">
          <mat-icon>event_available</mat-icon>Declare coverage
        </button>
      }
    </header>
    <mat-card appearance="outlined" class="timeline-card">
      @if (error(); as message) {
        <p class="message" role="alert"><mat-icon>error</mat-icon>{{ message }}</p>
      } @else if (table.hasValue()) {
        <div class="bar">
          @if (!book.isLatest()) {
            <p class="hint">Go to the latest version to change coverage.</p>
          } @else if (selection(); as s) {
            <div class="selection">
              <div class="selection-text">
                <strong>{{ s.account }}</strong>
                <span>
                  Removes {{ dmy(s.start) }} to {{ dmy(s.end) }} ({{ s.blocks }}
                  {{ s.blocks === 1 ? 'block' : 'blocks' }}) and the entries in it
                </span>
              </div>
              <button matButton="outlined" class="remove" [disabled]="saving()" (click)="remove()">
                Remove
              </button>
              @if (removeError(); as message) {
                <p class="message" role="alert"><mat-icon>error</mat-icon>{{ message }}</p>
              }
            </div>
          } @else {
            <p class="hint">Select a block to remove it and the account’s later coverage.</p>
          }
        </div>
        <app-coverage-timeline
          [accounts]="table.value().accounts"
          [endDate]="table.value().end_date"
          [selectable]="book.isLatest()"
          [selected]="selected()"
          (selectedChange)="select($event)"
        />
      } @else {
        <div class="loading"><mat-spinner diameter="32" /></div>
      }
    </mat-card>
    @if (table.hasValue()) {
      <app-coverage-legend [accounts]="table.value().accounts" />
    }
  `,
  styles: `
    :host {
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    .timeline-card {
      padding: 16px;
    }
    /* Stays in sight while a long list of accounts scrolls; the same height with and without a
       selection, so the timeline doesn't move under the pointer. */
    .bar {
      position: sticky;
      top: 0;
      z-index: 1;
      display: flex;
      align-items: center;
      min-height: 48px;
      padding-bottom: 12px;
      background: var(--mat-sys-surface);
    }
    .hint {
      margin: 0;
      font: var(--mat-sys-body-medium);
      color: var(--mat-sys-on-surface-variant);
    }
    .selection {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px 16px;
    }
    .selection-text {
      display: flex;
      flex-direction: column;
      font: var(--mat-sys-body-medium);
    }
    .remove {
      --mat-button-outlined-label-text-color: var(--mat-sys-error);
      --mat-button-outlined-outline-color: var(--mat-sys-error);
    }
    .selection .message {
      flex-basis: 100%;
      margin: 0;
    }
    .loading {
      display: flex;
      justify-content: center;
      padding: 24px;
    }
    .message {
      display: flex;
      align-items: center;
      gap: 8px;
      color: var(--mat-sys-on-surface-variant);
    }
    .message mat-icon {
      color: var(--mat-sys-error);
    }
  `,
  host: { class: 'page' },
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class CoveragePage {
  protected readonly book = inject(BookService);
  private readonly api = inject(ApiService);
  private readonly dialog = inject(MatDialog);
  private readonly router = inject(Router);

  protected readonly table = httpResource<CoverageTable>(() => this.book.url('coverage'));
  protected readonly error = computed(() => errorMessage(this.table.error()));
  protected readonly selected = signal<CoverageSelection | null>(null);
  protected readonly saving = signal(false);
  protected readonly removeError = signal<string | null>(null);

  /** What removing the selected block takes: it and the account's later blocks. */
  protected readonly selection = computed(() => {
    const s = this.selected();
    const account = s && valueOf(this.table)?.accounts.find((a) => a.uid === s.accountUid);
    if (!s || !account || !account.blocks.some((b) => b.start === s.start)) {
      return null;
    }
    const blocks = cascade(account, s.start);
    const end = blocks.reduce((last, b) => (b.end > last ? b.end : last), blocks[0].end);
    return { uid: account.uid, account: account.id, start: s.start, end, blocks: blocks.length };
  });

  constructor() {
    // A selection belongs to the version it was made on.
    effect(() => {
      this.book.meta();
      untracked(() => this.select(null));
    });
  }

  protected select(selection: CoverageSelection | null): void {
    this.selected.set(selection);
    this.removeError.set(null);
  }

  /** For the selected block's account, if any; the dialog offers the others too. */
  protected declare(): void {
    const bookId = this.book.book()?.id;
    const table = valueOf(this.table);
    if (!bookId || !table) {
      return;
    }
    this.dialog
      .open<DeclareCoverageDialog, DeclareCoverageData, true | 'reload'>(DeclareCoverageDialog, {
        data: {
          bookId,
          base: this.book.book()?.latest_update ?? null,
          accounts: table.accounts,
          uid: this.selection()?.uid ?? null,
        },
        disableClose: true,
      })
      .afterClosed()
      .subscribe((result) => {
        if (result) {
          this.book.afterSave(bookId).subscribe();
        }
      });
  }

  protected remove(): void {
    this.send(false);
  }

  private send(confirm: boolean): void {
    const s = this.selection();
    const bookId = this.book.book()?.id;
    if (!s || !bookId) {
      return;
    }
    this.saving.set(true);
    this.removeError.set(null);
    this.api
      .removeCoverage(bookId, s.uid, this.book.book()?.latest_update ?? null, s.start, confirm)
      .subscribe({
        next: () => {
          this.saving.set(false);
          this.selected.set(null);
          // A Book left without entries has no version to show: History explains why.
          this.book.afterSave(bookId).subscribe({
            complete: () => {
              if (this.book.meta() === null) {
                void this.router.navigateByUrl(`/books/${bookId}/history`);
              }
            },
          });
        },
        error: (error: unknown) => {
          this.saving.set(false);
          const question = confirm ? null : confirmationNeeded(error);
          if (question !== null) {
            this.confirmRemoval(question);
          } else {
            this.removeError.set(errorMessage(error) ?? 'Could not remove coverage.');
          }
        },
      });
  }

  private confirmRemoval(message: string): void {
    this.dialog
      .open(ConfirmDialog, { data: { title: 'Remove coverage?', message, confirmLabel: 'Remove' } })
      .afterClosed()
      .subscribe((confirmed) => {
        if (confirmed === true) {
          this.send(true);
        }
      });
  }

  protected readonly dmy = formatDmy;
}
