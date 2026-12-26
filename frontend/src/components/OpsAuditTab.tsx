import { useState, useEffect, useCallback } from "react";
import { Play, RefreshCw, AlertCircle, Clock, Activity, ShieldCheck } from "lucide-react";
import { api } from "../api";
import type { PortfolioKPI, ScheduledJob, AgentRun, AuditLog } from "../types";

function fmtEur(n: number | null | undefined): string {
  if (n === null || n === undefined) return "—";
  return "€" + Math.round(n).toLocaleString("en-GB");
}

function fmtDateTime(ts: string | null | undefined): string {
  if (!ts) return "—";
  const iso = ts.includes("T") || ts.endsWith("Z") ? ts : ts.replace(" ", "T") + "Z";
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? ts
    : d.toLocaleString("en-GB", { dateStyle: "short", timeStyle: "short" });
}

function fmtInterval(minutes: number): string {
  if (minutes % 1440 === 0) return `every ${minutes / 1440} day${minutes === 1440 ? "" : "s"}`;
  if (minutes % 60 === 0) return `every ${minutes / 60} hour${minutes === 60 ? "" : "s"}`;
  return `every ${minutes} min`;
}

function variancePct(k: PortfolioKPI): number | null {
  if (k.ebitda_actual === null || k.ebitda_budget === null || k.ebitda_budget === 0) return null;
  return ((k.ebitda_actual - k.ebitda_budget) / Math.abs(k.ebitda_budget)) * 100;
}

function summariseDetails(raw: string): string {
  try {
    const d = JSON.parse(raw || "{}") as Record<string, unknown>;
    const parts = Object.entries(d)
      .filter(([k]) => k !== "prompt_preview")
      .slice(0, 5)
      .map(([k, v]) => `${k}=${typeof v === "string" ? v : JSON.stringify(v)}`);
    return parts.join(" · ");
  } catch {
    return raw;
  }
}

const RUN_STATUS_STYLE: Record<string, { bg: string; color: string }> = {
  success: { bg: "#ecfdf5", color: "#166534" },
  failed_permanent: { bg: "#fef2f2", color: "#b91c1c" },
  retrying: { bg: "#fff7ed", color: "#9a3412" },
  running: { bg: "#eff6ff", color: "#1d4ed8" },
};

export default function OpsAuditTab() {
  const [kpis, setKpis] = useState<PortfolioKPI[]>([]);
  const [jobs, setJobs] = useState<ScheduledJob[]>([]);
  const [runs, setRuns] = useState<AgentRun[]>([]);
  const [audit, setAudit] = useState<AuditLog[]>([]);
  const [toggling, setToggling] = useState<Set<number>>(new Set());
  const [runningJob, setRunningJob] = useState<Set<number>>(new Set());
  const [retrying, setRetrying] = useState<Set<number>>(new Set());

  const loadAll = useCallback(async () => {
    try {
      const [k, j, r, a] = await Promise.all([
        api.opsKpis(),
        api.scheduledJobs(),
        api.listRuns(50),
        api.auditLogs(50),
      ]);
      setKpis(k);
      setJobs(j);
      setRuns(r);
      setAudit(a);
    } catch (e) {
      console.error(e);
    }
  }, []);

  useEffect(() => {
    loadAll();
    const iv = setInterval(loadAll, 10000);
    return () => clearInterval(iv);
  }, [loadAll]);

  const toggleJob = async (id: number, enabled: boolean) => {
    setToggling((prev) => new Set([...prev, id]));
    try {
      await api.toggleJob(id, enabled);
      await loadAll();
    } catch (err) {
      alert((err as Error).message);
    } finally {
      setToggling((prev) => {
        const n = new Set(prev);
        n.delete(id);
        return n;
      });
    }
  };

  const runJobNow = async (id: number) => {
    setRunningJob((prev) => new Set([...prev, id]));
    try {
      await api.runJobNow(id);
      await loadAll();
    } catch (err) {
      alert((err as Error).message);
    } finally {
      setRunningJob((prev) => {
        const n = new Set(prev);
        n.delete(id);
        return n;
      });
    }
  };

  const retryRun = async (id: number) => {
    setRetrying((prev) => new Set([...prev, id]));
    try {
      await api.retryRun(id);
      await loadAll();
    } catch (err) {
      alert((err as Error).message);
    } finally {
      setRetrying((prev) => {
        const n = new Set(prev);
        n.delete(id);
        return n;
      });
    }
  };

  const alertBadge = (isAlert: boolean) => (
    <span className={`pill ${isAlert ? "bad" : "ok"}`}>{isAlert ? "ALERT" : "on track"}</span>
  );

  return (
    <div className="ops-layout">
      {/* Portfolio KPIs */}
      <div>
        <div className="section-head">
          <div className="section-title-row">
            <AlertCircle size={20} color="#ca8a04" />
            <div>
              <div className="section-title">Portfolio KPIs — actual vs budget</div>
              <div className="section-sub">
                EBITDA more than 15% below budget is flagged as an alert
              </div>
            </div>
          </div>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Company</th>
                <th>Month</th>
                <th>Revenue actual</th>
                <th>Revenue budget</th>
                <th>EBITDA actual</th>
                <th>EBITDA budget</th>
                <th>Variance</th>
                <th>Cash</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {kpis.map((k) => {
                const vp = variancePct(k);
                const isAlert = k.alert_flag === 1 || (vp !== null && vp < -15);
                const varClass =
                  vp !== null ? (vp < 0 ? "variance-cell neg" : "variance-cell pos") : "cell-mono";
                return (
                  <tr key={k.id} className={isAlert ? "alert-row" : undefined}>
                    <td>
                      <div className="company-name">{k.company_name}</div>
                      <div className="cell-mono">Deal #{k.deal_id}</div>
                    </td>
                    <td>{k.month}</td>
                    <td className="cell-mono">{fmtEur(k.revenue_actual)}</td>
                    <td className="cell-mono">{fmtEur(k.revenue_budget)}</td>
                    <td className="cell-mono">{fmtEur(k.ebitda_actual)}</td>
                    <td className="cell-mono">{fmtEur(k.ebitda_budget)}</td>
                    <td className={varClass}>
                      {vp !== null ? `${vp >= 0 ? "+" : ""}${vp.toFixed(1)}%` : "—"}
                    </td>
                    <td className="cell-mono">{fmtEur(k.cash_eur)}</td>
                    <td>{alertBadge(isAlert)}</td>
                  </tr>
                );
              })}
              {kpis.length === 0 && (
                <tr>
                  <td colSpan={9} className="table-empty">
                    No KPI data yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Scheduled jobs */}
      <div>
        <div className="section-head">
          <div className="section-title-row">
            <Clock size={20} color="#4f46e5" />
            <div>
              <div className="section-title">Scheduled jobs</div>
              <div className="section-sub">In-process background scheduler</div>
            </div>
          </div>
        </div>
        <div className="job-list">
          {jobs.map((job) => (
            <div key={job.id} className="job-card">
              <div className="job-main">
                <div className="job-name">{job.name}</div>
                <div className="cell-mono">
                  {job.agent_name} · {fmtInterval(job.interval_minutes)} · last run{" "}
                  {fmtDateTime(job.last_run_at)} · next {fmtDateTime(job.next_run_at)}
                </div>
              </div>
              <div className="job-controls">
                <div className="job-toggle">
                  <label className="switch">
                    <input
                      type="checkbox"
                      checked={job.enabled === 1}
                      onChange={() => toggleJob(job.id, job.enabled !== 1)}
                      disabled={toggling.has(job.id)}
                    />
                    <span className="slider"></span>
                  </label>
                  <span className="job-state">{job.enabled ? "enabled" : "disabled"}</span>
                </div>
                <button
                  className="btn sm"
                  onClick={() => runJobNow(job.id)}
                  disabled={runningJob.has(job.id)}
                >
                  {runningJob.has(job.id) ? <RefreshCw size={14} /> : <Play size={14} />}
                  Run now
                </button>
              </div>
            </div>
          ))}
          {jobs.length === 0 && <div className="empty">No scheduled jobs.</div>}
        </div>
      </div>

      {/* Agent runs */}
      <div>
        <div className="section-head">
          <div className="section-title-row">
            <Activity size={20} color="#64748b" />
            <div>
              <div className="section-title">Recent agent runs</div>
              <div className="section-sub">
                Orchestrator trace · retry is available for permanently failed runs
              </div>
            </div>
          </div>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Agent</th>
                <th>Deal</th>
                <th>Trigger</th>
                <th>Status</th>
                <th>Attempts</th>
                <th>Error</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((r) => {
                const failed = r.status === "failed_permanent";
                const st = RUN_STATUS_STYLE[r.status] ?? RUN_STATUS_STYLE.running;
                return (
                  <tr key={r.id}>
                    <td>
                      <div className="company-name">{r.agent_name}</div>
                      <div className="cell-mono">run #{r.id}</div>
                    </td>
                    <td className="cell-mono">
                      {r.deal_internal_id ? `Deal #${r.deal_internal_id}` : "—"}
                    </td>
                    <td>{r.trigger_type}</td>
                    <td>
                      <span className="pill" style={{ background: st.bg, color: st.color }}>
                        {r.status.replace("_", " ")}
                      </span>
                    </td>
                    <td>{r.attempts}</td>
                    <td className="error-cell" title={r.error_text || ""}>
                      {r.error_text || "—"}
                    </td>
                    <td>
                      {failed ? (
                        <button
                          className="btn sm primary"
                          onClick={() => retryRun(r.id)}
                          disabled={retrying.has(r.id)}
                        >
                          <Play size={14} /> {retrying.has(r.id) ? "Retrying…" : "Retry"}
                        </button>
                      ) : (
                        <span className="cell-mono">—</span>
                      )}
                    </td>
                  </tr>
                );
              })}
              {runs.length === 0 && (
                <tr>
                  <td colSpan={7} className="table-empty">
                    No agent runs yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Audit log (read-only) */}
      <div>
        <div className="section-head">
          <div className="section-title-row">
            <ShieldCheck size={20} color="#64748b" />
            <div>
              <div className="section-title">Audit log</div>
              <div className="section-sub">
                Append-only and read-only — no PUT, PATCH or DELETE endpoints exist
              </div>
            </div>
          </div>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Time</th>
                <th>Actor</th>
                <th>Action</th>
                <th>Deal</th>
                <th>Sensitivity</th>
                <th>Model tier</th>
                <th>Details</th>
              </tr>
            </thead>
            <tbody>
              {audit.map((a) => (
                <tr key={a.id}>
                  <td className="cell-mono">{fmtDateTime(a.ts)}</td>
                  <td>{a.actor}</td>
                  <td>{a.action}</td>
                  <td className="cell-mono">{a.deal_id ? `Deal #${a.deal_id}` : "—"}</td>
                  <td className="cell-mono">{a.sensitivity}</td>
                  <td>
                    {a.model_tier ? (
                      <span className="pill tier-pill">{a.model_tier}</span>
                    ) : (
                      <span className="cell-mono">—</span>
                    )}
                  </td>
                  <td className="details-cell" title={summariseDetails(a.details_json)}>
                    {summariseDetails(a.details_json) || "—"}
                  </td>
                </tr>
              ))}
              {audit.length === 0 && (
                <tr>
                  <td colSpan={7} className="table-empty">
                    No audit entries yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
