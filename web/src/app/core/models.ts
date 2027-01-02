// Mirrors personal_finance/api/models.py.

export interface AccountInfo {
  id: string;
  uid: string;
  bank: string | null;
  type: string;
  currency: string;
  status: 'Active' | 'Closed';
}

export interface User {
  username: string;
  can_run_importers: boolean;
}

export interface BookInfo {
  id: string;
  name: string;
  created_at: string;
  latest_update: number | null;
  updates: number;
}

export interface UpdateInfo {
  seq: number;
  kind: string;
  summary: string;
  created_at: string;
  as_of: string;
  undone: boolean;
  has_file: boolean;
  file_name?: string | null;
  can_undo: boolean;
}

/** How the version's foreign-currency accounts were converted to pounds. */
export interface ExchangeRates {
  /** One line per currency, e.g. "MX$1 = £0.0421 on 24 Dec 2026". */
  rates: string[];
  warnings: string[];
}

export interface VersionMeta {
  book_id: string;
  update: number;
  as_of: string;
  accounts: AccountInfo[];
  date_min: string;
  date_max: string;
  years: number[];
  months: string[];
  has_holdings: boolean;
  exchange_rates: ExchangeRates;
}

export interface Summary {
  total_balance: number;
  delta_1y: number;
  total_credit: number;
  active_accounts: number;
  closed_accounts: number;
  debit_accounts: number;
  credit_accounts: number;
  transactions: number;
  /** Null without holdings, or when none has a market price. */
  unrealized_gains: number | null;
  /** Current holdings left out of `unrealized_gains`: no market price. */
  unpriced_holdings: number;
  accounts_with_gaps: number;
  accounts_behind: number;
}

export interface BalancesTable {
  columns: string[];
  /** Daily balances, newest first; null before an account's first entry. */
  rows: Record<string, number | string | null>[];
}

/** A Plotly figure as produced by `fig.to_json()` on the server. */
export interface PlotlyFigure {
  data: Record<string, unknown>[];
  layout: Record<string, unknown>;
}

export interface DatedValue {
  value: number;
  date: string;
}

/** Facts about one account, from GET /accounts. */
export interface AccountStats {
  id: string;
  bank: string | null;
  type: string;
  currency: string;
  status: 'Active' | 'Closed';
  /** Last four digits only. */
  account_number: string | null;
  /** In `balance_currency`, as every amount of the account. */
  balance: number;
  balance_currency: string;
  /** The balance in pounds; null when there is no exchange rate for the currency. */
  balance_gbp: number | null;
  /** Share of all positive balances; null for debts. */
  share_of_assets: number | null;
  change_1m: number;
  change_12m: number;
  change_ytd: number;
  average_12m: number;
  lowest: DatedValue | null;
  highest: DatedValue | null;
  largest_increase: DatedValue | null;
  largest_decrease: DatedValue | null;
  first_entry: string | null;
  last_entry: string | null;
  closed_date: string | null;
  age_years: number | null;
  entries: number;
  entries_per_month: number | null;
  /** YYYY-MM-DD; null when no block covers the account yet. */
  covered_through: string | null;
  gaps: number;
  gap_days: number;
  flag: 'gaps' | 'behind' | 'gaps_behind' | null;
  /** Weekly balances over the last year. */
  trend: number[];
}

export interface AccountsTable {
  accounts: AccountStats[];
}

export interface CoverageBlock {
  start: string;
  end: string;
  update: number | null;
  /** The date of the update that added the block. */
  vintage: string | null;
}

export interface CoverageGap {
  start: string;
  end: string;
  days: number;
}

export interface AccountCoverage {
  id: string;
  uid: string;
  covered_from: string | null;
  covered_through: string | null;
  /** Active and covered only up to before the version's date. */
  behind: boolean;
  /** [bank colour, index in the bank, accounts in the bank]; see `accountShade`. */
  shade: [string, number, number];
  blocks: CoverageBlock[];
  gaps: CoverageGap[];
}

/** GET /coverage: every account's blocks and gaps, in account order. */
export interface CoverageTable {
  end_date: string;
  accounts: AccountCoverage[];
}

export interface EntryColumn {
  field: string;
  header: string;
  kind: 'date' | 'text' | 'number' | 'money' | 'signed_money';
}

/** An account's entries, newest first. */
export interface EntriesTable {
  currency: string;
  columns: EntryColumn[];
  rows: Record<string, number | string | null>[];
}

// Mirrors personal_finance/api/edit_models.py. Dates in requests must be naive
// ISO strings (see `toNaiveIso`).

interface AccountFields {
  account_id: string;
  account_number: string | null;
  type: string;
  currency: string;
  closed: boolean;
  /** YYYY-MM-DD. */
  closed_date: string | null;
}

/** An account to save: an existing bank (`bank_uid`, null for none) or a `new_bank`, not both. */
export interface AccountIn extends AccountFields {
  bank_uid: string | null;
  new_bank?: { name: string; color: string };
}

export interface AccountOut extends AccountFields {
  uid: string;
  bank_uid: string | null;
  /** The bank's name and colour; null without a bank. */
  bank: string | null;
  bank_color: string | null;
}

export interface AccountListItem extends AccountOut {
  entries: number;
  /** YYYY-MM-DD; null when no block covers the account. */
  covered_through: string | null;
  gaps: number;
  gap_days: number;
}

export interface AccountsList {
  base_update: number | null;
  accounts: AccountListItem[];
}

export interface TradeIn {
  isin: string;
  name: string;
  type: string;
  /** Always positive. */
  shares: number;
  price: number;
  amount: number;
}

export type TradeOut = TradeIn;

export interface EntryIn {
  id?: number | null;
  date: string;
  balance: number;
  description?: string | null;
  trade?: TradeIn | null;
}

export interface EntryOut {
  id: number;
  date: string;
  balance: number;
  description: string | null;
  change: number | null;
  trade: TradeOut | null;
}

/** An account's entries, oldest first. */
export interface AccountEntries {
  base_update: number | null;
  account: AccountOut;
  entries: EntryOut[];
  blocks: CoverageBlock[];
  /** YYYY-MM-DD; null when no block covers the account. */
  covered_through: string | null;
  /** ISIN to Yahoo Finance name. */
  tickers: Record<string, string>;
}

export interface TickerRow {
  isin: string;
  name: string | null;
  yf_name: string | null;
  held: boolean;
}

export interface TickersList {
  base_update: number | null;
  tickers: TickerRow[];
}

/** One item of a 422 `detail`. */
export interface FieldError {
  loc: (string | number)[];
  msg: string;
}

/** Mirror personal_finance/schemas.py. */
export const ACCOUNT_TYPES = ['Current', 'Savings', 'Credit Card', 'Loan', 'Investment'] as const;
export const CURRENCIES = ['GBP', 'MXN', 'USD', 'EUR'] as const;

/** The 409 text for a write based on an outdated update. Must match the StaleUpdate handler text in api/main.py. */
export const STALE_MESSAGE =
  'This Book changed since you opened it. Reload to see the latest version.';

export interface Importer {
  importer_uid: string;
  name: string;
  source: string;
  account_uid: string | null;
  /** Value of the script's Account column -> account uid. */
  routes: Record<string, string> | null;
}

export interface ImportersList {
  base_update: number | null;
  importers: Importer[];
}

export interface ImporterBody {
  base_update: number | null;
  name: string;
  source: string;
  account_uid: string | null;
  routes: Record<string, string> | null;
}

export interface TryResult {
  columns: string[];
  rows: Record<string, string | number | boolean | null>[];
  row_count: number;
  error: { message: string; line: number | null } | null;
  unmapped_values: string[];
  /** What an import would refuse about the rows. */
  problems: string[];
}

export interface ImportRow {
  date: string;
  description: string | null;
  amount: number | null;
  balance: number | null;
  external_id: string | null;
  trade: { isin: string; name: string; type: string; shares: number; price: number; amount: number } | null;
}

export interface AccountImportPreview {
  account_uid: string;
  account_id: string;
  rows: ImportRow[];
  row_count: number;
  replaced: number;
  overlap_message: string | null;
  opening_balance: number | null;
  needs_opening_balance: boolean;
  closing_balance: number;
  next_entry_balance: number | null;
}

export interface ImportPreview {
  start: string | null;
  end: string | null;
  accounts: AccountImportPreview[];
  missing_tickers: string[];
  errors: string[];
  overlaps: boolean;
}

/** A row of the Overview's Banks table (`GET versions/{n}/banks`). */
export interface BankRow {
  bank_uid: string | null;
  name: string;
  color: string;
  editable: boolean;
  accounts: number;
  closed_accounts: number;
  balance: number;
  delta_1y: number | null;
  first_entry: string | null;
  transactions: number;
  duplicate_color: boolean;
  /** The bank's part of the positive bank balances; null unless its balance is positive. */
  share: number | null;
  /** Its accounts in Manage-accounts order; balance null for an account without entries. */
  account_list: { id: string; balance: number | null; closed: boolean }[];
}

export interface BanksTable {
  rows: BankRow[];
}

/** A bank as stored in the Book (`GET banks`). */
export interface BankOut {
  bank_uid: string;
  name: string;
  color: string;
  accounts: number;
}

export interface BanksOut {
  base_update: number | null;
  banks: BankOut[];
}

export interface BankEdit {
  name?: string;
  color?: string;
}

/** Where an Investment account holds a position now. */
export interface PositionAccount {
  account: string;
  shares: number;
  cost_basis: number;
  market_value: number | null;
}

export interface PositionTrade {
  date: string;
  account: string;
  type: 'Buy' | 'Sell';
  shares: number;
  price: number;
  amount: number;
}

/** One asset across every Investment account (`GET .../investments`). */
export interface Position {
  isin: string;
  name: string;
  ticker: string | null;
  status: 'current' | 'closed';
  shares: number;
  avg_cost: number | null;
  price: number | null;
  price_date: string | null;
  /** 'trade': no market price was found, so the last trade's price stands in. */
  price_source: 'market' | 'trade' | null;
  cost_basis: number;
  market_value: number | null;
  unrealized: number | null;
  unrealized_pct: number | null;
  weight: number | null;
  realized: number;
  realized_year: number;
  sales_year: number;
  dividends: number;
  dividends_12m: number;
  first_bought: string;
  last_trade: string;
  accounts: PositionAccount[];
  /** Newest first. */
  trades: PositionTrade[];
}

export interface InvestmentTotals {
  market_value: number;
  cost_basis: number;
  /** Of the holdings with a market price; null when none has one. */
  unrealized: number | null;
  unrealized_pct: number | null;
  /** Current holdings without a market price. */
  unpriced: number;
  realized_year: number;
  sales_year: number;
  dividends_12m: number;
  dividend_payers_12m: number;
  current: number;
  closed: number;
  prices_through: string | null;
}

export interface Investments {
  as_of: string;
  totals: InvestmentTotals;
  /** Current holdings by market value, then closed ones by last trade. */
  positions: Position[];
}

export interface TickerReturn {
  return_1y: number;
  volatility_1y: number | null;
  /** Weekly closes over the last year, in the ticker's own currency. */
  spark: number[];
}

export interface InvestmentReturns {
  returns: Record<string, TickerReturn>;
}

export type ComparePeriod = '1m' | '6m' | 'ytd' | '1y' | 'since';
