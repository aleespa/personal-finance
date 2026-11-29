import type { Sort } from '@angular/material/sort';

/** Rows ordered by a MatSort state; with no active column the input order is kept. */
export function sortRows<T>(
  rows: readonly T[],
  sort: Sort,
  keys: Record<string, (row: T) => string | number>,
): T[] {
  const key = keys[sort.active];
  if (!key || !sort.direction) return [...rows];
  const sign = sort.direction === 'asc' ? 1 : -1;
  return [...rows].sort((a, b) => {
    const x = key(a);
    const y = key(b);
    const order =
      typeof x === 'number' && typeof y === 'number'
        ? x - y
        : String(x).localeCompare(String(y), undefined, { sensitivity: 'base' });
    return sign * order;
  });
}
