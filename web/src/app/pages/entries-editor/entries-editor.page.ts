import { ChangeDetectionStrategy, Component } from '@angular/core';

@Component({
  selector: 'app-entries-editor-page',
  template: '<h1>Entries</h1>',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class EntriesEditorPage {
  hasUnsavedChanges(): boolean {
    return false;
  }
}
