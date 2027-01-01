import { useEffect, useMemo, useState } from "react";
import { ArrowRight, Download, Loader2, RefreshCw, ShieldCheck, Sparkles, TrendingUp } from "lucide-react";
import { navigate, publicApi } from "./publicApi";
import { BAND_LABELS, REGION_LABELS, formatDate, formatEur, makeT } from "./i18n";
import type { Lang, PublicConfig, RadarViewResponse } from "./publicTypes";
import { PageShell } from "./SiteChrome";
import { RadarForm } from "./RadarForm";

interface Props {
  lang: Lang;
  setLang: (lang: Lang) => void;
}

function currentToken(): string {
  return new URLSearchParams(window.location.search).get("t") || "";
}

export default function RadarPage({ lang, setLang }: Props) {
  const t = useMemo(() => makeT(lang), [lang]);
  const [config, setConfig] = useState<PublicConfig | null>(null);
  const [failed, setFailed] = useState(false);
  const [token] = useState(currentToken);
  const [view, setView] = useState<RadarViewResponse | null>(null);
  const [loadingView, setLoadingView] = useState(Boolean(token));
  const [viewError, setViewError] = useState(false);

  useEffect(() => {
    publicApi.config().then(setConfig).catch(() => setFailed(true));
  }, []);

  useEffect(() => {
    if (!token) return;
    let alive = true;
    publicApi
      .radar(token)
      .then((res) => {
        if (alive) setView(res);
      })
      .catch(() => {
        if (alive) setViewError(true);
      })
      .finally(() => {
        if (alive) setLoadingView(false);
      });
    return () => {
      alive = false;
    };
  }, [token]);

  const nl = lang === "nl";

  if (token) {
    const matches = view?.matches || [];
    const meta = view?.meta || {};
    const regionLabel = view ? REGION_LABELS[lang][view.region] || view.region : "";
    const generated = reqDate(meta.generated_at);
    return (
      <PageShell lang={lang} setLang={setLang} t={t} config={config}>
        <section className="hero radar-hero">
          <div className="site-container hero-inner">
            <div className="overline hero-overline"><span className="rule-dot" /> {t("radar.results.eyebrow")}</div>
            <h1 className="serif hero-title radar-hero-title">{t("radar.results.title")}</h1>
            <p className="hero-lead">{t("radar.results.subtitle")}</p>
          </div>
        </section>

        <section className="section radar-main">
          <div className="site-container">
            {loadingView ? (
              <div className="radar-state"><Loader2 size={22} className="spin" /> <span>{t("radar.results.loading")}</span></div>
            ) : viewError || !view ? (
              <div className="radar-state">
                <p>{t("radar.results.notFound")}</p>
                <button type="button" className="btn btn-primary" onClick={() => navigate("/radar")}>
                  {t("radar.results.newSearch")} <ArrowRight size={15} />
                </button>
              </div>
            ) : (
              <div className="radar-results">
                <div className="radar-results-head">
                  <div>
                    <div className="radar-result-filters">
                      {view.sector_labels.join(" · ")}
                      {regionLabel && <> · {regionLabel}</>}
                    </div>
                    <p className="radar-result-permalink">{t("radar.results.permalink")}</p>
                  </div>
                  <div className="radar-result-actions">
                    {view.export_url && (
                      <a className="btn btn-primary" href={view.export_url} download>
                        <Download size={15} /> {t("radar.results.download")}
                      </a>
                    )}
                    <button type="button" className="btn btn-ghost" onClick={() => navigate("/radar")}>
                      <RefreshCw size={14} /> {t("radar.results.newSearch")}
                    </button>
                  </div>
                </div>

                <div className="radar-result-stats">
                  <div>
                    <span className="stat-label">{t("radar.results.matches")}</span>
                    <span className="stat-value serif">{matches.length}</span>
                  </div>
                  <div>
                    <span className="stat-label">{t("radar.results.scanned")}</span>
                    <span className="stat-value serif">{Number(meta.candidates_scanned ?? 0)}</span>
                  </div>
                  <div>
                    <span className="stat-label">{t("radar.results.updated")}</span>
                    <span className="stat-value stat-value-sm">{generated ? formatDate(generated, t) : "—"}</span>
                  </div>
                  <div>
                    <span className="stat-label">{t("radar.results.next")}</span>
                    <span className="stat-value stat-value-sm">{formatDate(view.next_run_at, t)}</span>
                  </div>
                </div>

                {matches.length === 0 ? (
                  <div className="radar-empty">
                    <h2 className="serif">{t("radar.results.emptyTitle")}</h2>
                    <p>{t("radar.results.emptyText")}</p>
                  </div>
                ) : (
                  <div className="rep-table-wrap radar-table-wrap">
                    <table className="rep-table radar-table">
                      <thead>
                        <tr>
                          <th>{t("radar.results.colCompany")}</th>
                          <th>{t("radar.results.colScore")}</th>
                          <th>{t("radar.results.colRegion")}</th>
                          <th>{t("radar.results.colNace")}</th>
                          <th>{t("radar.results.colYear")}</th>
                          <th>{t("radar.results.colTurnover")}</th>
                          <th>{t("radar.results.colEquity")}</th>
                          <th>{t("radar.results.colFlags")}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {matches.map((m) => (
                          <tr key={m.enterprise_number}>
                            <td data-label={t("radar.results.colCompany")}>
                              <strong className="radar-company">{m.name || "—"}</strong>
                              <span className="radar-company-num">{m.formatted_number || m.enterprise_number}</span>
                            </td>
                            <td data-label={t("radar.results.colScore")}>
                              <span className={`radar-score band-${m.band}`}>{m.score}</span>
                              <span className="radar-band">{BAND_LABELS[lang][m.band] || m.band}</span>
                            </td>
                            <td data-label={t("radar.results.colRegion")}>{m.region ? REGION_LABELS[lang][m.region] || m.region : "—"}</td>
                            <td className="radar-nace" data-label={t("radar.results.colNace")}>{m.nace_text || "—"}</td>
                            <td data-label={t("radar.results.colYear")}>{m.latest_year ?? "—"}</td>
                            <td data-label={t("radar.results.colTurnover")}>{m.turnover_eur === null ? "—" : formatEur(m.turnover_eur, t)}</td>
                            <td data-label={t("radar.results.colEquity")}>{m.equity_eur === null ? "—" : formatEur(m.equity_eur, t)}</td>
                            <td className="radar-flags-cell" data-label={t("radar.results.colFlags")}>
                              {m.red_flag_count > 0 ? `${m.red_flag_count} · ${m.red_flags_text}` : "—"}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}
          </div>
        </section>
      </PageShell>
    );
  }

  return (
    <PageShell lang={lang} setLang={setLang} t={t} config={config}>
      <section className="hero radar-hero">
        <div className="site-container hero-inner">
          <div className="overline hero-overline"><span className="rule-dot" /> {t("modal.radar.eyebrow")}</div>
          <h1 className="serif hero-title radar-hero-title">{t("radar.hero.title")}</h1>
          <p className="hero-lead">{t("radar.hero.lead")}</p>
        </div>
      </section>

      <section className="section radar-main">
        <div className="site-container radar-grid">
          <div className="radar-info">
            <div className="overline"><span className="rule" /> {t("radar.info.eyebrow")}</div>
            <h2 className="serif section-title">{t("radar.info.title")}</h2>
            <ul className="radar-features">
              {[
                { icon: TrendingUp, text: t("pricing.card2.f1") },
                { icon: Sparkles, text: t("pricing.card2.f2") },
                { icon: Download, text: t("pricing.card2.f3") },
                { icon: ShieldCheck, text: t("pricing.card2.f4") },
                { icon: RefreshCw, text: t("pricing.card2.f5") },
              ].map((f) => {
                const Icon = f.icon;
                return (
                  <li key={f.text}>
                    <span className="radar-feature-icon"><Icon size={16} /></span>
                    <span>{f.text}</span>
                  </li>
                );
              })}
            </ul>

            <div className="radar-steps">
              {[
                { n: "01", txt: t("radar.steps.1") },
                { n: "02", txt: t("radar.steps.2") },
                { n: "03", txt: t("radar.steps.3") },
              ].map((s) => (
                <div className="radar-step" key={s.n}>
                  <span className="step-num serif">{s.n}</span>
                  <p>{s.txt}</p>
                </div>
              ))}
            </div>
          </div>

          <div className="radar-form-card">
            <div className="pm-eyebrow">{t("modal.radar.eyebrow")}</div>
            <h2 className="serif">{t("radar.form.title")}</h2>
            <div className="radar-price-line">
              <span className="serif">{t("radar.form.price")}</span>
              <span>{t("radar.form.priceNote")}</span>
            </div>
            {config ? (
              <RadarForm config={config} lang={lang} t={t} />
            ) : failed ? (
              <div className="form-error" role="alert">
                {nl ? "De server is even niet bereikbaar. Herlaad de pagina." : "The server is temporarily unreachable. Reload the page."}
              </div>
            ) : (
              <div className="radar-form-loading"><Loader2 size={18} className="spin" /></div>
            )}
          </div>
        </div>
      </section>
    </PageShell>
  );
}

function reqDate(value: unknown): string | null {
  return typeof value === "string" && value ? value : null;
}
