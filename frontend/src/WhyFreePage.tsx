import { useEffect, useMemo, useState } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  Braces,
  Check,
  Database,
  FileText,
  Layers,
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

const LINKEDIN = "https://www.linkedin.com/in/kristofgb/";

export default function WhyFreePage({ lang, setLang }: Props) {
  const t = useMemo(() => makeT(lang), [lang]);
  const [config, setConfig] = useState<PublicConfig | null>(null);
  const [reportOpen, setReportOpen] = useState(false);

  useEffect(() => {
    publicApi.config().then(setConfig).catch(() => undefined);
  }, []);

  const pillars = [
    { icon: <Workflow size={19} />, k: "agent" },
    { icon: <Database size={19} />, k: "rag" },
    { icon: <Braces size={19} />, k: "structured" },
    { icon: <Layers size={19} />, k: "stack" },
  ];

  const projects = [
    {
      key: "keltes",
      name: "Keltes",
      domain: "keltes.com",
      href: "https://keltes.com/",
      tag: t("whyPage.keltes.tag"),
      desc: t("whyPage.keltes.desc"),
      featured: true,
    },
    {
      key: "mailyen",
      name: "Mailyen",
      domain: "mailyen.com",
      href: "https://mailyen.com/",
      tag: t("whyPage.mailyen.tag"),
      desc: t("whyPage.mailyen.desc"),
      featured: false,
    },
  ];

  return (
    <PageShell lang={lang} setLang={setLang} t={t} config={config}>
      <section className="why-page-dark">
        <div className="site-container">
          <div className="why-page-hero">
            <figure className="why-portrait">
              <img
                src="/kristof-gombosuren.jpg"
                alt="Kristof Gombosuren"
                width={960}
                height={1200}
              />
              <figcaption>{t("whyPage.photoCaption")}</figcaption>
            </figure>

            <div className="why-page-copy">
              <div className="overline"><span className="rule" /> {t("why.eyebrow")}</div>
              <h1 className="why-page-title">{t("whyPage.title")}</h1>
              <p className="why-page-lead">{t("why.lead")}</p>

              <div className="why-page-maker">
                <div>
                  <span className="why-page-name">Kristof Gombosuren</span>
                  <span className="why-page-role">{t("whyPage.roleLine")}</span>
                </div>
                <a className="why-linkedin-btn" href={LINKEDIN} target="_blank" rel="noopener noreferrer">
                  LinkedIn <ArrowUpRight size={15} />
                </a>
              </div>

              <p className="why-free"><Check size={15} /> {t("whyPage.freeLine")}</p>
            </div>
          </div>

          <div className="why-page-tech">
            <div className="why-page-tech-head">
              <div className="overline"><span className="rule" /> {t("whyPage.tech.eyebrow")}</div>
              <h2>{t("whyPage.tech.title")}</h2>
              <p>{t("whyPage.tech.lead")}</p>
            </div>
            <div className="why-pillars">
              {pillars.map((p) => (
                <article className="why-pillar" key={p.k}>
                  <span className="why-pillar-icon">{p.icon}</span>
                  <span className="why-pillar-tag">{t(`why.${p.k}.tag`)}</span>
                  <h3>{t(`why.${p.k}.title`)}</h3>
                  <p>{t(`why.${p.k}.text`)}</p>
                </article>
              ))}
            </div>
          </div>
        </div>
      </section>

      <section className="section section-tinted">
        <div className="site-container">
          <div className="section-head">
            <div className="overline"><span className="rule" /> {t("whyPage.projects.eyebrow")}</div>
            <h2 className="serif section-title">{t("whyPage.projects.title")}</h2>
            <p className="section-sub">{t("whyPage.projects.lead")}</p>
          </div>

          <div className="projects-grid">
            {projects.map((p) => (
              <article className={`project-card ${p.featured ? "project-card-featured" : ""}`} key={p.key}>
                <div className="project-card-top">
                  <span className="project-tag">{p.tag}</span>
                  <span className="project-domain">{p.domain}</span>
                </div>
                <h3 className="serif">{p.name}</h3>
                <p>{p.desc}</p>
                <a className="project-link" href={p.href} target="_blank" rel="noopener noreferrer">
                  {t("whyPage.visit")} {p.domain} <ArrowUpRight size={15} />
                </a>
              </article>
            ))}
          </div>

          <div className="referral-card">
            <div>
              <h3 className="serif">{t("whyPage.referral.title")}</h3>
              <p>{t("whyPage.referral.text")}</p>
            </div>
            <a className="btn btn-primary btn-lg" href={LINKEDIN} target="_blank" rel="noopener noreferrer">
              {t("whyPage.referral.cta")} <ArrowUpRight size={15} />
            </a>
          </div>
        </div>
      </section>

      <section className="section site-cta">
        <div className="site-container site-cta-inner">
          <div>
            <div className="overline"><span className="rule" /> {t("home.cta.eyebrow")}</div>
            <h2 className="serif section-title">{t("home.cta.title")}</h2>
            <p className="section-sub">{t("home.cta.text")}</p>
          </div>
          <div className="site-cta-actions">
            <button type="button" className="btn btn-primary btn-lg" onClick={() => setReportOpen(true)}>
              <FileText size={15} /> {t("whyPage.openCta")}
            </button>
            <a className="btn btn-ghost btn-lg" href="/" onClick={spaClick("/")}>
              {t("whyPage.back")} <ArrowRight size={15} />
            </a>
          </div>
        </div>
      </section>

      <ReportCheckoutModal
        open={reportOpen}
        initialNumber=""
        lang={lang}
        t={t}
        onClose={() => setReportOpen(false)}
      />
    </PageShell>
  );
}
