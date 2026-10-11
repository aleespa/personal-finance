// Mirrors personal_finance/api/models.py.

export interface AccountInfo {
  id: string;
  bank: string | null;
  type: string;
  currency: string;
  status: 'Active' | 'Closed';
}

export interface WorkbookMeta {
  id: string;
  accounts: AccountInfo[];
  date_min: string;
  date_max: string;
  years: number[];
  months: string[];
  has_holdings: boolean;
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
  unrealized_gains: number | null;
}

export interface BalancesTable {
  columns: string[];
  rows: Record<string, number | string>[];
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
  balance: number;
  /** Share of all positive balances; null for debts. */
  share_of_assets: number | null;
  change_1m: number;
  change_12m: number;
  change_ytd: number;
  average_12m: number;
  /** Sum of rises / falls between entries over the last year (outflow is negative). */
  inflow_12m: number;
  outflow_12m: number;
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
  days_since_update: number | null;
  stale: boolean;
  /** Weekly balances over the last year. */
  trend: number[];
}

export interface AccountsTable {
  stale_after_days: number;
  accounts: AccountStats[];
}

export interface EntryColumn {
  field: string;
  header: string;
  kind: 'date' | 'text' | 'number' | 'money' | 'signed_money';
}

/** An account's entries (or Holdings' trades), newest first. */
export interface EntriesTable {
  columns: EntryColumn[];
  rows: Record<string, number | string | null>[];
}
