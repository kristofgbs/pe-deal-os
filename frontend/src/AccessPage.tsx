import { useEffect, useMemo, useState } from "react";
import { ArrowUpRight, FileText, X } from "lucide-react";
import { navigate, publicApi, spaClick } from "./publicApi";
import { makeT } from "./i18n";
import type { Lang, PublicConfig } from "./publicTypes";
import { PageShell } from "./SiteChrome";
import AccessCards from "./components/AccessCards";
import CustomInquiry from "./components/CustomInquiry";
import ReportCheckoutModal from "./ReportCheckoutModal";
import { RadarForm } from "./RadarForm";

interface Props {
  lang: Lang;
  setLang: (lang: Lang) => void;
}

export default function AccessPage({ lang, setLang }: Props) {
  const t = useMemo(() => makeT(lang), [lang]);
  const [config, setConfig] = useState<PublicConfig | null>(null);
  const [reportModal, setReportModal] = useState<{ open: boolean; number: string }>({ open: false, number: "" });
  const [radarOpen, setRadarOpen] = useState(false);

  useEffect(() => {
    publicApi.config().then(setConfig).catch(() => undefined);
  }, []);

  useEffect(() => {
    if (window.location.hash === "#maatwerk") {
      window.setTimeout(() => document.getElementById("maatwerk")?.scrollIntoView({ behavior: "smooth", block: "start" }), 80);
    }
  }, []);

  useEffect(() => {
    document.body.style.overflow = radarOpen || reportModal.open ? "hidden" : "";
    return () => {
      document.body.style.overflow = "";
    };
  }, [radarOpen, reportModal.open]);

  useEffect(() => {
    if (!radarOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setRadarOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [radarOpen]);

  const faq = [
    { q: t("accessPage.faq.q1"), a: t("accessPage.faq.a1") },
    { q: t("accessPage.faq.q2"), a: t("accessPage.faq.a2") },
    { q: t("accessPage.faq.q3"), a: t("accessPage.faq.a3") },
    { q: t("accessPage.faq.q4"), a: t("accessPage.faq.a4") },
  ];

  return (
    <PageShell lang={lang} setLang={setLang} t={t} config={config}>
      <section className="hero page-hero">
        <div className="site-container hero-inner">
          <div className="overline hero-overline"><span className="rule-dot" /> {t("accessPage.eyebrow")}</div>
          <h1 className="serif hero-title page-hero-title">{t("accessPage.title")}</h1>
          <p className="hero-lead">{t("accessPage.lead")}</p>
        </div>
      </section>

      <section className="section">
        <div className="site-container">
          <AccessCards t={t} onOpenReport={() => setReportModal({ open: true, number: "" })} onOpenRadar={() => setRadarOpen(true)} />
          <div className="access-foot">
            <p>{t("pricing.customNote")}</p>
            <a
              className="access-foot-link"
              href="/toegang#maatwerk"
              onClick={(e) => {
                e.preventDefault();
                navigate("/toegang#maatwerk");
                window.setTimeout(() => document.getElementById("maatwerk")?.scrollIntoView({ behavior: "smooth", block: "start" }), 80);
              }}
            >
              {t("pricing.customCta")} <ArrowUpRight size={15} />
            </a>
          </div>
        </div>
      </section>

      <section className="section section-tinted">
        <div className="site-container">
          <div className="section-head">
            <div className="overline"><span className="rule" /> {t("accessPage.faq.eyebrow")}</div>
            <h2 className="serif section-title">{t("accessPage.faq.title")}</h2>
          </div>
          <div className="faq-grid">
            {faq.map((f) => (
              <article className="faq-item" key={f.q}>
                <h3>{f.q}</h3>
                <p>{f.a}</p>
              </article>
            ))}
          </div>
        </div>
      </section>

      <CustomInquiry lang={lang} t={t} />

      <section className="section site-cta">
        <div className="site-container site-cta-inner">
          <div>
            <div className="overline"><span className="rule" /> {t("home.cta.eyebrow")}</div>
            <h2 className="serif section-title">{t("home.cta.title")}</h2>
            <p className="section-sub">{t("home.cta.text")}</p>
          </div>
          <div className="site-cta-actions">
            <button type="button" className="btn btn-primary btn-lg" onClick={() => setReportModal({ open: true, number: "" })}>
              <FileText size={15} /> {t("home.cta.report")}
            </button>
            <a className="btn btn-ghost btn-lg" href="/radar" onClick={spaClick("/radar")}>
              {t("home.cta.radar")} <ArrowUpRight size={15} />
            </a>
          </div>
        </div>
      </section>

      <ReportCheckoutModal
        open={reportModal.open}
        initialNumber={reportModal.number}
        lang={lang}
        t={t}
        onClose={() => setReportModal({ open: false, number: "" })}
      />

      {radarOpen && config && (
        <div className="pm-overlay" role="dialog" aria-modal="true" aria-labelledby="radar-modal-title">
          <div className="pm-backdrop" onClick={() => setRadarOpen(false)} />
          <div className="pm-modal pm-modal-wide">
            <button
              type="button"
              className="pm-close"
              onClick={() => setRadarOpen(false)}
              aria-label={t("modal.close")}
            >
              <X size={18} />
            </button>
            <div className="pm-body">
              <div className="pm-eyebrow">{t("modal.radar.eyebrow")}</div>
              <h2 id="radar-modal-title" className="serif">{t("modal.radar.title")}</h2>
              <p className="pm-desc">{t("modal.radar.desc")}</p>
              <RadarForm config={config} lang={lang} t={t} />
            </div>
          </div>
        </div>
      )}
    </PageShell>
  );
}
