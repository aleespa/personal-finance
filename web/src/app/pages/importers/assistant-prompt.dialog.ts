import { Clipboard } from '@angular/cdk/clipboard';
import { httpResource } from '@angular/common/http';
import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { MatButtonModule } from '@angular/material/button';
import { MatButtonToggleModule } from '@angular/material/button-toggle';
import { MAT_DIALOG_DATA, MatDialogModule } from '@angular/material/dialog';
import { MatIconModule } from '@angular/material/icon';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';

import { errorMessage } from '../../shared/errors';
import { valueOf } from '../../shared/resource';

/** What the bank file holds: it decides which columns the prompt asks for. */
export type PromptContent = 'cash' | 'investment' | 'both';

export interface AssistantPromptData {
  bookId: string;
  content: PromptContent;
  /** Whether the importer has a routing table. */
  routed: boolean;
}

/** Shows the prompt to send to an AI assistant with a bank file, and copies it. */
@Component({
  selector: 'app-assistant-prompt-dialog',
  imports: [
    MatButtonModule,
    MatButtonToggleModule,
    MatDialogModule,
    MatIconModule,
    MatProgressSpinnerModule,
  ],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <h2 mat-dialog-title>Write the script with an AI assistant</h2>
    <mat-dialog-content>
      <ol class="steps">
        <li>Copy this prompt and paste it into your assistant.</li>
        <li>Attach the bank file and send both.</li>
        <li>Paste the script it writes into Script, then try it with the same file.</li>
      </ol>
      <p class="note">
        The file contains your transactions and may include your account number. Only attach it to
        an assistant you trust with them. Read the script before you try it: it runs on the computer
        this app runs on.
      </p>
      <mat-button-toggle-group
        class="content"
        aria-label="What the file contains"
        hideSingleSelectionIndicator
        [value]="content()"
        (change)="choose($event.value)"
      >
        <mat-button-toggle value="cash">Bank account or card</mat-button-toggle>
        <mat-button-toggle value="investment">Investments</mat-button-toggle>
        @if (data.routed) {
          <mat-button-toggle value="both">Both</mat-button-toggle>
        }
      </mat-button-toggle-group>
      @if (error(); as message) {
        <p class="error" role="alert">{{ message }}</p>
      } @else if (prompt(); as text) {
        <textarea class="prompt" readonly rows="14" aria-label="Prompt" [value]="text"></textarea>
      } @else {
        <div class="loading"><mat-spinner diameter="32" /></div>
      }
      <p class="status" role="status">{{ status() }}</p>
    </mat-dialog-content>
    <mat-dialog-actions align="end">
      <button matButton type="button" mat-dialog-close>Close</button>
      <button matButton="filled" type="button" class="copy" [disabled]="!prompt()" (click)="copy()">
        <mat-icon>content_copy</mat-icon>Copy prompt
      </button>
    </mat-dialog-actions>
  `,
  styles: `
    .steps {
      margin: 0 0 12px;
      padding-left: 20px;
    }
    .note {
      margin: 0 0 16px;
      color: var(--mat-sys-on-surface-variant);
    }
    .prompt {
      display: block;
      width: 100%;
      box-sizing: border-box;
      margin-top: 12px;
      padding: 12px;
      resize: vertical;
      border: 1px solid var(--mat-sys-outline-variant);
      border-radius: 8px;
      background: var(--mat-sys-surface-container-low);
      color: var(--mat-sys-on-surface);
      font-family: ui-monospace, Consolas, 'Courier New', monospace;
      font-size: 12px;
    }
    .loading {
      display: flex;
      justify-content: center;
      padding: 48px;
    }
    .status {
      min-height: 20px;
      margin: 8px 0 0;
    }
    .error {
      color: var(--mat-sys-error);
    }
  `,
})
export class AssistantPromptDialog {
  protected readonly data = inject<AssistantPromptData>(MAT_DIALOG_DATA);
  private readonly clipboard = inject(Clipboard);

  protected readonly content = signal(this.data.content);
  protected readonly status = signal('');
  private readonly loaded = httpResource<{ prompt: string }>(() => ({
    url: `/api/books/${this.data.bookId}/importers/prompt`,
    params: { content: this.content(), routed: this.data.routed },
  }));
  protected readonly prompt = computed(() => valueOf(this.loaded)?.prompt);
  protected readonly error = computed(() => errorMessage(this.loaded.error()));

  protected choose(content: PromptContent): void {
    this.content.set(content);
    this.status.set('');
  }

  protected copy(): void {
    // Not navigator.clipboard: browsers withhold it from a server reached over plain HTTP.
    const copied = this.clipboard.copy(this.prompt() ?? '');
    this.status.set(
      copied
        ? 'Copied. Paste it into your assistant and attach the file.'
        : "Couldn't copy. Select the text above and copy it.",
    );
  }
}
