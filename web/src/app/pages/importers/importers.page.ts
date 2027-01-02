import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { Clipboard } from '@angular/cdk/clipboard';
import { TextFieldModule } from '@angular/cdk/text-field';
import { MatButtonModule } from '@angular/material/button';
import { MatButtonToggleModule } from '@angular/material/button-toggle';
import { MatDialog } from '@angular/material/dialog';
import { MatIconModule } from '@angular/material/icon';
import { MatSelectModule } from '@angular/material/select';
import { MatSnackBar } from '@angular/material/snack-bar';
import { MatSortModule, Sort } from '@angular/material/sort';
import { MatTableModule } from '@angular/material/table';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatTooltipModule } from '@angular/material/tooltip';
import { ActivatedRoute } from '@angular/router';

import { ApiService } from '../../core/api.service';
import { BookService } from '../../core/book.service';
import {
  AccountListItem,
  FieldError,
  Importer,
  ImporterBody,
  ImportersList,
  TryResult,
} from '../../core/models';
import { routeParam } from '../../core/route-param';
import { warnBeforeUnload } from '../../core/unsaved-changes.guard';
import { ConfirmDialog } from '../../shared/confirm-dialog.component';
import { errorMessage, fieldErrors, isStale } from '../../shared/errors';
import { sortRows } from '../../shared/table-sort';
import {
  AssistantPromptData,
  AssistantPromptDialog,
  PromptContent,
} from './assistant-prompt.dialog';

export const IMPORTER_TEMPLATE = `import pandas as pd
from pf_import import ImportFile, clean, dates, money


def parse(file: ImportFile) -> pd.DataFrame:
    table = file.csv()
    return pd.DataFrame({
        "Date": dates(table["Date"], "%d/%m/%Y"),
        "Amount": money(table["Amount"]),
        "Description": clean(table["Description"]),
    })
`;

interface RouteRow {
  value: string;
  account: string;
}

interface Draft {
  name: string;
  source: string;
  mode: 'single' | 'routes';
  account: string;
  routes: RouteRow[];
}

type Selection = { uid: string } | 'new' | null;

@Component({
  selector: 'app-importers-page',
  imports: [
    MatButtonModule,
    MatButtonToggleModule,
    MatFormFieldModule,
    MatIconModule,
    MatInputModule,
    MatSelectModule,
    MatSortModule,
    MatTableModule,
    MatTooltipModule,
    TextFieldModule,
  ],
  templateUrl: './importers.page.html',
  styleUrl: './importers.page.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ImportersPage {
  private readonly api = inject(ApiService);
  private readonly books = inject(BookService);
  private readonly dialog = inject(MatDialog);
  private readonly clipboard = inject(Clipboard);
  private readonly snackBar = inject(MatSnackBar);

  protected readonly bookId = routeParam(inject(ActivatedRoute), 'bookId');
  /** Undefined while loading. */
  protected readonly list = signal<ImportersList | undefined>(undefined);
  protected readonly accounts = signal<AccountListItem[]>([]);
  protected readonly selection = signal<Selection>(null);
  protected readonly draft = signal<Draft | null>(null);
  /** The draft as loaded or saved, to tell whether it changed. */
  private readonly baseline = signal('');
  protected readonly error = signal<string | null>(null);
  protected readonly stale = signal(false);
  protected readonly saving = signal(false);
  protected readonly sourceErrors = signal<string[]>([]);
  protected readonly nameErrors = signal<string[]>([]);
  protected readonly otherErrors = signal<string[]>([]);

  protected readonly file = signal<File | null>(null);
  protected readonly trying = signal(false);
  protected readonly tried = signal<TryResult | null>(null);
  /** The script of the last try; the editor may have changed since. */
  private triedSource = '';
  protected readonly tryFailed = signal<string | null>(null);

  protected readonly listColumns = ['name', 'target', 'actions'];
  protected readonly byIndex = (index: number): number => index;
  protected readonly routeColumns = ['value', 'account', 'actions'];
  /** Name ascending until a header is clicked (the sort header cannot be cleared). */
  protected readonly sort = signal<Sort>({ active: 'name', direction: 'asc' });
  protected readonly sorted = computed(() =>
    sortRows(this.list()?.importers ?? [], this.sort(), { name: (i) => i.name }),
  );
  protected readonly dirty = computed(
    () => this.draft() !== null && JSON.stringify(this.draft()) !== this.baseline(),
  );
  protected readonly columns = computed(() => this.tried()?.columns ?? []);
  /** Unmapped values of the last try that have no routing row yet. */
  protected readonly offered = computed(() => {
    const have = new Set((this.draft()?.routes ?? []).map((r) => r.value.trim()));
    return (this.tried()?.unmapped_values ?? []).filter((v) => !have.has(v));
  });

  constructor() {
    this.reload();
    this.api.listAccounts(this.bookId).subscribe({
      next: (list) => this.accounts.set(list.accounts),
      error: () => this.error.set('Could not load accounts.'),
    });
    warnBeforeUnload(() => this.hasUnsavedChanges());
  }

  hasUnsavedChanges(): boolean {
    return this.dirty();
  }

  protected reload(): void {
    this.api.importers(this.bookId).subscribe({
      next: (list) => {
        this.list.set(list);
        const selected = this.selection();
        const item =
          selected && selected !== 'new'
            ? list.importers.find((i) => i.importer_uid === selected.uid)
            : undefined;
        if (item) {
          this.open(item);
        } else {
          this.clear();
        }
      },
      error: (error: unknown) => {
        this.list.set({ base_update: null, importers: [] });
        this.error.set(errorMessage(error) ?? 'Could not load importers.');
      },
    });
  }

  private clear(): void {
    this.selection.set(null);
    this.draft.set(null);
    this.baseline.set('');
    this.resetTry();
  }

  private resetTry(): void {
    this.file.set(null);
    this.tried.set(null);
    this.tryFailed.set(null);
    this.sourceErrors.set([]);
    this.nameErrors.set([]);
    this.otherErrors.set([]);
  }

  private show(selection: Selection, draft: Draft): void {
    this.selection.set(selection);
    this.draft.set(draft);
    this.baseline.set(JSON.stringify(draft));
    this.resetTry();
  }

  private open(item: Importer): void {
    const routes = item.routes
      ? Object.entries(item.routes).map(([value, account]) => ({ value, account }))
      : [];
    this.show(
      { uid: item.importer_uid },
      {
        name: item.name,
        source: item.source,
        mode: item.routes ? 'routes' : 'single',
        account: item.account_uid ?? '',
        routes,
      },
    );
  }

  /** Runs `then` straight away, or after asking when the open editor has unsaved changes. */
  private discardable(then: () => void): void {
    if (!this.dirty()) {
      then();
      return;
    }
    this.dialog
      .open(ConfirmDialog, {
        data: {
          title: 'Unsaved changes',
          message: 'You have unsaved changes. Discard them?',
          confirmLabel: 'Discard',
        },
      })
      .afterClosed()
      .subscribe((confirmed) => {
        if (confirmed === true) {
          then();
        }
      });
  }

  protected back(): void {
    this.discardable(() => this.clear());
  }

  protected targetOf(item: Importer): string {
    if (item.routes) {
      const n = Object.keys(item.routes).length;
      return `Routing, ${n} ${n === 1 ? 'value' : 'values'}`;
    }
    return this.accounts().find((a) => a.uid === item.account_uid)?.account_id ?? '';
  }

  protected pick(item: Importer): void {
    this.discardable(() => this.open(item));
  }

  protected add(): void {
    this.discardable(() =>
      this.show('new', { name: '', source: IMPORTER_TEMPLATE, mode: 'single', account: '', routes: [] }),
    );
  }

  protected patch(changes: Partial<Draft>): void {
    this.draft.update((draft) => (draft ? { ...draft, ...changes } : draft));
  }

  protected setRoute(index: number, changes: Partial<RouteRow>): void {
    this.draft.update((draft) =>
      draft
        ? { ...draft, routes: draft.routes.map((r, i) => (i === index ? { ...r, ...changes } : r)) }
        : draft,
    );
  }

  protected addRoute(value = ''): void {
    this.draft.update((draft) =>
      draft ? { ...draft, routes: [...draft.routes, { value, account: '' }] } : draft,
    );
  }

  protected removeRoute(index: number): void {
    this.draft.update((draft) =>
      draft ? { ...draft, routes: draft.routes.filter((_, i) => i !== index) } : draft,
    );
  }

  protected chooseFile(event: Event): void {
    this.file.set((event.target as HTMLInputElement).files?.[0] ?? null);
  }

  private routesOf(draft: Draft): Record<string, string> | null {
    if (draft.mode !== 'routes') {
      return null;
    }
    const routes: Record<string, string> = {};
    for (const row of draft.routes) {
      if (row.value.trim() && row.account) {
        routes[row.value.trim()] = row.account;
      }
    }
    return routes;
  }

  protected tryIt(): void {
    const draft = this.draft();
    const file = this.file();
    if (!draft || !file || this.trying()) {
      return;
    }
    this.trying.set(true);
    this.triedSource = draft.source;
    this.tryFailed.set(null);
    const account = draft.mode === 'single' ? draft.account || null : null;
    this.api.tryImporter(this.bookId, draft.source, file, this.routesOf(draft), account).subscribe({
      next: (result) => {
        this.trying.set(false);
        this.tried.set(result);
      },
      error: (error: unknown) => {
        this.trying.set(false);
        this.tried.set(null);
        this.tryFailed.set(errorMessage(error) ?? 'Could not try the importer.');
      },
    });
  }

  /** What the target's accounts hold; cash until an account is chosen. */
  private promptContent(draft: Draft): PromptContent {
    const uids = draft.mode === 'single' ? [draft.account] : draft.routes.map((r) => r.account);
    const chosen = this.accounts().filter((a) => uids.includes(a.uid));
    const investments = chosen.filter((a) => a.type === 'Investment').length;
    if (!investments) {
      return 'cash';
    }
    return investments === chosen.length ? 'investment' : 'both';
  }

  protected showPrompt(): void {
    const draft = this.draft();
    if (!draft) {
      return;
    }
    this.dialog.open<AssistantPromptDialog, AssistantPromptData>(AssistantPromptDialog, {
      data: {
        bookId: this.bookId,
        content: this.promptContent(draft),
        routed: draft.mode === 'routes',
      },
      width: '720px',
      maxWidth: '95vw',
    });
  }

  /** Copies what went wrong in the last try, with the script, as a reply to the assistant. */
  protected copyProblems(result: TryResult): void {
    const problems = result.error
      ? [(result.error.line === null ? '' : `Line ${result.error.line}: `) + result.error.message]
      : result.problems;
    const text = [
      'The app reported a problem with the script. Fix it and reply with the whole corrected script.',
      `THE PROBLEM\n${problems.join('\n')}`,
      `THE SCRIPT I RAN\n${this.triedSource.trim()}`,
    ].join('\n\n');
    this.snackBar.open(
      this.clipboard.copy(text + '\n')
        ? 'Copied. Paste it into your conversation with the assistant.'
        : "Couldn't copy the error.",
      'Dismiss',
      { duration: 6000 },
    );
  }

  protected cell(value: unknown): string {
    return value === null || value === undefined ? '' : String(value);
  }

  protected canSave(): boolean {
    const draft = this.draft();
    return !!draft && this.dirty() && !this.saving() && !!draft.name.trim();
  }

  /** Routing rows the server would drop or merge: half-filled ones and repeated values. */
  private routeProblems(draft: Draft): string[] {
    if (draft.mode !== 'routes') {
      return [];
    }
    const problems: string[] = [];
    const seen = new Set<string>();
    const repeated = new Set<string>();
    draft.routes.forEach((row, i) => {
      const value = row.value.trim();
      if (!value || !row.account) {
        if (value || row.account) {
          problems.push(`Routing row ${i + 1} needs both a value and an account.`);
        }
        return;
      }
      if (seen.has(value) && !repeated.has(value)) {
        repeated.add(value);
        problems.push(`Routing value '${value}' is listed twice.`);
      }
      seen.add(value);
    });
    return problems;
  }

  protected save(): void {
    const draft = this.draft();
    const selected = this.selection();
    if (!draft || !selected || !this.canSave()) {
      return;
    }
    const body: ImporterBody = {
      base_update: this.list()?.base_update ?? null,
      name: draft.name.trim(),
      source: draft.source,
      account_uid: draft.mode === 'single' ? draft.account || null : null,
      routes: this.routesOf(draft),
    };
    this.error.set(null);
    this.stale.set(false);
    this.sourceErrors.set([]);
    this.nameErrors.set([]);
    const routeProblems = this.routeProblems(draft);
    this.otherErrors.set(routeProblems);
    if (routeProblems.length) {
      return;
    }
    this.saving.set(true);
    const call =
      selected === 'new'
        ? this.api.addImporter(this.bookId, body)
        : this.api.saveImporter(this.bookId, selected.uid, body);
    call.subscribe({
      next: () => {
        this.saving.set(false);
        // A new importer's id is only known after reloading, so its editor closes.
        if (selected === 'new') {
          this.selection.set(null);
        }
        this.baseline.set(JSON.stringify(draft));
        this.saved();
      },
      error: (error: unknown) => {
        this.saving.set(false);
        this.fail(error, 'Could not save.');
      },
    });
  }

  protected remove(item?: Importer): void {
    const selected = this.selection();
    const draft = this.draft();
    const uid = item?.importer_uid ?? (selected && selected !== 'new' ? selected.uid : null);
    const name = item?.name ?? draft?.name;
    if (!uid || name === undefined) {
      return;
    }
    this.dialog
      .open(ConfirmDialog, {
        data: {
          title: `Delete ${name}?`,
          message: 'The importer will be removed. Entries it imported stay.',
          confirmLabel: 'Delete',
        },
      })
      .afterClosed()
      .subscribe((confirmed) => {
        if (confirmed !== true) {
          return;
        }
        this.error.set(null);
        this.stale.set(false);
        this.api
          .deleteImporter(this.bookId, uid, this.list()?.base_update ?? null)
          .subscribe({
            next: () => {
              this.baseline.set(JSON.stringify(this.draft()));
              this.selection.set(null);
              this.saved();
            },
            error: (e: unknown) => this.fail(e, 'Could not delete.'),
          });
      });
  }

  private fail(error: unknown, fallback: string): void {
    const problems = fieldErrors(error);
    if (problems) {
      this.sortProblems(problems);
      return;
    }
    this.stale.set(isStale(error));
    this.error.set(errorMessage(error) ?? fallback);
  }

  /** Source problems go under the textarea (a line each), name problems under the name. */
  private sortProblems(problems: FieldError[]): void {
    const lines = (p: FieldError) => p.msg.split('\n').filter((l) => l.trim());
    const field = (p: FieldError) => (p.loc[0] === 'body' ? p.loc[1] : p.loc[0]);
    this.sourceErrors.set(problems.filter((p) => field(p) === 'source').flatMap(lines));
    this.nameErrors.set(problems.filter((p) => field(p) === 'name').flatMap(lines));
    this.otherErrors.set(
      problems.filter((p) => field(p) !== 'source' && field(p) !== 'name').flatMap(lines),
    );
  }

  /** The Reload button of a stale error. */
  protected reloadStale(): void {
    this.error.set(null);
    this.stale.set(false);
    // Only the base update is refreshed; the typed draft stays for another Save.
    this.api.importers(this.bookId).subscribe({
      next: (list) => this.list.set(list),
      error: (error: unknown) => this.error.set(errorMessage(error) ?? 'Could not load importers.'),
    });
  }

  private saved(): void {
    this.books.afterSave(this.bookId).subscribe({ complete: () => this.reload() });
  }
}
