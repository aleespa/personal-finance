import { Signal, computed } from '@angular/core';
import {
  AllCommunityModule,
  ModuleRegistry,
  type Theme,
  colorSchemeDark,
  colorSchemeLight,
  themeQuartz,
} from 'ag-grid-community';

import { ThemeService } from '../core/theme.service';

ModuleRegistry.registerModules([AllCommunityModule]);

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
