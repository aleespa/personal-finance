import { parseIsoDate, toIsoDate, toNaiveIso } from './dates';

describe('dates', () => {
  it('parses ISO dates as local dates', () => {
    const date = parseIsoDate('2025-03-09');
    expect([date.getFullYear(), date.getMonth(), date.getDate()]).toEqual([2025, 2, 9]);
  });

  it('round-trips', () => {
    expect(toIsoDate(parseIsoDate('2024-12-31'))).toBe('2024-12-31');
    expect(toIsoDate(parseIsoDate('2025-01-01'))).toBe('2025-01-01');
  });

  it('formats naive ISO datetimes without a zone', () => {
    expect(toNaiveIso(new Date(2025, 1, 28))).toBe('2025-02-28T00:00:00');
    expect(toNaiveIso(new Date(2025, 0, 5, 9, 4, 3))).toBe('2025-01-05T09:04:03');
  });
});
