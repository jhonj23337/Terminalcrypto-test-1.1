// TerminalCrypto · types/index.ts

export interface ScoreBreakdown {
  vmc_base: number; divergence_bonus: number; volume_bonus: number;
  oi_bonus: number; funding_bonus: number; dominance_bonus: number; narrative_bonus: number;
}
export interface Signal {
  symbol: string; rank: number; name: string; timeframe: string;
  signal_type: 'buy' | 'sell'; hierarchy: 'A+' | 'A' | 'B' | 'C';
  conviction: number; price: number; divergence: string; narrative: string;
  is_trending: boolean; confirmed_tfs: number;
  wt1: number; wt2: number; mfi: number; notes: string;
  detected_at: string; score_breakdown: ScoreBreakdown;
}
export interface Dominance {
  btc_dominance: number; eth_dominance: number; usdt_dominance: number;
  others_dominance: number; altseason_index: number; total_market_cap: number;
  othersbtc: number; phase: string; capital_flow: string;
  altseason_active: boolean; interpretation: string;
}
export interface Liquidity {
  current_value: number; weekly_change: number; monthly_change: number;
  state: 'quantitative_easing' | 'quantitative_tightening' | 'neutral';
  trend_weeks: number; crypto_correlation: string;
  interpretation: string; last_updated: string;
}
export interface DashboardSummary {
  total_signals: number; signals_aplus: number; signals_a: number; signals_b: number;
  top_conviction: Signal | null; market_phase: string;
  altseason_index: number; altseason_active: boolean;
  liquidity_state: string; last_scan: string | null;
}
