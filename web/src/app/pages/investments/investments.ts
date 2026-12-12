import { Position, TickerReturn } from '../../core/models';
import { formatIsoDate } from '../../shared/format';

/** The comparison chart's line limit: the categorical palette has eight colours. */
export const MAX_COMPARE_LINES = 8;

/** A market price older than this many days (a long weekend is 3) is flagged as stale. */
export const STALE_DAYS = 4;

/** localStorage key of the comparison's benchmark ticker, shared by every Book. */
export const BENCHMARK_KEY = 'pf.investments.benchmark';

export type PriceFlag = 'trade' | 'stale' | null;

function days(from: string, to: string): number {
  return Math.round((Date.parse(to) - Date.parse(from)) / 86_400_000);
}

/**
 * Why a current holding's price needs a warning: no market price at all (the trade price
 * stands in), or a market price more than `STALE_DAYS` older than the version.
 */
export function priceFlag(position: Position, asOf: string): PriceFlag {
  if (position.status !== 'current') return null;
  if (position.price_source === 'trade') return 'trade';
  if (position.price_date && days(position.price_date, asOf) > STALE_DAYS) return 'stale';
  return null;
}

export function priceFlagText(position: Position, asOf: string): string {
  switch (priceFlag(position, asOf)) {
    case 'trade':
      return 'No market price found: the last trade price is used, so the gain is unknown.';
    case 'stale': {
      const age = days(position.price_date!, asOf);
      return `Last market price from ${formatIsoDate(position.price_date!)}, ${age} days old.`;
    }
    default:
      return position.price_date ? `Market price on ${formatIsoDate(position.price_date)}.` : '';
  }
}

/** The tickers the comparison starts with: the largest current holdings that have one. */
export function defaultComparison(positions: readonly Position[], count = 4): string[] {
  return positions
    .filter((p) => p.status === 'current' && p.ticker)
    .slice(0, count)
    .map((p) => p.ticker!);
}

function csvCell(value: string | number | null | undefined): string {
  if (value === null || value === undefined) return '';
  const text = String(value);
  return /[",\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

/** The holdings table as CSV, numbers unformatted. */
export function positionsCsv(
  positions: readonly Position[],
  returns: Record<string, TickerReturn> = {},
): string {
  const header = [
    'Name',
    'Ticker',
    'ISIN',
    'Status',
    'Accounts',
    'Shares',
    'Average cost',
    'Price',
    'Price date',
    'Price source',
    'Cost basis',
    'Market value',
    'Unrealized',
    'Unrealized %',
    'Weight',
    'Return 1Y',
    'Volatility 1Y',
    'Realized',
    'Dividends 12m',
    'Dividends',
    'First bought',
    'Last trade',
  ];
  const rows = positions.map((p) => {
    const r = p.ticker ? returns[p.ticker] : undefined;
    return [
      p.name,
      p.ticker,
      p.isin,
      p.status,
      p.accounts.map((a) => a.account).join('; '),
      p.shares,
      p.avg_cost,
      p.price,
      p.price_date,
      p.price_source,
      p.cost_basis,
      p.market_value,
      p.unrealized,
      p.unrealized_pct,
      p.weight,
      r?.return_1y,
      r?.volatility_1y,
      p.realized,
      p.dividends_12m,
      p.dividends,
      p.first_bought,
      p.last_trade,
    ];
  });
  return [header, ...rows].map((row) => row.map(csvCell).join(',')).join('\n') + '\n';
}
