/**
 * API client for the PE Deal OS backend.
 * All calls go through the Vite dev proxy (/api -> http://127.0.0.1:8000).
 */

import type {
  Deal,
  DealStage,
  ApprovalAction,
  AgentRun,
  AgentRunResponse,
  PortfolioKPI,
  ScheduledJob,
  AuditLog,
  DashboardStats,
  PublicBusinessStats,
  PipelineStage,
  ChatRequest,
  ChatMessage,
  ChatResponse,
  HealthStatus,
  AuthStatus,
  DocChunk,
} from "./types";

const BASE = "/api";

async function json<T>(input: RequestInfo | URL, init?: RequestInit): Promise<T> {
  const res = await fetch(input, {
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
    ...init,
  });
  if (res.status === 401 && !String(input).includes("/api/auth/")) {
    // Session expired or access code required: App switches to the login screen.
    window.dispatchEvent(new Event("pe:unauthorized"));
  }
  if (!res.ok) {
    let detail = "";
    try {
      const body = (await res.json()) as { detail?: unknown };
      if (typeof body?.detail === "string") detail = body.detail;
      else if (body?.detail) detail = JSON.stringify(body.detail);
    } catch {
      detail = "";
    }
    throw new Error(detail || `Request failed (${res.status})`);
  }
  const contentType = res.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    return (await res.json()) as T;
  }
  return (await res.text()) as unknown as T;
}

export const api = {
  // health / config
  health: () => json<HealthStatus>("/health"),

  // access code (optional single-user login)
  authStatus: () => json<AuthStatus>(`${BASE}/auth/status`),
  login: (password: string) =>
    json<{ ok: boolean; auth_required: boolean }>(`${BASE}/auth/login`, {
      method: "POST",
      body: JSON.stringify({ password }),
    }),
  logout: () => json<{ ok: boolean }>(`${BASE}/auth/logout`, { method: "POST" }),

  // dashboard
  dashboard: () =>
    json<{ stats: DashboardStats; pipeline: PipelineStage[]; business?: PublicBusinessStats }>(
    `${BASE}/dashboard`
  ),

  // deals
  listDeals: (q?: string) => {
    const url = new URL(`${BASE}/deals`, window.location.origin);
    if (q) url.searchParams.set("q", q);
    return json<Deal[]>(url.toString());
  },
  getDeal: (id: number) => json<Deal>(`${BASE}/deals/${id}`),
  setDealStage: (id: number, stage: DealStage) =>
    json<{ ok: boolean; deal_id: number; stage: DealStage }>(
      `${BASE}/deals/${id}/stage`,
      { method: "POST", body: JSON.stringify({ stage }) }
    ),

  // export xlsx
  exportPipeline: () => `${BASE}/deals/export.xlsx`,

  // documents
  uploadDocument: (
    dealId: number,
    file: File,
    autoRunDd: boolean,
    sensitivity: string
  ) => {
    const form = new FormData();
    form.append("deal_id", String(dealId));
    form.append("file", file);
    form.append("auto_run_dd", String(autoRunDd));
    form.append("sensitivity", sensitivity);
    return json<{ ok: boolean; deal_id: number; filename: string; chunks_indexed: number }>(
      `${BASE}/documents/upload`,
      { method: "POST", body: form as unknown as BodyInit, headers: {} }
    );
  },
  searchDocuments: (q: string, dealId?: number) => {
    const url = new URL(`${BASE}/documents/search`, window.location.origin);
    url.searchParams.set("q", q);
    if (dealId !== undefined) url.searchParams.set("deal_id", String(dealId));
    return json<DocChunk[]>(url.toString());
  },

  // chat
  chat: async (req: ChatRequest): Promise<ChatMessage> => {
    const r = await json<ChatResponse>(`${BASE}/chat`, {
      method: "POST",
      body: JSON.stringify(req),
    });
    return {
      role: "assistant",
      content: r.answer,
      citations: r.citations,
      tier: r.tier,
      model: r.model,
      tier_label: r.tier_label,
      privacy: r.privacy,
      policy_fallback: r.policy_fallback,
      mock_mode: r.mock_mode,
      deal_id: r.deal_id,
    };
  },

  // approvals
  listApprovals: (status?: string) => {
    const url = new URL(`${BASE}/approvals`, window.location.origin);
    if (status) url.searchParams.set("status", status);
    return json<ApprovalAction[]>(url.toString());
  },
  decideApproval: (id: number, decision: "approve" | "reject", actor?: string) =>
    json<{ ok: boolean; approval_id: number; decision: string; result_text: string | null }>(
      `${BASE}/approvals/${id}/decision`,
      { method: "POST", body: JSON.stringify({ decision, actor }) }
    ),

  // orchestrator
  runAgent: (agentName: string, dealId?: number | null, triggerType = "manual") =>
    json<AgentRunResponse>(`${BASE}/orchestrator/run`, {
      method: "POST",
      body: JSON.stringify({ agent_name: agentName, deal_id: dealId, trigger_type: triggerType }),
    }),
  listRuns: (limit = 100) => json<AgentRun[]>(`${BASE}/orchestrator/runs?limit=${limit}`),
  retryRun: (runId: number) =>
    json<AgentRunResponse>(`${BASE}/orchestrator/runs/${runId}/retry`, { method: "POST" }),

  // ops
  opsKpis: (dealId?: number) => {
    const url = new URL(`${BASE}/ops/kpis`, window.location.origin);
    if (dealId !== undefined) url.searchParams.set("deal_id", String(dealId));
    return json<PortfolioKPI[]>(url.toString());
  },
  scheduledJobs: () => json<ScheduledJob[]>(`${BASE}/ops/scheduled-jobs`),
  toggleJob: (id: number, enabled: boolean) =>
    json<{ ok: boolean; job_id: number; enabled: boolean }>(
      `${BASE}/ops/scheduled-jobs/${id}/toggle`,
      { method: "POST", body: JSON.stringify({ enabled }) }
    ),
  runJobNow: (id: number) =>
    json<AgentRunResponse>(`${BASE}/ops/scheduled-jobs/${id}/run-now`, { method: "POST" }),

  // audit (read-only)
  auditLogs: (limit = 200, dealId?: number) => {
    const url = new URL(`${BASE}/audit-logs`, window.location.origin);
    url.searchParams.set("limit", String(limit));
    if (dealId !== undefined) url.searchParams.set("deal_id", String(dealId));
    return json<AuditLog[]>(url.toString());
  },

  // stats
  stats: () => json<DashboardStats>(`${BASE}/stats`),
};
