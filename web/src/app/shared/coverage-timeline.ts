import { AccountCoverage, CoverageBlock } from '../core/models';
import { VINTAGE_FLOOR, vintageRanks } from './chart-theme';

/** Pure helpers for the coverage timeline: time scale, axis ticks, vintage ranks, cascades. */

export const DAY_MS = 86_400_000;
/** A block is drawn at least this wide, so a one-day block on a long timeline stays clickable. */
export const MIN_BLOCK_PX = 3;
/** Axis ticks are spread at least this far apart (on average). */
export const MIN_TICK_GAP_PX = 60;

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

/** Rank of every vintage shown, as the legend ranks them: oldest VINTAGE_FLOOR, newest 1. */
export function vintageRankMap(accounts: AccountCoverage[]): Map<string | null, number> {
  const known = [
    ...new Set(accounts.flatMap((a) => a.blocks.map((b) => b.vintage)).filter((v) => v !== null)),
  ].sort();
  const ranks = vintageRanks(known.length);
  const map = new Map<string | null, number>(known.map((v, i) => [v, ranks[i]]));
  map.set(null, VINTAGE_FLOOR);
  return map;
}

/** The blocks removed with the one starting on `start`: it and the account's later blocks. */
export function cascade(account: AccountCoverage, start: string): CoverageBlock[] {
  return account.blocks
    .filter((b) => b.start >= start)
    .sort((a, b) => a.start.localeCompare(b.start));
}
