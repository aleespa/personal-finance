import { Position } from '../../core/models';

/** A current holding for tests, with `overrides`. */
export function position(overrides: Partial<Position> = {}): Position {
  return {
    isin: 'GB0000000001',
    name: 'Alpha Fund',
    ticker: 'AAA.L',
    status: 'current',
    shares: 10,
    avg_cost: 9,
    price: 11,
    price_date: '2025-03-01',
    price_source: 'market',
    cost_basis: 90,
    market_value: 110,
    unrealized: 20,
    unrealized_pct: 0.2222,
    weight: 1,
    realized: 0,
    realized_year: 0,
    sales_year: 0,
    dividends: 0,
    dividends_12m: 0,
    first_bought: '2024-01-02',
    last_trade: '2024-06-01',
    accounts: [{ account: 'Broker ISA', shares: 10, cost_basis: 90, market_value: 110 }],
    trades: [
      { date: '2024-01-02', account: 'Broker ISA', type: 'Buy', shares: 10, price: 9, amount: 90 },
    ],
    ...overrides,
  };
}
