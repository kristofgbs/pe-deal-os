/**
 * Shared TypeScript types for the PE Deal OS frontend.
 * Mirrors the backend SQLite schema and API contracts.
 */

export type DealStage =
  | "sourced"
  | "screened"
  | "dd"
  | "ic"
  | "portfolio"
  | "passed";

export type ApprovalStatus = "pending" | "approved" | "rejected";
export type AgentRunStatus =
  | "running"
  | "success"
  | "retrying"
  | "failed_permanent";

export interface Company {
  id: number;
  name: string;
  kbo_number: string;
  sector: string;
  region: string;
  website: string;
  nace_code: string;
  revenue_eur: number | null;
  ebitda_eur: number | null;
  net_income_eur: number | null;
  debt_eur: number | null;
  gazette_notes: Record<string, unknown>;
  gazette_notes_json: string;
}

export interface Deal {
  id: number;
  company_id: number;
  stage: DealStage;
  score: number;
  thesis_fit: string | null;
  owner_notes: string | null;
  dd_findings: Record<string, unknown>;
  dd_findings_json: string;
  ic_memo: Record<string, unknown>;
  ic_memo_json: string;
  ic_redteam: Record<string, unknown>;
  ic_redteam_json: string;
  updated_at: string;
  company_name: string;
  kbo_number: string;
  sector: string;
  region: string;
  website: string;
  nace_code: string;
  revenue_eur: number | null;
  ebitda_eur: number | null;
  net_income_eur: number | null;
  debt_eur: number | null;
  gazette_notes_json: string;
  gazette_notes?: Record<string, unknown>;
  contacts: Contact[];
  documents: DealDocument[];
  audit_trail: AuditLog[];
}

export interface Contact {
  id: number;
  company_id: number;
  name: string;
  role: string | null;
  email: string | null;
}

export interface ApprovalAction {
  id: number;
  deal_id: number | null;
  agent_name: string;
  action_type: string;
  target: string;
  payload_json: string;
  payload: Record<string, unknown>;
  reasoning: string | null;
  sensitivity: string;
  idempotency_key: string;
  status: ApprovalStatus;
  result_text: string | null;
  created_at: string;
  decided_at: string | null;
  deal_internal_id: number | null;
  company_name: string | null;
}

export interface AgentRun {
  id: number;
  agent_name: string;
  deal_id: number | null;
  trigger_type: string;
  idempotency_key: string | null;
  status: AgentRunStatus;
  attempts: number;
  error_text: string | null;
  trace_json: string;
  trace: Record<string, unknown>;
  started_at: string;
  finished_at: string | null;
  deal_internal_id: number | null;
  company_name: string | null;
}

/** Response of /api/orchestrator/run, retry and run-now. */
export interface AgentRunResponse {
  run_id: number;
  status: AgentRunStatus | string;
  result?: Record<string, unknown> | null;
  trace?: Record<string, unknown>;
  error?: string;
  idempotent_replay?: boolean;
}

export interface PortfolioKPI {
  id: number;
  deal_id: number;
  month: string;
  revenue_actual: number | null;
  revenue_budget: number | null;
  ebitda_actual: number | null;
  ebitda_budget: number | null;
  cash_eur: number | null;
  alert_flag: number;
  deal_internal_id: number;
  company_name: string;
}

export interface ScheduledJob {
  id: number;
  name: string;
  agent_name: string;
  interval_minutes: number;
  enabled: number;
  last_run_at: string | null;
  next_run_at: string | null;
}

export interface AuditLog {
  id: number;
  ts: string;
  actor: string;
  action: string;
  deal_id: number | null;
  sensitivity: string;
  model_tier: string | null;
  details_json: string;
}

export interface DocChunk {
  id: number;
  deal_id: number | null;
  filename: string;
  sensitivity: string;
  chunk_idx: number;
  content: string;
  score: number;
  citation: string;
}

export interface DealDocument {
  filename: string;
  sensitivity: string;
  chunks: number;
  first_idx: number;
  last_idx: number;
}

export interface DashboardStats {
  active_deals: number;
  avg_score: number;
  pending_approvals: number;
  portfolio_alerts: number;
  agent_runs: number;
  llm_calls?: number;
  model_cost_usd: number;
}

/** Public KMO Overname-Radar activity, surfaced in the workspace dashboard. */
export interface PublicBusinessStats {
  report_orders: number;
  paid_reports: number;
  ready_reports: number;
  report_revenue_eur: number;
  radar_subscriptions: number;
  active_radar_subscriptions: number;
  monthly_recurring_eur: number;
  custom_inquiries: number;
  new_custom_inquiries: number;
}

export interface PipelineStage {
  stage: DealStage;
  count: number;
}

export interface ChatMessage {
  role: "user" | "assistant";
  content: string;
  citations?: string[];
  tier?: string;
  model?: string;
  tier_label?: string;
  privacy?: string;
  policy_fallback?: boolean;
  mock_mode?: boolean;
  deal_id?: number | null;
}

export interface ChatRequest {
  message: string;
  deal_id?: number | null;
}

/** Raw payload returned by POST /api/chat. */
export interface ChatResponse {
  answer: string;
  citations: string[];
  tier: string;
  model: string;
  tier_label: string;
  privacy: string;
  policy_fallback?: boolean;
  mock_mode?: boolean;
  deal_id?: number | null;
}

export interface HealthStatus {
  status: string;
  mock_mode: boolean;
  frontier_eu_approved: boolean;
  auth_required?: boolean;
  time: string;
}

export interface AuthStatus {
  auth_required: boolean;
  authenticated: boolean;
}
