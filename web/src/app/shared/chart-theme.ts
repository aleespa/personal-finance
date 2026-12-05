import { ThemeMode } from '../core/theme.service';
import { ensureContrast, shadeOnSurface } from './contrast';

/**
 * Chart chrome and colours per theme. Categorical slots come from the
 * dataviz reference palette (validated against Material's azure surfaces);
 * the order is part of its colour-blind safety, so keep it. The light list
 * must match CATEGORICAL in personal_finance/figures/colors.py.
 */
const TOKENS = {
  light: {
    ink: '#0b0b0b',
    secondary: '#52514e',
    muted: '#898781',
    grid: '#e1e0d9',
    baseline: '#c3c2b7',
    surface: '#faf9fd',
    divergingMid: '#f0efec',
    // One-hue sequential ends (low, high); must match SEQUENTIAL in colors.py.
    sequential: ['#cde2fb', '#184f95'],
    colorway: ['#2a78d6', '#eb6834', '#1baf7a', '#eda100', '#e87ba4', '#008300', '#6250d6', '#e34948'],
  },
  dark: {
    ink: '#f0efec',
    secondary: '#c3c2b7',
    muted: '#898781',
    grid: '#2c2c2a',
    baseline: '#383835',
    surface: '#121316',
    divergingMid: '#383835',
    // On the dark surface, low recedes towards the background and high is brightest.
    sequential: ['#184f95', '#86b6ef'],
    colorway: ['#3987e5', '#d95926', '#199e70', '#c98500', '#d55181', '#008300', '#9085e9', '#e66767'],
  },
} as const;

/** Quick picks for bank colours: the light categorical palette. */
export const BANK_PALETTE: readonly string[] = TOKENS.light.colorway;

type Tokens = (typeof TOKENS)[ThemeMode];
type Layout = Record<string, unknown>;

const FONT_FAMILY = 'Roboto, system-ui, "Segoe UI", sans-serif';

type Trace = Record<string, unknown>;

/**
 * Light-mode colours the server uses -> their dark-mode steps: each
 * categorical slot, and the text colour (used for "total" series).
 */
const DARK_SLOT = new Map<string, string>([
  ...TOKENS.light.colorway.map((light, i): [string, string] => [light, TOKENS.dark.colorway[i]]),
  [TOKENS.light.ink, TOKENS.dark.ink],
]);

/**
 * Returns `data` themed for `mode`. Palette colours arrive as the light
 * categorical steps; in dark mode each becomes its validated dark step. Any
 * other explicit colour (bank brand colours) is nudged just far enough to
 * reach 3:1 contrast on the surface: lighter for near-black brands in dark
 * mode, darker for pale ones in light mode. Bars and treemap tiles get a thin
 * surface-coloured outline, so stacked segments and same-coloured tiles stay
 * apart. Heatmaps marked `meta: 'sequential'` get the theme's one-hue scale.
 */
export function themedData(data: Trace[], mode: ThemeMode): Trace[] {
  const surface = TOKENS[mode].surface;
  const recolor = (value: unknown): unknown => {
    if (typeof value === 'string') {
      const slot = value.toLowerCase();
      if (DARK_SLOT.has(slot)) {
        return mode === 'dark' ? DARK_SLOT.get(slot) : value;
      }
      return ensureContrast(value, surface);
    }
    return Array.isArray(value) ? value.map(recolor) : value;
  };
  /** An account's shade, rebuilt from its themed bank colour (`meta` from the server). */
  const shade = (meta: unknown): string | null => {
    if (!Array.isArray(meta) || typeof meta[0] !== 'string') return null;
    const [brand, index, count] = meta as [string, number, number];
    return shadeOnSurface(recolor(brand) as string, index, count, surface);
  };
  const isNumeric = (value: unknown): boolean =>
    typeof value === 'number' || (Array.isArray(value) && value.length > 0 && value.every((v) => typeof v === 'number'));

  return data.map((trace) => {
    const themed: Trace = { ...trace };
    const marker = trace['marker'] as Record<string, unknown> | undefined;
    if (marker) {
      const copy: Record<string, unknown> = { ...marker };
      for (const key of ['color', 'colors']) {
        if (key in copy) copy[key] = recolor(copy[key]);
      }
      const meta = trace['meta'] as { shade?: unknown; shades?: unknown[] } | undefined;
      const own = shade(meta?.shade);
      if (own) copy['color'] = own;
      if (Array.isArray(meta?.shades) && Array.isArray(copy['colors'])) {
        copy['colors'] = (copy['colors'] as unknown[]).map((c, i) => shade(meta.shades![i]) ?? c);
      }
      if (trace['type'] === 'bar' || trace['type'] === 'treemap') {
        const width = trace['type'] === 'treemap' ? 2 : 1;
        copy['line'] = { ...(marker['line'] as Record<string, unknown> | undefined), color: surface, width };
      }
      themed['marker'] = copy;
    }
    if (trace['meta'] === 'sequential') {
      const [low, high] = TOKENS[mode].sequential;
      const scale = [
        [0, low],
        [1, high],
      ];
      if (marker && isNumeric(marker['color'])) {
        // Numeric marker colours (coverage blocks, ranked 0..1) follow the theme's scale.
        const copy: Record<string, unknown> = { ...(themed['marker'] as Record<string, unknown>), colorscale: scale };
        const pattern = marker['pattern'] as Record<string, unknown> | undefined;
        if (pattern) copy['pattern'] = { ...pattern, fgcolor: surface };
        themed['marker'] = copy;
      } else {
        themed['colorscale'] = scale;
      }
    }
    const line = trace['line'] as Record<string, unknown> | undefined;
    if (line && 'color' in line) {
      themed['line'] = { ...line, color: recolor(line['color']) };
    }
    return themed;
  });
}

export interface ThemeOptions {
  /** Add Plotly's range slider under the x axis. */
  rangeSlider?: boolean;
}

/**
 * Returns `layout` restyled for the theme. The server strips Plotly's template,
 * so this supplies the chrome. The card shows the title, so the figure's own
 * title and fixed height are dropped and the plot fills its container.
 */
export function themedLayout(layout: Layout, mode: ThemeMode, options: ThemeOptions = {}): Layout {
  const t = TOKENS[mode];
  const themed: Layout = {
    ...layout,
    title: undefined,
    height: undefined,
    autosize: true,
    margin: { r: 16, b: 48, l: 64, ...(layout['margin'] as Layout | undefined), t: 16 },
    paper_bgcolor: 'rgba(0,0,0,0)',
    plot_bgcolor: 'rgba(0,0,0,0)',
    colorway: t.colorway,
    font: { family: FONT_FAMILY, color: t.secondary, size: 12 },
    hoverlabel: {
      bgcolor: t.surface,
      bordercolor: t.baseline,
      font: { family: FONT_FAMILY, color: t.ink },
    },
    legend: {
      ...(layout['legend'] as Layout | undefined),
      bgcolor: 'rgba(0,0,0,0)',
      font: { color: t.secondary },
    },
  };

  for (const key of Object.keys(layout)) {
    if (/^[xy]axis\d*$/.test(key)) {
      themed[key] = themedAxis(layout[key] as Layout, t);
    }
  }
  if (options.rangeSlider) {
    themed['xaxis'] = {
      ...(themed['xaxis'] as Layout | undefined),
      rangeslider: { visible: true, thickness: 0.08, bgcolor: 'rgba(0,0,0,0)', bordercolor: t.baseline },
    };
  }
  if (layout['coloraxis']) {
    // Diverging blue <-> red with a neutral midpoint at zero.
    themed['coloraxis'] = {
      ...(layout['coloraxis'] as Layout),
      cmid: 0,
      colorscale: [
        [0, t.colorway[0]],
        [0.5, t.divergingMid],
        [1, t.colorway[7]],
      ],
      colorbar: { tickfont: { color: t.muted }, outlinewidth: 0 },
    };
  }
  return themed;
}

function themedAxis(axis: Layout | undefined, t: Tokens): Layout {
  const title = axis?.['title'];
  return {
    ...axis,
    gridcolor: t.grid,
    gridwidth: 1,
    zerolinecolor: t.baseline,
    linecolor: t.baseline,
    tickfont: { color: t.muted },
    title:
      typeof title === 'object' && title !== null
        ? { ...(title as Layout), font: { color: t.secondary } }
        : title,
    automargin: true,
  };
}

const hexChannels = (hex: string): number[] => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));

/** The theme's sequential colour at `rank` (0 = low end, 1 = high end), as the charts draw it. */
export function sequentialColor(rank: number, mode: ThemeMode): string {
  const [low, high] = TOKENS[mode].sequential.map(hexChannels);
  const mix = low.map((c, i) => Math.round(c + (high[i] - c) * rank));
  return `#${mix.map((c) => c.toString(16).padStart(2, '0')).join('')}`;
}

/**
 * Lowest vintage rank, so the oldest coverage still stands out from the surface. Used by the
 * coverage timeline and its legend (the only place vintage ranks are defined).
 */
export const VINTAGE_FLOOR = 0.35;

/**
 * Ranks of `count` vintages, oldest first, on [VINTAGE_FLOOR, 1]: the newest is 1 (the most
 * prominent end of the theme's scale), and a single vintage is 1. An unknown vintage uses
 * VINTAGE_FLOOR.
 */
export function vintageRanks(count: number): number[] {
  return Array.from(
    { length: count },
    (_, i) => VINTAGE_FLOOR + (1 - VINTAGE_FLOOR) * (count > 1 ? i / (count - 1) : 1),
  );
}

/** Colours of the coverage chart's gap and behind segments, as the charts draw them. */
export function coverageStatusColors(mode: ThemeMode): { gap: string; behind: string } {
  const surface = TOKENS[mode].surface;
  return { gap: ensureContrast('#d03b3b', surface), behind: ensureContrast('#898781', surface) };
}
