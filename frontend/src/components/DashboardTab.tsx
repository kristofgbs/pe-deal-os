import {
  useState,
  useEffect,
  useCallback,
  type ChangeEvent,
  type ReactNode,
} from "react";
import {
  Play,
  RefreshCw,
  Download,
  FileText,
  Activity,
  AlertCircle,
  Eye,
  BarChart3,
  Mail,
  Clock,
  Plus,
  Target,
  Coins,
  Sparkles,
  History,
} from "lucide-react";
import { api } from "../api";
import type { Deal, DealStage, PublicBusinessStats } from "../types";
import { useToast } from "./Toast";

interface Props {
  openDrawer?: (deal: Deal) => void;
  deal?: Deal;
  inDrawer?: boolean;
  onRefresh?: () => void;
  onChanged?: () => void;
}

const STAGE_ORDER: DealStage[] = [
  "sourced",
  "screened",
  "dd",
  "ic",
  "portfolio",
  "passed",
];
const STAGE_LABEL: Record<DealStage, string> = {
  sourced: "Sourced",
  screened: "Screened",
  dd: "Due Diligence",
  ic: "Investment Comm.",
  portfolio: "Portfolio",
  passed: "Passed",
};
const STAGE_COLOR: Record<DealStage, string> = {
  sourced: "#c9c4b8",
  screened: "#8c8981",
  dd: "#8a1c24",
  ic: "#0e0f10",
  portfolio: "#23533f",
  passed: "#d8d4ca",
};
const DD_FIELDS: { key: string; label: string }[] = [
  { key: "revenue_concentration", label: "Revenue concentration" },
  { key: "add_backs", label: "Add-backs" },
  { key: "ebitda_bridge", label: "EBITDA bridge" },
  { key: "working_capital_flags", label: "Working capital" },
  { key: "missing_docs", label: "Missing documents" },
  { key: "overall_assessment", label: "Overall assessment" },
];

function fmtEur(n: number | null | undefined): string {
  if (n === null || n === undefined) return "—";
  return "€" + Math.round(n).toLocaleString("en-GB");
}

function fmtWebsite(url: string | null | undefined): string {
  if (!url) return "—";
  return url.replace(/^https?:\/\//, "").replace(/\/$/, "");
}

function renderValue(v: unknown): string {
  if (v === null || v === undefined || v === "") return "—";
  if (Array.isArray(v)) return v.map((x) => renderValue(x)).join(" · ");
  if (typeof v === "object") return JSON.stringify(v);
  return String(v);
}

function fmtDateTime(ts: string | null | undefined): string {
  if (!ts) return "—";
  // SQLite datetime('now') values are UTC but come without a timezone marker.
  const iso = ts.includes("T") || ts.endsWith("Z") ? ts : ts.replace(" ", "T") + "Z";
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? ts
    : d.toLocaleString("en-GB", { dateStyle: "short", timeStyle: "short" });
}

function chunksLabel(n: number): string {
  return `${n} chunk${n === 1 ? "" : "s"}`;
}

export default function DashboardTab({
  openDrawer,
  deal,
  inDrawer = false,
  onRefresh,
  onChanged,
}: Props) {
  const { showToast, toastNode } = useToast();
  const [deals, setDeals] = useState<Deal[]>([]);
  const [stats, setStats] = useState<any>({});
  const [pipeline, setPipeline] = useState<any[]>([]);
  const [business, setBusiness] = useState<PublicBusinessStats | null>(null);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [running, setRunning] = useState<{ [k: string]: boolean }>({});
  const [uploading, setUploading] = useState(false);
  const [autoDd, setAutoDd] = useState(false);
  const [changingStage, setChangingStage] = useState(false);

  const fetchData = useCallback(async () => {
    setLoading(true);
    try {
      const [dBoard, dDeals] = await Promise.all([
        api.dashboard(),
        api.listDeals(query || undefined),
      ]);
      setStats(dBoard.stats);
      setPipeline(dBoard.pipeline);
      setBusiness(dBoard.business ?? null);
      setDeals(dDeals);
    } catch (e) {
      showToast((e as Error).message, "error");
    } finally {
      setLoading(false);
    }
  }, [query, showToast]);

  // The drawer renders its own deal prop and does not need dashboard data.
  useEffect(() => {
    if (!inDrawer) fetchData();
  }, [fetchData, inDrawer]);

  const runAgent = async (agentName: string, dealId?: number) => {
    setRunning((prev) => ({ ...prev, [agentName]: true }));
    try {
      const res = await api.runAgent(agentName, dealId ?? null);
      if (res.status !== "success") {
        showToast(`Agent run failed: ${res.error || res.status}`, "error");
      } else {
        const result = (res.result || {}) as Record<string, unknown>;
        if (agentName === "sourcing") {
          const rows = Array.isArray(result.results) ? result.results.length : 0;
          showToast(
            `Sourcing scan complete: ${rows} targets checked, outreach drafts queued for approval.`
          );
        } else if (agentName === "ops") {
          const alerts = Array.isArray(result.alerts) ? result.alerts.length : 0;
          showToast(
            alerts > 0
              ? `Ops check complete: ${alerts} EBITDA alert${alerts === 1 ? "" : "s"} found — follow-up queued for approval.`
              : "Ops check complete: all portfolio companies are on budget."
          );
        } else if (agentName === "dd") {
          showToast("Due diligence findings updated with citations.");
        } else if (agentName === "ic") {
          showToast("IC memo and red-team review completed.");
        }
      }
      onChanged?.();
      if (dealId !== undefined) await onRefresh?.();
      else await fetchData();
    } catch (e) {
      showToast((e as Error).message, "error");
    } finally {
      setRunning((prev) => ({ ...prev, [agentName]: false }));
    }
  };

  const handleExport = () => {
    window.location.href = api.exportPipeline();
  };

  const handleUpload = async (e: ChangeEvent<HTMLInputElement>, dealId: number) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    try {
      const res = await api.uploadDocument(dealId, file, autoDd, "confidential");
      showToast(
        autoDd
          ? `Indexed ${res.filename} (${chunksLabel(res.chunks_indexed)}) and refreshed DD findings.`
          : `Indexed ${res.filename} (${chunksLabel(res.chunks_indexed)}).`
      );
      await onRefresh?.();
      onChanged?.();
    } catch (err) {
      showToast((err as Error).message, "error");
      await onRefresh?.();
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  // ----------------------------------------------------------------------- //
  // deal detail (drawer content)
  // ----------------------------------------------------------------------- //
  if (inDrawer && deal) {
    const dd = (deal.dd_findings || {}) as Record<string, unknown>;
    const ic = (deal.ic_memo || {}) as Record<string, unknown>;
    const red = (deal.ic_redteam || {}) as Record<string, unknown>;
    const documents = deal.documents || [];
    const contacts = deal.contacts || [];
    const auditTrail = deal.audit_trail || [];
    const gazette = (deal.gazette_notes || {}) as Record<string, unknown>;
    const gazetteEvents = Array.isArray(gazette.events)
      ? (gazette.events as Record<string, string>[])
      : [];
    const ddKeys = Object.keys(dd).filter((k) => !k.startsWith("_"));
    const hasDd = ddKeys.length > 0;
    const icKeys = Object.keys(ic).filter(
      (k) => !k.startsWith("_") && ic[k] !== null && ic[k] !== undefined
    );
    const redKeys = Object.keys(red).filter(
      (k) => !k.startsWith("_") && red[k] !== null && red[k] !== undefined
    );
    const hasIc = icKeys.length > 0 || redKeys.length > 0;
    const citations = Array.isArray(dd._citations) ? (dd._citations as string[]) : [];
    const icCitations = Array.isArray(ic._citations) ? (ic._citations as string[]) : [];
    const ddExtras = ddKeys.filter((k) => !DD_FIELDS.some((f) => f.key === k));
    const inputId = `file-input-${deal.id}`;
    const ddSimulated = dd._mock === true;
    const icSimulated = ic._mock === true;

    return (
      <div className="drawer-content">
        {/* pipeline position */}
        <div className="drawer-section">
          <h4>
            <Activity size={14} /> Pipeline position
          </h4>
          <div className="stage-row">
            <select
              className="deal-select"
              value={deal.stage}
              disabled={changingStage}
              aria-label="Pipeline stage"
              onChange={async (e: ChangeEvent<HTMLSelectElement>) => {
                const stage = e.target.value as DealStage;
                setChangingStage(true);
                try {
                  await api.setDealStage(deal.id, stage);
                  showToast(`Moved to ${STAGE_LABEL[stage]}.`);
                  await onRefresh?.();
                  onChanged?.();
                } catch (err) {
                  showToast((err as Error).message, "error");
                  await onRefresh?.();
                } finally {
                  setChangingStage(false);
                }
              }}
            >
              {STAGE_ORDER.map((s) => (
                <option key={s} value={s}>
                  {STAGE_LABEL[s]}
                </option>
              ))}
            </select>
            <span className="score-chip">
              Score <b>{deal.score}</b>/100
            </span>
            <span className={`pill ${deal.stage}`}>{STAGE_LABEL[deal.stage]}</span>
          </div>
        </div>

        {/* KBO / NBB / Gazette */}
        <div className="drawer-section">
          <h4>
            <Eye size={14} /> KBO / NBB / Gazette
          </h4>
          <div className="kv-grid">
            <div className="kv-item">
              <span className="kv-key">KBO number</span>
              <span className="kv-val mono">{deal.kbo_number}</span>
            </div>
            <div className="kv-item">
              <span className="kv-key">NACE code</span>
              <span className="kv-val">{deal.nace_code || "—"}</span>
            </div>
            <div className="kv-item">
              <span className="kv-key">Revenue (NBB)</span>
              <span className="kv-val">{fmtEur(deal.revenue_eur)}</span>
            </div>
            <div className="kv-item">
              <span className="kv-key">EBITDA (NBB)</span>
              <span className="kv-val">{fmtEur(deal.ebitda_eur)}</span>
            </div>
            <div className="kv-item">
              <span className="kv-key">Net income</span>
              <span className="kv-val">{fmtEur(deal.net_income_eur)}</span>
            </div>
            <div className="kv-item">
              <span className="kv-key">Debt</span>
              <span className="kv-val">{fmtEur(deal.debt_eur)}</span>
            </div>
            <div className="kv-item">
              <span className="kv-key">Sector</span>
              <span className="kv-val">{deal.sector}</span>
            </div>
            <div className="kv-item">
              <span className="kv-key">Region</span>
              <span className="kv-val">{deal.region}</span>
            </div>
            <div className="kv-item full">
              <span className="kv-key">Thesis fit</span>
              <span className="kv-val">{deal.thesis_fit || "—"}</span>
            </div>
            <div className="kv-item full">
              <span className="kv-key">Gazette events</span>
              <span className="kv-val kv-small">
                {gazetteEvents.length > 0
                  ? gazetteEvents.map((ev, i) => (
                      <div key={i}>
                        {ev.date || "?"} · {ev.type || "event"}
                        {ev.note ? ` — ${ev.note}` : ""}
                      </div>
                    ))
                  : "—"}
              </span>
            </div>
            <div className="kv-item full">
              <span className="kv-key">Contacts</span>
              <span className="kv-val kv-small">
                {contacts.length > 0
                  ? contacts
                      .map((c) => `${c.name} (${c.role || "contact"}) · ${c.email || "—"}`)
                      .join("  |  ")
                  : "—"}
              </span>
            </div>
          </div>
        </div>

        {/* documents */}
        <div className="drawer-section">
          <h4>
            <FileText size={14} /> Documents
          </h4>
          <div className="doc-toolbar">
            <button
              className="btn sm primary"
              disabled={uploading}
              onClick={() => (document.getElementById(inputId) as HTMLInputElement | null)?.click()}
            >
              {uploading ? <RefreshCw size={14} /> : <Plus size={14} />}
              {uploading ? "Uploading…" : "Upload"}
            </button>
            <label className="check-label">
              <input type="checkbox" checked={autoDd} onChange={(e) => setAutoDd(e.target.checked)} />
              Auto-run DD after upload
            </label>
            <input
              id={inputId}
              type="file"
              accept=".txt,.csv,.pdf,.xlsx"
              style={{ display: "none" }}
              onChange={(e) => handleUpload(e, deal.id)}
            />
          </div>
          <div className="doc-list">
            {documents.map((d) => (
              <div key={d.filename} className="doc-row">
                <div className="doc-name" title={d.filename}>
                  <FileText size={14} /> <span>{d.filename}</span>
                </div>
                <span className="pill conf">{d.sensitivity}</span>
                <span className="cell-mono">{chunksLabel(d.chunks)}</span>
              </div>
            ))}
            {documents.length === 0 && (
              <div className="muted-note">No documents uploaded yet.</div>
            )}
          </div>
        </div>

        {/* run analysis */}
        <div className="drawer-section">
          <h4>
            <Sparkles size={14} /> Run analysis
          </h4>
          <div className="button-row">
            <button
              className="btn sm primary"
              onClick={() => runAgent("dd", deal.id)}
              disabled={!!running.dd}
            >
              {running.dd ? "Running…" : "Run DD (EU)"}
            </button>
            <button
              className="btn sm primary"
              onClick={() => runAgent("ic", deal.id)}
              disabled={!!running.ic}
            >
              {running.ic ? "Running…" : "Run IC + red-team"}
            </button>
          </div>

          {!hasDd && !hasIc && (
            <div className="muted-note" style={{ marginTop: 10 }}>
              Run DD to extract QoE findings with citations from the data room, then run IC
              for the memo and the adversarial red-team review.
            </div>
          )}

          {hasDd && (
            <div className="findings">
              <div className="field-label">Quality-of-earnings findings</div>
              <div className="findings-body">
                {DD_FIELDS.filter((f) => dd[f.key] !== null && dd[f.key] !== undefined).map((f) => (
                  <div key={f.key}>
                    <b>{f.label}:</b> {renderValue(dd[f.key])}
                  </div>
                ))}
                {ddExtras.map((k) => (
                  <div key={k}>
                    <b>{k.replace(/_/g, " ")}:</b> {renderValue(dd[k])}
                  </div>
                ))}
              </div>
              {citations.length > 0 && (
                <div style={{ marginTop: 8 }}>
                  {citations.map((c, i) => (
                    <span key={i} className="cite">
                      {c}
                    </span>
                  ))}
                </div>
              )}
              {typeof dd._model_tier === "string" && (
                <div className="chat-meta" style={{ marginTop: 8 }}>
                  <span className="tier-chip">MODEL TIER</span>{" "}
                  {dd._model_tier} · confidential{ddSimulated ? " · simulated (mock mode)" : ""}
                </div>
              )}
            </div>
          )}

          {hasIc && (
            <div className="memo-grid" style={{ marginTop: 12 }}>
              <div className="memo-card">
                <h5>
                  IC memo{" "}
                  <span className="memo-tier">
                    {typeof ic._model_tier === "string" ? ic._model_tier : "eu"}
                    {icSimulated ? " · sim" : ""}
                  </span>
                </h5>
                <div className="content">
                  {icKeys.length === 0 && <span className="muted-note">No memo yet.</span>}
                  {icKeys.map((k) => (
                    <div key={k} className="memo-row">
                      <span className="memo-key">{k.replace(/_/g, " ")}</span>
                      <span>{renderValue(ic[k])}</span>
                    </div>
                  ))}
                </div>
                {icCitations.length > 0 && (
                  <div className="memo-cites">
                    <div className="field-label" style={{ marginBottom: 4 }}>
                      Data room consulted
                    </div>
                    {icCitations.map((c, i) => (
                      <span key={i} className="cite">
                        {c}
                      </span>
                    ))}
                  </div>
                )}
              </div>
              <div className="memo-card red">
                <h5>
                  Red-team critique{" "}
                  <span className="memo-tier">
                    {typeof red._model_tier === "string" ? red._model_tier : "eu"}
                    {red._mock === true ? " · sim" : ""}
                  </span>
                </h5>
                <div className="content">
                  {redKeys.length === 0 && <span className="muted-note">No critique yet.</span>}
                  {redKeys.map((k) => (
                    <div key={k} className="memo-row">
                      <span className="memo-key red-key">{k.replace(/_/g, " ")}</span>
                      <span>{renderValue(red[k])}</span>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}
        </div>

        {/* audit trail */}
        <div className="drawer-section">
          <h4>
            <History size={14} /> Deal audit trail
          </h4>
          <div className="audit-trail">
            {auditTrail.slice(0, 12).map((a) => (
              <div key={a.id} className="audit-row">
                <span className="cell-mono nowrap">{fmtDateTime(a.ts)}</span>
                <span className="audit-actor">{a.actor}</span>
                <span className="audit-action">{a.action}</span>
                {a.model_tier && <span className="pill tier-pill">{a.model_tier}</span>}
              </div>
            ))}
            {auditTrail.length === 0 && (
              <div className="muted-note">No audit entries for this deal yet.</div>
            )}
          </div>
        </div>
        {toastNode}
      </div>
    );
  }

  // ----------------------------------------------------------------------- //
  // dashboard overview
  // ----------------------------------------------------------------------- //
  const maxBar = Math.max(1, ...pipeline.map((p) => p.count));
  const hasLoaded = stats.active_deals !== undefined;

  return (
    <div>
      <div className="kpi-grid">
        <KpiCard
          label="Active deals"
          value={hasLoaded ? stats.active_deals : "—"}
          trend="in pipeline"
          icon={<BarChart3 size={20} color="#0b1b2a" />}
        />
        <KpiCard
          label="Avg score"
          value={hasLoaded ? stats.avg_score : "—"}
          trend="out of 100"
          icon={<Target size={20} color="#9a7836" />}
        />
        <KpiCard
          label="Pending approvals"
          value={hasLoaded ? stats.pending_approvals : "—"}
          trend="awaiting a human"
          icon={<Mail size={20} color="#8c2c28" />}
        />
        <KpiCard
          label="Portfolio alerts"
          value={hasLoaded ? stats.portfolio_alerts : "—"}
          trend={
            hasLoaded
              ? stats.portfolio_alerts
                ? "needs attention"
                : "all on budget"
              : "checking portfolio"
          }
          icon={<AlertCircle size={20} color="#855614" />}
        />
        <KpiCard
          label="Agent runs"
          value={hasLoaded ? stats.agent_runs : "—"}
          trend="orchestrated"
          icon={<Clock size={20} color="#2d5a79" />}
        />
        <KpiCard
          label="Est. model cost"
          value={hasLoaded ? `$${Number(stats.model_cost_usd ?? 0).toFixed(4)}` : "—"}
          trend={stats.llm_calls ? `${stats.llm_calls} LLM calls` : "no LLM calls yet"}
          icon={<Coins size={20} color="#6c675d" />}
        />
      </div>

      {business && (
        <div className="section">
          <div className="section-head">
            <div>
              <div className="section-title">KMO Overname-Radar</div>
              <div className="section-sub">
                Public storefront · paid dossiers, radar subscriptions and custom leads
              </div>
            </div>
          </div>
          <div className="kpi-grid">
            <KpiCard
              label="Report revenue"
              value={`€${business.report_revenue_eur.toLocaleString("en-BE", { maximumFractionDigits: 2 })}`}
              trend={`${business.paid_reports} paid · ${business.ready_reports} ready`}
              icon={<FileText size={20} color="#9a7836" />}
            />
            <KpiCard
              label="Reports ordered"
              value={business.report_orders}
              trend={`${business.paid_reports} paid`}
              icon={<BarChart3 size={20} color="#0b1b2a" />}
            />
            <KpiCard
              label="Radar MRR"
              value={`€${business.monthly_recurring_eur.toLocaleString("en-BE", { maximumFractionDigits: 2 })}`}
              trend={`${business.active_radar_subscriptions} active of ${business.radar_subscriptions}`}
              icon={<Activity size={20} color="#2d5a79" />}
            />
            <KpiCard
              label="Custom radar leads"
              value={business.new_custom_inquiries}
              trend={`${business.custom_inquiries} total`}
              icon={<Mail size={20} color="#855614" />}
            />
          </div>
        </div>
      )}

      <div className="section">
        <div className="section-head">
          <div>
            <div className="section-title">Pipeline by stage</div>
            <div className="section-sub">Live view of all deals in the database</div>
          </div>
        </div>
        <div className="bar-chart">
          <div className="chart-title">Deals per stage</div>
          <div className="bar-group">
            {STAGE_ORDER.map((s) => {
              const count = pipeline.find((p) => p.stage === s)?.count ?? 0;
              const h = count > 0 ? Math.max(8, Math.round((count / maxBar) * 100)) : 0;
              return (
                <div key={s} className="bar-col">
                  <div className="bar-track">
                    <div
                      className={`bar-fill ${count === 0 ? "zero" : ""}`}
                      style={{ height: `${h}%`, background: STAGE_COLOR[s] }}
                    >
                      <span className="val">{count}</span>
                    </div>
                  </div>
                  <div className="label" title={STAGE_LABEL[s]}>
                    {STAGE_LABEL[s]}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      <div className="section">
        <div className="section-head">
          <div>
            <div className="section-title">Deals</div>
            <div className="section-sub">KBO / NBB / Gazette enriched Belgian SMEs</div>
          </div>
          <div className="button-bar">
            <button
              className="btn primary"
              onClick={() => runAgent("sourcing")}
              disabled={!!running.sourcing}
            >
              {running.sourcing ? <RefreshCw size={16} /> : <Play size={16} />}
              {running.sourcing ? "Sourcing…" : "Run sourcing scan"}
            </button>
            <button className="btn" onClick={() => runAgent("ops")} disabled={!!running.ops}>
              {running.ops ? "Running…" : "Run Ops KPI check"}
            </button>
            <button className="btn" onClick={handleExport}>
              <Download size={16} /> Export pipeline .xlsx
            </button>
          </div>
        </div>
        <div className="search-box" style={{ marginBottom: 12 }}>
          <input
            placeholder="Search company, sector, region or stage…"
            value={query}
            onChange={(e: ChangeEvent<HTMLInputElement>) => setQuery(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && fetchData()}
            aria-label="Search deals"
          />
        </div>
        <div className="table-wrap">
          <table className="deals-table">
            <thead>
              <tr>
                <th style={{ width: "30%" }}>Company</th>
                <th style={{ width: "18%" }}>Sector</th>
                <th style={{ width: "15%" }}>Stage</th>
                <th style={{ width: "7%" }}>Score</th>
                <th style={{ width: "30%" }}>Thesis fit</th>
              </tr>
            </thead>
            <tbody>
              {deals.map((d) => (
                <tr
                  key={d.id}
                  onClick={() => openDrawer?.(d)}
                  style={{ cursor: "pointer" }}
                  title="Open deal detail"
                >
                  <td>
                    <div className="company-name" title={d.company_name}>
                      {d.company_name}
                    </div>
                    <div className="cell-mono company-meta" title={d.website || ""}>
                      KBO {d.kbo_number} · {fmtWebsite(d.website)}
                    </div>
                  </td>
                  <td title={`${d.sector} · ${d.region}`}>{d.sector}</td>
                  <td>
                    <span className={`pill ${d.stage}`}>{STAGE_LABEL[d.stage]}</span>
                  </td>
                  <td className="score-cell">{d.score}</td>
                  <td title={d.thesis_fit || ""}>{d.thesis_fit || "—"}</td>
                </tr>
              ))}
              {deals.length === 0 && !loading && (
                <tr>
                  <td colSpan={5} className="table-empty">
                    No deals found. Run a sourcing scan or change your search.
                  </td>
                </tr>
              )}
              {loading && deals.length === 0 && (
                <tr>
                  <td colSpan={5} className="table-empty">
                    Loading…
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
      {toastNode}
    </div>
  );
}

function KpiCard({
  label,
  value,
  trend,
  icon,
}: {
  label: string;
  value: ReactNode;
  trend: string;
  icon: ReactNode;
}) {
  return (
    <div className="kpi-card">
      <div className="kpi-top">
        <div className="kpi-label">{label}</div>
        <div className="kpi-icon">{icon}</div>
      </div>
      <div className="kpi-value">{value}</div>
      <div className="kpi-trend">{trend}</div>
    </div>
  );
}
