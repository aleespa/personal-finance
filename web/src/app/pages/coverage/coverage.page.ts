import { HttpErrorResponse, httpResource } from '@angular/common/http';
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
import { MatTableModule } from '@angular/material/table';

import { ApiService } from '../../core/api.service';
import { BookService } from '../../core/book.service';
import { CoverageTable, STALE_MESSAGE } from '../../core/models';
import { ConfirmDialog } from '../../shared/confirm-dialog.component';
import { CoverageLegendComponent } from '../../shared/coverage-legend.component';
import { cascade } from '../../shared/coverage-timeline';
import {
  CoverageSelection,
  CoverageTimelineComponent,
} from '../../shared/coverage-timeline.component';
import { errorMessage } from '../../shared/errors';
import { formatDmy } from '../../shared/format';

@Component({
  selector: 'app-coverage-page',
  imports: [
    CoverageLegendComponent,
    CoverageTimelineComponent,
    MatButtonModule,
    MatCardModule,
    MatIconModule,
    MatProgressSpinnerModule,
    MatTableModule,
  ],
  template: `
    <header class="page-header">
      <h1>Coverage</h1>
    </header>
    @if (table.value(); as t) {
      <mat-card appearance="outlined" class="timeline-card">
        <app-coverage-timeline
          [accounts]="t.accounts"
          [endDate]="t.end_date"
          [selectable]="book.isLatest()"
          [selected]="selected()"
          (selectedChange)="select($event)"
        />
        @if (!book.isLatest()) {
          <p class="note hint">Go to the latest version to remove coverage.</p>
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
          <p class="note hint">Select a block to remove it and the account’s later coverage.</p>
        }
      </mat-card>
      <app-coverage-legend [accounts]="t.accounts" />
    }

    <mat-card appearance="outlined" class="table-card">
      <p class="note">
        Gaps are periods with no data between an account’s first and last covered dates.
      </p>
      @if (error(); as message) {
        <p class="message" role="alert"><mat-icon>error</mat-icon>{{ message }}</p>
      } @else if (table.value(); as t) {
        <div class="table-scroll">
          <table mat-table [dataSource]="t.accounts">
            <ng-container matColumnDef="id">
              <th mat-header-cell *matHeaderCellDef>Account</th>
              <td mat-cell *matCellDef="let a">{{ a.id }}</td>
            </ng-container>
            <ng-container matColumnDef="from">
              <th mat-header-cell *matHeaderCellDef>Covered from</th>
              <td mat-cell *matCellDef="let a">{{ a.covered_from ? dmy(a.covered_from) : '—' }}</td>
            </ng-container>
            <ng-container matColumnDef="to">
              <th mat-header-cell *matHeaderCellDef>Covered to</th>
              <td mat-cell *matCellDef="let a">
                {{ a.covered_through ? dmy(a.covered_through) : '—' }}
              </td>
            </ng-container>
            <ng-container matColumnDef="gaps">
              <th mat-header-cell *matHeaderCellDef>Gaps</th>
              <td mat-cell *matCellDef="let a">
                @for (g of a.gaps; track g.start) {
                  <div>
                    {{ dmy(g.start) }} – {{ dmy(g.end) }} ({{ g.days }}
                    {{ g.days === 1 ? 'day' : 'days' }})
                  </div>
                } @empty {
                  —
                }
              </td>
            </ng-container>
            <ng-container matColumnDef="assumed">
              <th mat-header-cell *matHeaderCellDef>Assumed</th>
              <td mat-cell *matCellDef="let a">{{ a.assumed ? 'Yes' : 'No' }}</td>
            </ng-container>
            <tr mat-header-row *matHeaderRowDef="columns"></tr>
            <tr mat-row *matRowDef="let a; columns: columns"></tr>
          </table>
        </div>
      } @else {
        <div class="loading"><mat-spinner diameter="32" /></div>
      }
    </mat-card>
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
    .hint {
      margin: 12px 0 0;
    }
    .selection {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px 16px;
      margin-top: 12px;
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
    .table-card {
      padding: 16px;
      margin-top: 8px;
      overflow-x: auto;
    }
    .note {
      margin: 0 0 12px;
      font: var(--mat-sys-body-medium);
      color: var(--mat-sys-on-surface-variant);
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
  protected readonly columns = ['id', 'from', 'to', 'gaps', 'assumed'];
  protected readonly error = computed(() => errorMessage(this.table.error()));
  protected readonly selected = signal<CoverageSelection | null>(null);
  protected readonly saving = signal(false);
  protected readonly removeError = signal<string | null>(null);

  /** What removing the selected block takes: it and the account's later blocks. */
  protected readonly selection = computed(() => {
    const s = this.selected();
    const account = s && this.table.value()?.accounts.find((a) => a.uid === s.accountUid);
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
          const detail = error instanceof HttpErrorResponse ? error.error?.detail : undefined;
          if (
            !confirm &&
            error instanceof HttpErrorResponse &&
            error.status === 409 &&
            typeof detail === 'string' &&
            detail !== STALE_MESSAGE
          ) {
            this.confirmRemoval(detail);
          } else if (Array.isArray(detail)) {
            this.removeError.set(detail.map((d: { msg: string }) => d.msg).join(' '));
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
