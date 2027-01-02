import { AccountCoverage, CoverageBlock } from '../core/models';

/** Pure helpers for the coverage timeline: time scale, axis ticks, cascades. */

export const DAY_MS = 86_400_000;
/** A block is drawn at least this wide, so a one-day block on a long timeline stays clickable. */
export const MIN_BLOCK_PX = 3;
/** Axis ticks are spread at least this far apart (on average). */
export const MIN_TICK_GAP_PX = 60;
/** The most time shown at once; a longer timeline scrolls. */
export const MAX_VISIBLE_MS = 5 * 365.25 * DAY_MS;
/** Room at each end of the drawing for half a tick label. */
export const EDGE_PX = 28;

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/** UTC midnight of a `yyyy-mm-dd` date. */
export function dayMs(iso: string): number {
  const [y, m, d] = iso.slice(0, 10).split('-').map(Number);
  return Date.UTC(y, m - 1, d);
}

/** Maps time (ms) linearly onto `[0, width]`. */
export interface TimeScale {
  startMs: number;
  endMs: number;
  width: number;
}

/**
 * The width to draw `[startMs, endMs]` at (edges excluded) in a view `viewWidth` wide: it fits the
 * view up to MAX_VISIBLE_MS, and beyond that the last MAX_VISIBLE_MS fill the view.
 */
export function timelineWidth(startMs: number, endMs: number, viewWidth: number): number {
  const span = endMs - startMs;
  return span <= MAX_VISIBLE_MS
    ? Math.max(viewWidth - 2 * EDGE_PX, 0)
    : (Math.max(viewWidth - EDGE_PX, 0) * span) / MAX_VISIBLE_MS;
}

export function xAt(scale: TimeScale, ms: number): number {
  const span = scale.endMs - scale.startMs;
  return span > 0 ? ((ms - scale.startMs) / span) * scale.width : 0;
}

/** From `start`'s midnight to the day after `end`, at least MIN_BLOCK_PX wide. */
export function spanX(scale: TimeScale, start: string, end: string): { x: number; width: number } {
  const x = xAt(scale, dayMs(start));
  const width = xAt(scale, dayMs(end) + DAY_MS) - x;
  return { x, width: Math.max(width, MIN_BLOCK_PX) };
}

/**
 * Ticks at month, quarter or year starts: the finest step whose ticks are on average at least
 * MIN_TICK_GAP_PX apart, else years.
 */
export function timeTicks(scale: TimeScale): { ms: number; label: string }[] {
  for (const step of [1, 3, 12]) {
    const ticks = monthStarts(scale, step);
    const gap = ticks.length > 1 ? xAt(scale, ticks.at(-1)!) - xAt(scale, ticks[0]) : Infinity;
    if (step === 12 || gap / Math.max(ticks.length - 1, 1) >= MIN_TICK_GAP_PX) {
      return ticks.map((ms) => {
        const d = new Date(ms);
        const label =
          step === 12
            ? `${d.getUTCFullYear()}`
            : `${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()}`;
        return { ms, label };
      });
    }
  }
  return [];
}

function monthStarts(scale: TimeScale, step: number): number[] {
  const first = new Date(scale.startMs);
  let year = first.getUTCFullYear();
  let month = first.getUTCMonth();
  // First month start on or after the range start that falls on the step (quarters, years).
  if (Date.UTC(year, month, 1) < scale.startMs) {
    month += 1;
  }
  while (month % step !== 0) {
    month += 1;
  }
  const ticks: number[] = [];
  for (let ms = Date.UTC(year, month, 1); ms <= scale.endMs; ms = Date.UTC(year, month, 1)) {
    ticks.push(ms);
    month += step;
    if (month >= 12) {
      year += Math.floor(month / 12);
      month %= 12;
    }
  }
  return ticks;
}

/** The blocks removed with the one starting on `start`: it and the account's later blocks. */
export function cascade(account: AccountCoverage, start: string): CoverageBlock[] {
  return account.blocks
    .filter((b) => b.start >= start)
    .sort((a, b) => a.start.localeCompare(b.start));
}
