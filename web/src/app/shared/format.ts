const gbp = new Intl.NumberFormat('en-GB', {
  style: 'currency',
  currency: 'GBP',
  maximumFractionDigits: 0,
});

const signedGbp = new Intl.NumberFormat('en-GB', {
  style: 'currency',
  currency: 'GBP',
  maximumFractionDigits: 0,
  signDisplay: 'exceptZero',
});

const gbpPence = new Intl.NumberFormat('en-GB', {
  style: 'currency',
  currency: 'GBP',
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

const signedGbpPence = new Intl.NumberFormat('en-GB', {
  style: 'currency',
  currency: 'GBP',
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
  signDisplay: 'exceptZero',
});

const integer = new Intl.NumberFormat('en-GB');

export const formatGbp = (value: number): string => gbp.format(value);
export const formatSignedGbp = (value: number): string => signedGbp.format(value);
export const formatGbpPence = (value: number): string => gbpPence.format(value);
export const formatSignedGbpPence = (value: number): string => signedGbpPence.format(value);
export const formatInteger = (value: number): string => integer.format(value);

const percent = new Intl.NumberFormat('en-GB', { style: 'percent', maximumFractionDigits: 1 });
const shortDate = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });

export const formatPercent = (value: number): string => percent.format(value);

/** '2025-08-08' -> '8 Aug 2025'. Parsed as a local date so it doesn't shift by time zone. */
export function formatIsoDate(value: string): string {
  const [year, month, day] = value.split('-').map(Number);
  return shortDate.format(new Date(year, month - 1, day));
}

/** '2025-08-08' -> '08/08/2025'. */
export function formatDmy(value: string): string {
  const [year, month, day] = value.split('-');
  return `${day}/${month}/${year}`;
}
