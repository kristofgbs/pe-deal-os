/**
 * Types for the public Praes radar API.
 * Mirrors backend/main.py + keyboard fields of scoring/reports payloads.
 */

export type Lang = "nl" | "en";

export interface PublicLegal {
  company_legal_name: string;
  company_vat: string;
  company_address: string;
  support_email: string;
}

export interface SampleCompany {
  enterprise_number: string;
  formatted_number: string;
  name: string;
}

export interface SectorPreset {
  id: string;
  label_nl: string;
  label_en: string;
  nace_prefixes: string[];
}

export interface RegionOption {
  id: string;
  label_nl: string;
  label_en: string;
}

export interface PublicConfig {
  app_env: string;
  mock_mode: boolean;
  public_data_mode: string;
  mock_public_data: boolean;
  data_provider: string;
  checkout_mode: "free" | "mock" | "stripe" | "unavailable";
  free_mode?: boolean;
  stripe_enabled: boolean;
  pricing: {
    report_eur: number;
    radar_weekly_eur: number;
    radar_custom_eur: number;
    currency: string;
    vat_note: string;
  };
  presets: SectorPreset[];
  regions: RegionOption[];
  sample_companies: SampleCompany[];
  pro_kit_url: string;
  legal: PublicLegal;
  verdict_labels: Record<Lang, string[]>;
  disclaimer: Record<Lang, string>;
}

export interface NaceCode {
  code: string;
  label?: string | null;
  description?: string | null;
}

export interface PreviewCompany {
  enterprise_number: string;
  formatted_number: string | null;
  name: string;
  legal_form: string | null;
  status: string | null;
  start_date: string | null;
  years_active: number | null;
  municipality: string | null;
  region: string | null;
  nace_codes: NaceCode[];
  website: string | null;
  company_size_category: string | null;
  fetched_at: string | null;
}

export interface Headline {
  year: number | null;
  turnover_eur: number | null;
  net_income_eur: number | null;
  equity_eur: number | null;
  net_margin_pct: number | null;
  employees_fte: number | null;
  filing_date: string | null;
  filing_model: string | null;
}

export interface PreviewRedFlag {
  code: string;
  severity: "high" | "medium" | "low" | string;
  title: string;
  evidence: string;
  year: number | null;
}

export interface PreviewResponse {
  lang: Lang;
  mock_mode: boolean;
  data_source: string;
  company: PreviewCompany;
  headline: Headline;
  score: { total: number; band: string };
  visible_red_flag: PreviewRedFlag | null;
  locked_red_flag_count: number;
  locked_sections: string[];
  pricing: { report_eur: number; currency: string };
  disclaimer: string;
}

export interface FreeReportResponse {
  ok: boolean;
  order_id: string;
  status: string;
  access_token: string;
  report_url: string;
  amount_cents: number;
  currency: string;
  message?: string | null;
}

export interface RadarMatch {
  enterprise_number: string;
  name: string;
  formatted_number: string | null;
  region: string | null;
  nace_text: string;
  years_active: number | null;
  score: number;
  band: string;
  latest_year: number | null;
  turnover_eur: number | null;
  net_income_eur: number | null;
  equity_eur: number | null;
  net_margin_pct: number | null;
  solvency_pct: number | null;
  current_ratio: number | null;
  red_flag_count: number;
  red_flags_text: string;
  data_source: string | null;
}

export interface RadarRunMeta {
  generated_at?: string;
  candidates_scanned?: number;
  new_matches?: number;
  previously_sent?: number;
  sector_labels?: string[];
  region?: string;
  lang?: Lang;
  mock_mode?: boolean;
  trigger?: string;
  [key: string]: unknown;
}

export interface RadarCreateResponse {
  ok: boolean;
  subscription_id: number;
  status: string;
  access_token: string;
  radar_url: string;
  export_url: string | null;
  matches: RadarMatch[];
  meta: RadarRunMeta;
  amount_cents_monthly: number;
  currency: string;
  message?: string | null;
}

export interface RadarViewResponse {
  status: string;
  lang: Lang;
  company_name: string | null;
  region: string;
  sector_nace_codes: string[];
  sector_labels: string[];
  min_equity_eur: number | null;
  min_net_income_eur: number | null;
  min_years_active: number | null;
  matches: RadarMatch[];
  meta: RadarRunMeta;
  last_run_at: string | null;
  next_run_at: string | null;
  created_at: string | null;
  export_url: string | null;
}

/* ----------------------------- full report ----------------------------- */

export interface RedFlag extends PreviewRedFlag {}

export interface ScoreItem {
  key: string;
  label: string;
  max: number;
  points: number;
  note: string;
}

export interface ScoreBreakdown {
  key: string;
  label: string;
  max: number;
  points: number;
  items: ScoreItem[];
}

export interface ReportScore {
  total: number;
  band: string;
  breakdown: ScoreBreakdown[];
}

export interface YearMetrics {
  year: number | null;
  filing_model: string | null;
  turnover_eur: number | null;
  gross_margin_eur: number | null;
  ebitda_eur: number | null;
  operating_profit_eur: number | null;
  depreciation_eur: number | null;
  net_income_eur: number | null;
  equity_eur: number | null;
  total_assets_eur: number | null;
  current_assets_eur: number | null;
  short_term_debt_eur: number | null;
  long_term_debt_eur: number | null;
  cash_eur: number | null;
  employees_fte: number | null;
  filing_date: string | null;
  is_late_filing: boolean | null;
  net_margin_pct: number | null;
  gross_margin_pct: number | null;
  ebitda_proxy_eur: number | null;
  ebitda_is_proxy: boolean | null;
  roe_pct: number | null;
  solvency_pct: number | null;
  current_ratio: number | null;
  net_debt_proxy_eur: number | null;
  employees_delta: number | null;
  equity_growth_yoy_pct: number | null;
  net_income_growth_yoy_pct: number | null;
  turnover_growth_yoy_pct: number | null;
  has_previous_year: boolean | null;
}

export interface ReportMetrics {
  yearly: YearMetrics[];
  latest: YearMetrics;
  years_available: number;
  years_active: number | null;
}

export interface GazetteEvent {
  date?: string | null;
  type?: string | null;
  description?: string | null;
  [key: string]: unknown;
}

export interface ManagementRole {
  name?: string | null;
  role?: string | null;
  start_date?: string | null;
  [key: string]: unknown;
}

export interface ReportCompany extends PreviewCompany {
  postal_code?: string | null;
  management_roles?: ManagementRole[];
  recent_gazette_events?: GazetteEvent[];
}

export interface ReportLLM {
  executive_summary: string;
  investment_thesis: string[];
  financial_commentary: string;
  red_team_critique: string;
  diligence_checklist: string[];
  valuation_discussion_points: string[];
  verdict_label: string;
  _model_tier?: string;
  _model?: string;
  _mock_mode?: boolean;
  _writer?: string;
}

export interface FullReport {
  order_id: string;
  generated_at: string;
  lang: Lang;
  mock_mode: boolean;
  data_source: string;
  company: ReportCompany;
  score: ReportScore;
  metrics: ReportMetrics;
  red_flags: RedFlag[];
  red_flag_count: number;
  diligence_questions: string[];
  llm: ReportLLM;
  verdict_label: string;
  disclaimer: string;
  sources: string[];
}

export interface PublicReportResponse {
  status: "pending_payment" | "paid_generating" | "ready" | "failed" | string;
  lang: Lang;
  company_name?: string | null;
  formatted_number?: string | null;
  enterprise_number?: string;
  report?: FullReport;
  generated_at?: string;
  mock_mode?: boolean;
  data_source?: string;
  downloads?: { pdf: string; xlsx: string };
  message?: string;
}
