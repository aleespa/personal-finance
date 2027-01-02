import { AccountCoverage, CoverageBlock } from '../core/models';
import {
  DAY_MS,
  EDGE_PX,
  MAX_VISIBLE_MS,
  MIN_BLOCK_PX,
  cascade,
  dayMs,
  spanX,
  timeTicks,
  timelineWidth,
} from './coverage-timeline';

function block(start: string, end: string, vintage: string | null = null): CoverageBlock {
  return { start, end, update: 1, vintage };
}

function account(blocks: CoverageBlock[]): AccountCoverage {
  return {
    id: 'Bank A',
    uid: 'u1',
    covered_from: blocks[0]?.start ?? null,
    covered_through: blocks.at(-1)?.end ?? null,
    behind: false,
    shade: ['#2a78d4', 0, 1],
    blocks,
    gaps: [],
  };
}

describe('coverage timeline helpers', () => {
  it('maps days onto the width', () => {
    const s = { startMs: dayMs('2025-01-01'), endMs: dayMs('2025-01-11'), width: 100 };
    expect(spanX(s, '2025-01-01', '2025-01-05')).toEqual({ x: 0, width: 50 });
  });

  it('keeps a one-day block at least MIN_BLOCK_PX wide', () => {
    const s = { startMs: dayMs('2015-01-01'), endMs: dayMs('2025-01-01'), width: 300 };
    expect(spanX(s, '2020-06-01', '2020-06-01').width).toBe(MIN_BLOCK_PX);
  });

  it('fits up to five years in the view and makes a longer range wider', () => {
    const end = dayMs('2025-01-01');
    expect(timelineWidth(end - 365 * DAY_MS, end, 800)).toBe(800 - 2 * EDGE_PX);
    expect(timelineWidth(end - MAX_VISIBLE_MS, end, 800)).toBe(800 - 2 * EDGE_PX);
    // Five years fill the view up to the edge on the right, so ten take twice that.
    expect(timelineWidth(end - 2 * MAX_VISIBLE_MS, end, 800)).toBe(2 * (800 - EDGE_PX));
  });

  it('uses month ticks on a short range', () => {
    const s = { startMs: dayMs('2025-01-01'), endMs: dayMs('2025-04-02'), width: 600 };
    expect(timeTicks(s).map((t) => t.label)).toEqual([
      'Jan 2025',
      'Feb 2025',
      'Mar 2025',
      'Apr 2025',
    ]);
  });

  it('uses year ticks on a long range', () => {
    const s = { startMs: dayMs('2015-01-01'), endMs: dayMs('2025-01-02'), width: 600 };
    const labels = timeTicks(s).map((t) => t.label);
    expect(labels.length).toBe(11);
    expect(labels.every((l) => /^\d{4}$/.test(l))).toBe(true);
  });

  it("cascades from a block to the account's later blocks", () => {
    const jan = block('2025-01-01', '2025-01-31');
    const feb = block('2025-02-01', '2025-02-28');
    const mar = block('2025-03-01', '2025-03-31');
    expect(cascade(account([mar, jan, feb]), '2025-02-01')).toEqual([feb, mar]);
  });
});
