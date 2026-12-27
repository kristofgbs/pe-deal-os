import type { CSSProperties } from "react";
import {
  AlertTriangle,
  ArrowRight,
  Building2,
  FileSpreadsheet,
  FileText,
  Lock,
  RefreshCw,
  ShieldAlert,
  ListChecks,
} from "lucide-react";
import {
  BAND_LABELS,
  formatDate,
  formatEur,
  formatNumber,
  formatPct,
  MODEL_LABELS,
  REGION_LABELS,
  SEVERITY_LABELS,
  type TFunc,
} from "./i18n";
import type { Lang, PreviewResponse } from "./publicTypes";

interface Props {
  data: PreviewResponse;
  lang: Lang;
  t: TFunc;
  onUnlock: () => void;
  onReset: () => void;
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="metric-tile">
      <span className="metric-label">{label}</span>
      <span className="metric-value serif">{value}</span>
    </div>
  );
}

export default function PreviewPanel({ data, lang, t, onUnlock, onReset }: Props) {
  const c = data.company;
  const h = data.headline;
  const band = data.score.band;
  const bandLabel = BAND_LABELS[lang][band] || band;
  const dialStyle = {
    background: `conic-gradient(var(--dial-color, var(--brass)) ${Math.max(0, Math.min(100, data.score.total))}%, var(--line) 0)`,
  } as CSSProperties;

  const regionLabel = c.region ? REGION_LABELS[lang][c.region] || c.region : "";
  const metaParts = [c.formatted_number, c.legal_form, c.municipality, regionLabel].filter(Boolean);
  const modelLabel = h.filing_model ? MODEL_LABELS[lang][h.filing_model] || h.filing_model : t("preview.na");
  const flag = data.visible_red_flag;
  const hidden = data.locked_red_flag_count;

  return (
    <section className="preview-wrap" aria-live="polite">
      <div className="site-container">
        <article className={`preview-card band-${band}`}>
          <header className="preview-head">
            <div className="preview-id">
              <div className="overline">
                {t("preview.eyebrow")}
                {data.mock_mode && <span className="demo-tag">Demo</span>}
              </div>
              <h2 className="serif preview-name">{c.name}</h2>
              <div className="preview-meta">
                <span>{metaParts.join(" · ")}</span>
                {c.status && (
                  <span className={`status-chip ${["active", "actief"].includes(String(c.status).toLowerCase()) ? "ok" : ""}`}>
                    {c.status}
                  </span>
                )}
              </div>
            </div>
            <div className="preview-score">
              <div className="score-dial" style={dialStyle}>
                <div className="score-dial-inner">
                  <span className="score-num serif">{data.score.total}</span>
                  <span className="score-of">/ 100</span>
                </div>
              </div>
              <div className="score-caption">
                <span className="score-caption-label">{t("preview.score")}</span>
                <strong>{bandLabel}</strong>
              </div>
            </div>
          </header>

          {data.mock_mode && (
            <div className="preview-demo-note">
              <AlertTriangle size={13} /> {t("preview.demoNote")}
            </div>
          )}

          <div className="headline-grid">
            <Metric label={t("preview.year")} value={h.year ? String(h.year) : t("preview.na")} />
            <Metric label={t("preview.turnover")} value={formatEur(h.turnover_eur, t)} />
            <Metric label={t("preview.netIncome")} value={formatEur(h.net_income_eur, t)} />
            <Metric label={t("preview.equity")} value={formatEur(h.equity_eur, t)} />
            <Metric label={t("preview.netMargin")} value={formatPct(h.net_margin_pct, t)} />
            <Metric label={t("preview.employees")} value={formatNumber(h.employees_fte, t)} />
            <Metric label={t("preview.filingDate")} value={formatDate(h.filing_date, t)} />
            <Metric label={t("preview.filingModel")} value={modelLabel} />
          </div>

          <div className="preview-flag-row">
            <div className={`flag-card sev-${flag?.severity || "none"}`}>
              <div className="flag-card-head">
                <span className="flag-icon">
                  <ShieldAlert size={16} />
                </span>
                <span className="flag-title">{flag ? t("preview.flagTitle") : t("preview.flagNone")}</span>
                {flag && (
                  <span className={`sev-chip sev-${flag.severity}`}>{SEVERITY_LABELS[lang][flag.severity] || flag.severity}</span>
                )}
              </div>
              {flag && (
                <>
                  <strong className="flag-name">{flag.title}</strong>
                  <p className="flag-evidence">{flag.evidence}</p>
                </>
              )}
            </div>
            {hidden > 0 && (
              <div className="hidden-flags">
                <Lock size={14} />
                <span>{t("preview.flagMore", { n: hidden })}</span>
              </div>
            )}
          </div>

          <div className="preview-actions">
            <button type="button" className="btn btn-primary btn-lg" onClick={onUnlock}>
              <Lock size={15} /> {t("preview.unlockCta")}
            </button>
            <button type="button" className="btn btn-ghost" onClick={onReset}>
              <RefreshCw size={14} /> {t("preview.newSearch")}
            </button>
          </div>
        </article>

        <div className="locked-block">
          <div className="locked-block-head">
            <div className="overline">{t("preview.lockedEyebrow")}</div>
            <h3 className="serif">{t("preview.lockedTitle")}</h3>
            <p>{t("preview.lockedText")}</p>
          </div>
          <div className="locked-grid" aria-hidden="true">
            {[
              { icon: FileText, title: t("locked.ic.title"), desc: t("locked.ic.desc") },
              { icon: ShieldAlert, title: t("locked.redteam.title"), desc: t("locked.redteam.desc") },
              { icon: ListChecks, title: t("locked.dd.title"), desc: t("locked.dd.desc") },
              { icon: FileSpreadsheet, title: t("locked.data.title"), desc: t("locked.data.desc") },
            ].map((item) => {
              const Icon = item.icon;
              return (
                <div className="locked-card" key={item.title}>
                  <div className="locked-card-head">
                    <Icon size={16} />
                    <span>{item.title}</span>
                    <span className="locked-pill">
                      <Lock size={11} /> {t("preview.lockedEyebrow").split(" ")[0]}
                    </span>
                  </div>
                  <div className="locked-card-body">
                    <div className="blur-lines">
                      <span style={{ width: "92%" }} />
                      <span style={{ width: "78%" }} />
                      <span style={{ width: "86%" }} />
                      <span style={{ width: "64%" }} />
                      <span style={{ width: "88%" }} />
                      <span style={{ width: "52%" }} />
                    </div>
                    <p className="locked-card-desc">{item.desc}</p>
                  </div>
                </div>
              );
            })}
          </div>
          <div className="locked-cta">
            <button type="button" className="btn btn-primary btn-lg" onClick={onUnlock}>
              <Lock size={15} /> {t("preview.unlockCta")} <ArrowRight size={15} />
            </button>
            <a
              className="text-link"
              href="#prijzen"
              onClick={(e) => {
                e.preventDefault();
                document.querySelector("#prijzen")?.scrollIntoView({ behavior: "smooth", block: "start" });
              }}
            >
              <Building2 size={14} /> {t("preview.moreInfo")}
            </a>
          </div>
        </div>
      </div>
    </section>
  );
}
