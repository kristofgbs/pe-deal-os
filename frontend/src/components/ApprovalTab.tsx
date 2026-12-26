import { useState, useEffect, useCallback, useMemo } from "react";
import { Mail, Clock, CheckCircle2, XCircle, FileText } from "lucide-react";
import { api } from "../api";
import type { ApprovalAction, ApprovalStatus } from "../types";
import { useToast } from "./Toast";

interface Props {
  onChanged?: () => void;
}

type Filter = "all" | ApprovalStatus;

const ACTION_LABEL: Record<string, string> = {
  send_mail: "Send email",
  upload_drive: "Upload to Drive",
  sync_crm_status: "Sync CRM status",
  post_accounting: "Post accounting entry",
};

const STATUS_STYLE: Record<string, { bg: string; color: string; label: string }> = {
  pending: { bg: "#f6edd9", color: "#855614", label: "Pending approval" },
  approved: { bg: "#e8f0e9", color: "#1f5b3a", label: "Approved" },
  rejected: { bg: "#f6e6e2", color: "#8c2c28", label: "Rejected" },
};

/** Mock-mode outcomes say "Draft only — … not sent"; never style them as a sent success. */
const DRAFT_ONLY = /draft only|not sent|no email|not updated|not posted|not uploaded/i;

function fmtDateTime(ts: string | null | undefined): string {
  if (!ts) return "—";
  const iso = ts.includes("T") || ts.endsWith("Z") ? ts : ts.replace(" ", "T") + "Z";
  const d = new Date(iso);
  return Number.isNaN(d.getTime())
    ? ts
    : d.toLocaleString("en-GB", { dateStyle: "short", timeStyle: "short" });
}

/** Human-readable preview of the action payload (emails get a proper letter view). */
function PayloadView({ action }: { action: ApprovalAction }) {
  const p = action.payload || {};
  if (action.action_type === "send_mail") {
    return (
      <div className="mail-preview">
        <div className="mail-row">
          <span>To</span>
          <b>{String(p.to ?? action.target)}</b>
        </div>
        <div className="mail-row">
          <span>Subject</span>
          <b>{String(p.subject ?? "—")}</b>
        </div>
        <div className="mail-body">{String(p.body ?? "")}</div>
      </div>
    );
  }
  return <div className="approval-payload">{JSON.stringify(p, null, 2)}</div>;
}

export default function ApprovalTab({ onChanged }: Props) {
  const { showToast, toastNode } = useToast();
  const [approvals, setApprovals] = useState<ApprovalAction[]>([]);
  const [filter, setFilter] = useState<Filter>("all");
  const [deciding, setDeciding] = useState<Set<number>>(new Set());
  const [error, setError] = useState<string | null>(null);

  // Fetch everything once and filter client-side so the pill counts are always accurate.
  const load = useCallback(async () => {
    try {
      setApprovals(await api.listApprovals());
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);

  useEffect(() => {
    load();
    const iv = setInterval(load, 10000);
    return () => clearInterval(iv);
  }, [load]);

  const counts = useMemo(
    () => ({
      all: approvals.length,
      pending: approvals.filter((a) => a.status === "pending").length,
      approved: approvals.filter((a) => a.status === "approved").length,
      rejected: approvals.filter((a) => a.status === "rejected").length,
    }),
    [approvals]
  );

  const visible = useMemo(
    () => (filter === "all" ? approvals : approvals.filter((a) => a.status === filter)),
    [approvals, filter]
  );

  const handleDecision = async (id: number, decision: "approve" | "reject") => {
    setDeciding((prev) => new Set([...prev, id]));
    try {
      const res = await api.decideApproval(id, decision, "user");
      if (decision === "approve") {
        showToast(res.result_text || "Approved.");
      } else {
        showToast("Request rejected. Nothing was executed.");
      }
      await load();
      onChanged?.();
    } catch (err) {
      showToast((err as Error).message, "error");
      await load();
    } finally {
      setDeciding((prev) => {
        const n = new Set(prev);
        n.delete(id);
        return n;
      });
    }
  };

  const FILTERS: { id: Filter; label: string; count: number }[] = [
    { id: "all", label: "All", count: counts.all },
    { id: "pending", label: "Pending", count: counts.pending },
    { id: "approved", label: "Approved", count: counts.approved },
    { id: "rejected", label: "Rejected", count: counts.rejected },
  ];

  return (
    <div className="approvals-layout">
      <div className="section-head">
        <div className="section-title-row">
          <Mail size={20} />
          <div>
            <div className="section-title">Approval inbox</div>
            <div className="section-sub">
              Side-effect actions stay pending until a human approves them
            </div>
          </div>
        </div>
      </div>

      <div className="filter-pills">
        {FILTERS.map((f) => (
          <button
            key={f.id}
            className={`chip ${filter === f.id ? "active" : ""}`}
            onClick={() => setFilter(f.id)}
          >
            {f.label} ({f.count})
          </button>
        ))}
      </div>

      {error && <div className="error-banner">{error}</div>}

      {visible.length === 0 && !error && (
        <div className="empty">
          <h3>{filter === "all" ? "No approval requests yet" : `No ${filter} requests`}</h3>
          <div className="empty-sub">
            Run an agent (for example Sourcing or Ops) to queue mail, CRM or accounting
            actions here.
          </div>
        </div>
      )}

      <div className="approval-list">
        {visible.map((a) => {
          const st = STATUS_STYLE[a.status] ?? STATUS_STYLE.pending;
          const busy = deciding.has(a.id);
          return (
            <div key={a.id} className="approval-card">
              <div className="approval-header">
                <div>
                  <div className="approval-title">
                    {ACTION_LABEL[a.action_type] || a.action_type}
                  </div>
                  <div className="approval-sub">
                    queued by {a.agent_name} · request #{a.id}
                  </div>
                </div>
                <span className="pill" style={{ background: st.bg, color: st.color }}>
                  {st.label}
                </span>
              </div>
              <div className="approval-meta">
                <span>
                  Target: <b>{a.target}</b>
                </span>
                <span>Sensitivity: {a.sensitivity}</span>
                {a.deal_internal_id !== null && (
                  <span>
                    Deal #{a.deal_internal_id}
                    {a.company_name ? ` · ${a.company_name}` : ""}
                  </span>
                )}
                <span className="cell-mono nowrap">{fmtDateTime(a.created_at)}</span>
              </div>
              {a.reasoning && <div className="approval-reason">{a.reasoning}</div>}
              <PayloadView action={a} />
              {a.status === "approved" && a.result_text && (
                <div
                  className={`approval-result ${DRAFT_ONLY.test(a.result_text) ? "draft" : ""}`}
                >
                  {DRAFT_ONLY.test(a.result_text) ? (
                    <FileText size={14} />
                  ) : (
                    <CheckCircle2 size={14} />
                  )}{" "}
                  {a.result_text}
                </div>
              )}
              <div className="approval-actions">
                {a.status === "pending" ? (
                  <>
                    <button
                      className="btn approve sm"
                      onClick={() => handleDecision(a.id, "approve")}
                      disabled={busy}
                    >
                      {busy ? <Clock size={14} /> : <CheckCircle2 size={14} />}
                      Approve
                    </button>
                    <button
                      className="btn reject sm"
                      onClick={() => handleDecision(a.id, "reject")}
                      disabled={busy}
                    >
                      {busy ? <Clock size={14} /> : <XCircle size={14} />}
                      Reject
                    </button>
                  </>
                ) : (
                  <span className="cell-mono">Decided {fmtDateTime(a.decided_at)}</span>
                )}
              </div>
            </div>
          );
        })}
      </div>
      {toastNode}
    </div>
  );
}
