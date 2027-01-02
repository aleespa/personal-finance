/** Parses an ISO date (YYYY-MM-DD) as a local date, so it doesn't shift by time zone. */
export function parseIsoDate(value: string): Date {
  const [year, month, day] = value.split('-').map(Number);
  return new Date(year, month - 1, day);
}

/** Formats a local date as YYYY-MM-DD. */
export function toIsoDate(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

/** The day after an ISO date, as YYYY-MM-DD. */
export function nextIsoDay(value: string): string {
  const date = parseIsoDate(value);
  date.setDate(date.getDate() + 1);
  return toIsoDate(date);
}

/** Formats a local date as a naive ISO datetime (no time zone), as the API requires. */
export function toNaiveIso(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${toIsoDate(date)}T${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`;
}
