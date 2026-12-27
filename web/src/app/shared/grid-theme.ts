import { Signal, computed } from '@angular/core';
import {
  CellStyleModule,
  ClientSideRowModelModule,
  DateEditorModule,
  ModuleRegistry,
  NumberEditorModule,
  RowApiModule,
  RowSelectionModule,
  RowStyleModule,
  SelectEditorModule,
  TextEditorModule,
  type Theme,
  TooltipModule,
  ValidationModule,
  colorSchemeDark,
  colorSchemeLight,
  themeQuartz,
} from 'ag-grid-community';

import { ThemeService } from '../core/theme.service';

// Only what the grids use: all of AG Grid is a third bigger. Using a feature whose
// module is missing here logs an error in the browser's console.
ModuleRegistry.registerModules([
  CellStyleModule,
  ClientSideRowModelModule,
  DateEditorModule,
  NumberEditorModule,
  RowApiModule,
  RowSelectionModule,
  RowStyleModule,
  SelectEditorModule,
  TextEditorModule,
  TooltipModule,
]);

// Explains those errors, in development and tests only.
declare const ngDevMode: unknown;
if (ngDevMode) {
  ModuleRegistry.registerModules([ValidationModule]);
}

// AG Grid styled with Material's tokens, so grids follow the light/dark toggle.
const GRID_PARAMS = {
  fontFamily: 'Roboto, system-ui, "Segoe UI", sans-serif',
  backgroundColor: 'var(--mat-sys-surface)',
  foregroundColor: 'var(--mat-sys-on-surface)',
  headerBackgroundColor: 'var(--mat-sys-surface-container)',
  borderColor: 'var(--mat-sys-outline-variant)',
  accentColor: 'var(--mat-sys-primary)',
};
const LIGHT_THEME = themeQuartz.withPart(colorSchemeLight).withParams(GRID_PARAMS);
const DARK_THEME = themeQuartz.withPart(colorSchemeDark).withParams(GRID_PARAMS);

/** The AG Grid theme for the current light/dark mode. */
export function gridTheme(theme: ThemeService): Signal<Theme> {
  return computed(() => (theme.mode() === 'dark' ? DARK_THEME : LIGHT_THEME));
}
