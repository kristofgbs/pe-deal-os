import { useEffect, useMemo, useState } from "react";
import { Loader2, RefreshCw, ShieldCheck, Sparkles, TrendingUp, Download } from "lucide-react";
import { publicApi } from "./publicApi";
import { makeT } from "./i18n";
import type { Lang, PublicConfig } from "./publicTypes";
import { PageShell } from "./SiteChrome";
import { BillingPortalInline, RadarForm } from "./RadarForm";

interface Props {
  lang: Lang;
  setLang: (lang: Lang) => void;
}

export default function RadarPage({ lang, setLang }: Props) {
  const t = useMemo(() => makeT(lang), [lang]);
  const [config, setConfig] = useState<PublicConfig | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    publicApi.config().then(setConfig).catch(() => setFailed(true));
  }, []);

  const nl = lang === "nl";
  const price = config?.pricing.radar_weekly_eur ?? 49;

  return (
    <PageShell lang={lang} setLang={setLang} t={t} config={config}>
      <section className="hero radar-hero">
        <div className="site-container hero-inner">
          <div className="overline hero-overline"><span className="rule-dot" /> {t("modal.radar.eyebrow")}</div>
          <h1 className="serif hero-title radar-hero-title">
            {nl
              ? "Elke week nieuwe overnamedoelwitten in jouw sector."
              : "New acquisition targets in your sector, every week."}
          </h1>
          <p className="hero-lead">
            {nl
              ? "De radar scant openbare KBO/BCE- en NBB-gegevens op jouw sectoren en regio. Je ontvangt enkel nieuwe kandidaten met Acquisition Fit Score en rode vlaggen — nooit hetzelfde bedrijf twee keer."
              : "The radar scans public KBO/BCE and NBB data for your sectors and region. You receive only new candidates with an Acquisition Fit Score and red flags — never the same company twice."}
          </p>
        </div>
      </section>

      <section className="section radar-main">
        <div className="site-container radar-grid">
          <div className="radar-info">
            <div className="overline"><span className="rule" /> {nl ? "Wat je krijgt" : "What you get"}</div>
            <h2 className="serif section-title">
              {nl ? "Een shortlist die zichzelf aanvult." : "A shortlist that fills itself."}
            </h2>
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
                { n: "01", txt: nl ? "Kies je sectoren, regio en minimumdrempels." : "Pick your sectors, region and minimum thresholds." },
                { n: "02", txt: nl ? "Wij screenen elke week nieuwe bedrijven in de openbare cijfers." : "We screen new companies in the public filings every week." },
                { n: "03", txt: nl ? "Je krijgt een digest per e-mail plus een Excel-export." : "You receive an email digest plus an Excel export." },
              ].map((s) => (
                <div className="radar-step" key={s.n}>
                  <span className="step-num serif">{s.n}</span>
                  <p>{s.txt}</p>
                </div>
              ))}
            </div>

            <div className="radar-portal">
              <h3 className="serif">{t("portal.title")}</h3>
              <p>{t("portal.desc")}</p>
              <BillingPortalInline lang={lang} t={t} />
            </div>
          </div>

          <div className="radar-form-card">
            <div className="pm-eyebrow">{t("modal.radar.eyebrow")}</div>
            <h2 className="serif">
              {nl ? "Start je radar" : "Start your radar"}
            </h2>
            <div className="radar-price-line">
              <span className="serif">€{price}</span>
              <span>{t("pricing.perMonth")} · {t("modal.report.vat")}</span>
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
