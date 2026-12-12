import { defaultComparison, positionsCsv, priceFlag } from './investments';
import { position } from './investments.testing';

describe('investments helpers', () => {
  it('flags a missing market price and an old one', () => {
    expect(priceFlag(position(), '2025-03-03')).toBeNull();
    expect(priceFlag(position({ price_source: 'trade' }), '2025-03-01')).toBe('trade');
    expect(priceFlag(position({ price_date: '2025-02-20' }), '2025-03-01')).toBe('stale');
    expect(priceFlag(position({ status: 'closed', price_source: null }), '2025-03-01')).toBeNull();
  });

  it('starts the comparison with the largest holdings that have a ticker', () => {
    const rows = [
      position({ ticker: 'A' }),
      position({ ticker: null }),
      position({ ticker: 'B' }),
      position({ ticker: 'C', status: 'closed' }),
    ];
    expect(defaultComparison(rows, 4)).toEqual(['A', 'B']);
  });

  it('writes the table as CSV, quoting where needed', () => {
    const csv = positionsCsv([position({ name: 'Alpha, "Acc"' })], {
      'AAA.L': { return_1y: 0.1, volatility_1y: 0.2, spark: [] },
    });
    const [header, row] = csv.trim().split('\n');
    expect(header.startsWith('Name,Ticker,ISIN')).toBe(true);
    expect(row.startsWith('"Alpha, ""Acc""",AAA.L,GB0000000001,current,Broker ISA,10,9,11')).toBe(
      true,
    );
    expect(row).toContain(',0.1,0.2,');
  });
});
