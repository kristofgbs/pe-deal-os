import { useEffect, useMemo, useState } from "react";
import {
  ArrowRight,
  Database,
  FileText,
  Landmark,
  ListChecks,
  ShieldAlert,
  Table2,
  Workflow,
} from "lucide-react";
import { publicApi, spaClick } from "./publicApi";
import { makeT } from "./i18n";
import type { Lang, PublicConfig } from "./publicTypes";
import { PageShell } from "./SiteChrome";
import ReportCheckoutModal from "./ReportCheckoutModal";

interface Props {
  lang: Lang;
  setLang: (lang: Lang) => void;
}

export default function HowItWorksPage({ lang, setLang }: Props) {
  const t = useMemo(() => makeT(lang), [lang]);
  const [config, setConfig] = useState<PublicConfig | null>(null);
  const [reportModal, setReportModal] = useState<{ open: boolean; number: string }>({ open: false, number: "" });

  useEffect(() => {
    publicApi.config().then(setConfig).catch(() => undefined);
  }, []);

  const steps = [
    { n: "01", title: t("how.step1Title"), text: t("how.step1Text"), detail: t("howPage.step1Detail") },
    { n: "02", title: t("how.step2Title"), text: t("how.step2Text"), detail: t("howPage.step2Detail") },
    { n: "03", title: t("how.step3Title"), text: t("how.step3Text"), detail: t("howPage.step3Detail") },
  ];

  const deliverables = [
    { icon: <FileText size={18} />, title: t("howPage.dossier.i1.title"), text: t("howPage.dossier.i1.text") },
    { icon: <ShieldAlert size={18} />, title: t("howPage.dossier.i2.title"), text: t("howPage.dossier.i2.text") },
    { icon: <ListChecks size={18} />, title: t("howPage.dossier.i3.title"), text: t("howPage.dossier.i3.text") },
    { icon: <Table2 size={18} />, title: t("howPage.dossier.i4.title"), text: t("howPage.dossier.i4.text") },
  ];

  const layers = [
    { icon: <Landmark size={18} />, title: t("howPage.tech.l1.title"), text: t("howPage.tech.l1.text") },
    { icon: <Database size={18} />, title: t("howPage.tech.l2.title"), text: t("howPage.tech.l2.text") },
    { icon: <Workflow size={18} />, title: t("howPage.tech.l3.title"), text: t("howPage.tech.l3.text") },
  ];

  return (
    <PageShell lang={lang} setLang={setLang} t={t} config={config}>
      <section className="hero page-hero">
        <div className="site-container hero-inner">
          <div className="overline hero-overline"><span className="rule-dot" /> {t("howPage.eyebrow")}</div>
          <h1 className="serif hero-title page-hero-title">{t("howPage.title")}</h1>
          <p className="hero-lead">{t("howPage.lead")}</p>
        </div>
      </section>

      <section className="section">
        <div className="site-container">
          <div className="how-steps">
            {steps.map((s) => (
              <article className="how-step" key={s.n}>
                <span className="how-step-num serif">{s.n}</span>
                <div>
                  <h2 className="serif">{s.title}</h2>
                  <p>{s.text}</p>
                  <p className="how-step-detail">{s.detail}</p>
                </div>
              </article>
            ))}
          </div>
        </div>
      </section>

      <section className="section section-tinted">
        <div className="site-container dossier-grid">
          <div className="dossier-copy">
            <div className="overline"><span className="rule" /> {t("howPage.dossier.eyebrow")}</div>
            <h2 className="serif section-title">{t("howPage.dossier.title")}</h2>
            <p className="section-sub">{t("howPage.dossier.lead")}</p>
            <div className="deliverables-grid">
              {deliverables.map((d) => (
                <article className="deliverable" key={d.title}>
                  <span className="deliverable-icon">{d.icon}</span>
                  <h3>{d.title}</h3>
                  <p>{d.text}</p>
                </article>
              ))}
            </div>
            <div className="how-cta-row">
              <button type="button" className="btn btn-primary btn-lg" onClick={() => setReportModal({ open: true, number: "" })}>
                <FileText size={15} /> {t("howPage.dossier.cta")}
              </button>
              <a className="text-link" href="/radar" onClick={spaClick("/radar")}>
                {t("home.cta.radar")} <ArrowRight size={14} />
              </a>
            </div>
            <p className="how-note">{t("howPage.note")}</p>
          </div>
          <aside className="dossier-outline" aria-label={t("howPage.outline.label")}>
            <div className="dossier-outline-top">
              <span className="dossier-outline-label">{t("howPage.outline.label")}</span>
              <span className="dossier-outline-free">{t("howPage.outline.free")}</span>
            </div>
            <ol className="dossier-outline-list">
              {[1, 2, 3, 4, 5, 6].map((i) => (
                <li key={i}>
                  <span>0{i}</span>
                  <strong>{t(`howPage.outline.r${i}`)}</strong>
                </li>
              ))}
            </ol>
            <p className="dossier-outline-note">{t("howPage.outline.note")}</p>
          </aside>
        </div>
      </section>

      <section className="section">
        <div className="site-container">
          <div className="section-head">
            <div className="overline"><span className="rule" /> {t("howPage.tech.eyebrow")}</div>
            <h2 className="serif section-title">{t("howPage.tech.title")}</h2>
            <p className="section-sub">{t("howPage.tech.lead")}</p>
          </div>
          <div className="tech-grid">
            {layers.map((l, i) => (
              <article className="tech-card" key={l.title}>
                <div className="tech-card-top">
                  <span className="tech-card-icon">{l.icon}</span>
                  <span className="tech-card-num">0{i + 1}</span>
                </div>
                <h3>{l.title}</h3>
                <p>{l.text}</p>
              </article>
            ))}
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
    </PageShell>
  );
}
