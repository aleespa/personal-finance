import { parseIsoDate } from './dates';

/** Formats amounts in one currency: whole units or with decimals, optionally with a + sign. */
export interface MoneyFormat {
  whole(value: number): string;
  signedWhole(value: number): string;
  exact(value: number): string;
  signedExact(value: number): string;
}

const formats = new Map<string, MoneyFormat>();

/** The formats for a currency code, e.g. "MX$1,200" for MXN; made once per currency. */
export function moneyFormat(currency: string): MoneyFormat {
  let format = formats.get(currency);
  if (!format) {
    const make = (digits: number, signed: boolean) => {
      const number = new Intl.NumberFormat('en-GB', {
        style: 'currency',
        currency,
        minimumFractionDigits: digits,
        maximumFractionDigits: digits,
        signDisplay: signed ? 'exceptZero' : 'auto',
      });
      return (value: number) => number.format(value);
    };
    format = {
      whole: make(0, false),
      signedWhole: make(0, true),
      exact: make(2, false),
      signedExact: make(2, true),
    };
    formats.set(currency, format);
  }
  return format;
}

const gbp = moneyFormat('GBP');
const integer = new Intl.NumberFormat('en-GB');

export const formatGbp = gbp.whole;
export const formatSignedGbp = gbp.signedWhole;
export const formatGbpPence = gbp.exact;
export const formatSignedGbpPence = gbp.signedExact;
export const formatInteger = (value: number): string => integer.format(value);

const percent = new Intl.NumberFormat('en-GB', { style: 'percent', maximumFractionDigits: 1 });
const shortDate = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });

export const formatPercent = (value: number): string => percent.format(value);

const signedPercent = new Intl.NumberFormat('en-GB', {
  style: 'percent',
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
  signDisplay: 'exceptZero',
});

/** Always one decimal, with a sign: '+4.0%'. */
export const formatSignedPercent = (value: number): string => signedPercent.format(value);

/** '2025-08-08' -> '8 Aug 2025'. Parsed as a local date so it doesn't shift by time zone. */
export function formatIsoDate(value: string): string {
  return shortDate.format(parseIsoDate(value));
}

/** '2025-08-08' -> '08/08/2025'. */
export function formatDmy(value: string): string {
  const [year, month, day] = value.split('-');
  return `${day}/${month}/${year}`;
}

/** What to say beside a total gain about the current holdings without a market price:
 * left out of it, or all of them (`current`). */
export function unpricedNote(unpriced: number, current?: number): string | null {
  if (!unpriced) return null;
  if (unpriced === current) return 'No market prices found';
  return `${unpriced} ${unpriced === 1 ? 'holding' : 'holdings'} without a market price left out`;
}
