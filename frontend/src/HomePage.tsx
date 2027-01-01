import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import {
  Activity,
  ArrowRight,
  ArrowUpRight,
  FileText,
  Landmark,
  Loader2,
  Lock,
  Search,
  ShieldCheck,
  Sparkles,
  Workflow,
} from "lucide-react";
import { kboClientIssue, navigate, publicApi, PublicApiError, spaClick } from "./publicApi";
import { makeT } from "./i18n";
import type { Lang, PublicConfig } from "./publicTypes";
import { PageShell } from "./SiteChrome";
import BrandMark from "./Brand";
import WorkspacePanel from "./components/WorkspacePanel";

interface Props {
  lang: Lang;
  setLang: (lang: Lang) => void;
}

const VALIDATION = {
  nl: {
    format: "Ongeldig ondernemingsnummer: gebruik 10 cijfers, bv. 0403.170.701 of BE 0403.170.701.",
    prefix: "Ongeldig ondernemingsnummer: een Belgisch KBO/BCE-nummer begint met 0 of 1.",
    check: "Ongeldig ondernemingsnummer: het controlecijfer (mod 97) klopt niet. Controleer het nummer.",
  },
  en: {
    format: "Invalid enterprise number: enter 10 digits, e.g. 0403.170.701 or BE 0403.170.701.",
    prefix: "Invalid enterprise number: a Belgian KBO/BCE number starts with 0 or 1.",
    check: "Invalid enterprise number: the mod-97 check digit does not match. Please check the number.",
  },
} as const;

export default function HomePage({ lang, setLang }: Props) {
  const t = useMemo(() => makeT(lang), [lang]);
  const [config, setConfig] = useState<PublicConfig | null>(null);
  const [configError, setConfigError] = useState(false);

  const [number, setNumber] = useState("");
  const [busy, setBusy] = useState(false);
  const [stage, setStage] = useState(0);
  const [error, setError] = useState("");
  const inputRef = useRef<HTMLInputElement | null>(null);
  const heroRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    publicApi
      .config()
      .then(setConfig)
      .catch(() => setConfigError(true));
  }, []);

  useEffect(() => {
    const focusSearch = () => {
      heroRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
      window.setTimeout(() => inputRef.current?.focus({ preventScroll: true }), 180);
    };
    window.addEventListener("praes:focus-search", focusSearch);
    if (window.location.hash === "#search") window.setTimeout(focusSearch, 60);
    return () => window.removeEventListener("praes:focus-search", focusSearch);
  }, []);

  useEffect(() => {
    if (!busy) {
      setStage(0);
      return;
    }
    const iv = window.setInterval(() => setStage((s) => (s < 2 ? s + 1 : s)), 900);
    return () => window.clearInterval(iv);
  }, [busy]);

  const startReport = useCallback(
    async (raw: string) => {
      if (busy) return;
      const value = raw.trim();
      setError("");
      if (!value) {
        setError(lang === "nl" ? "Vul een ondernemingsnummer in." : "Enter an enterprise number.");
        inputRef.current?.focus();
        return;
      }
      const issue = kboClientIssue(value);
      if (issue) {
        setError(VALIDATION[lang][issue]);
        inputRef.current?.focus();
        return;
      }
      setBusy(true);
      setStage(0);
      try {
        const res = await publicApi.createReport({ enterprise_number: value, lang });
        navigate(res.report_url);
      } catch (err) {
        setError(
          err instanceof PublicApiError
            ? err.message
            : lang === "nl"
              ? "Er ging iets mis. Probeer opnieuw."
              : "Something went wrong. Please try again.",
        );
        setBusy(false);
        inputRef.current?.focus();
      }
    },
    [busy, lang],
  );

  const submit = (e: FormEvent) => {
    e.preventDefault();
    void startReport(number);
  };

  const overviewCards = [
    { href: "/werkwijze", icon: <Workflow size={18} />, n: "01", title: t("home.overview.c1.title"), text: t("home.overview.c1.text"), cta: t("home.overview.cta1") },
    { href: "/waarom-gratis", icon: <Sparkles size={18} />, n: "02", title: t("home.overview.c2.title"), text: t("home.overview.c2.text"), cta: t("home.overview.cta2") },
    { href: "/toegang", icon: <FileText size={18} />, n: "03", title: t("home.overview.c3.title"), text: t("home.overview.c3.text"), cta: t("home.overview.cta3") },
    { href: "/radar", icon: <Activity size={18} />, n: "04", title: t("home.overview.c4.title"), text: t("home.overview.c4.text"), cta: t("home.overview.cta4") },
  ];

  const progressSteps = [t("hero.progress1"), t("hero.progress2"), t("hero.progress3")];

  return (
    <PageShell lang={lang} setLang={setLang} t={t} config={config}>
      {/* ------------------------------------------------------------- screening */}
      <section className="home-hero" id="search" ref={heroRef}>
        <div className="home-hero-left">
          <div className="home-hero-inner">
            <div className="home-hero-top">
              <div className="overline">
                <span className="rule-dot" /> {t("hero.eyebrow")}
              </div>
              <span className="home-hero-kicker">M&amp;A SCREENING</span>
            </div>

            <h1 className="home-hero-title">
              {t("hero.titleLead")}{" "}
              <em>{t("hero.titleAccent")}</em>
            </h1>
            <p className="home-hero-lead">{t("hero.lead")}</p>

            <form className="search-form home-search" onSubmit={submit} noValidate aria-busy={busy}>
              <label htmlFor="kbo-input" className="sr-only">{t("hero.inputLabel")}</label>
              <div className="search-box">
                <Search size={18} className="search-icon" aria-hidden="true" />
                <input
                  id="kbo-input"
                  ref={inputRef}
                  type="text"
                  inputMode="numeric"
                  autoComplete="off"
                  spellCheck={false}
                  placeholder={t("hero.placeholder")}
                  value={number}
                  onChange={(e) => setNumber(e.target.value)}
                  disabled={busy}
                  aria-describedby="kbo-hint"
                />
                <button type="submit" className="btn btn-primary btn-lg search-submit" disabled={busy}>
                  {busy ? <Loader2 size={16} className="spin" /> : <ArrowRight size={16} />}
                  {busy ? t("hero.loading") : t("hero.cta")}
                </button>
              </div>
              <div id="kbo-hint" className="search-hint">
                {t("hero.inputLabel")} · bv. 0403.170.701 of BE 0403.170.701
              </div>
            </form>

            {busy && (
              <div className="hero-progress" role="status" aria-live="polite">
                <Loader2 size={17} className="spin" />
                <div>
                  <strong>{t("hero.progressTitle")}</strong>
                  <span>{progressSteps[stage]}</span>
                </div>
              </div>
            )}

            {error && (
              <div className="inline-error" role="alert">{error}</div>
            )}
            {configError && (
              <div className="inline-error" role="alert">
                {lang === "nl"
                  ? "De server is even niet bereikbaar. Probeer het zo opnieuw."
                  : "The server is temporarily unreachable. Please try again shortly."}
              </div>
            )}

            {config && config.sample_companies.length > 0 && (
              <div className="sample-row">
                <span className="sample-label">{t("hero.samples")}</span>
                {config.sample_companies.slice(0, 4).map((s) => (
                  <button
                    key={s.enterprise_number}
                    type="button"
                    className="sample-chip"
                    disabled={busy}
                    onClick={() => void startReport(s.enterprise_number)}
                  >
                    <strong>{s.name}</strong>
                    <span>{s.formatted_number}</span>
                  </button>
                ))}
                <span className="sample-note">{t("hero.samplesNote")}</span>
              </div>
            )}
          </div>

          <div className="home-hero-foot">
            <span className="home-hero-url">praes.vercel.app</span>
            <span>{lang === "nl" ? "Gratis · België" : "Free · Belgium"}</span>
          </div>
        </div>

        <aside className="home-hero-panel" aria-hidden="true">
          <BrandMark variant="emblem" size={190} className="home-hero-emblem" />
          <span className="home-hero-caption">PRAES · BELGIUM</span>
        </aside>
      </section>

      <div className="home-trust">
        <div className="site-container">
          <div className="trust-strip home-trust-strip" aria-label={lang === "nl" ? "Kernkenmerken" : "Key features"}>
            <div className="trust-item"><Landmark size={15} /><span>{t("hero.trust1")}</span></div>
            <div className="trust-item"><ShieldCheck size={15} /><span>{t("hero.trust2")}</span></div>
            <div className="trust-item"><Sparkles size={15} /><span>{t("hero.trust3")}</span></div>
            <div className="trust-item"><Lock size={15} /><span>{t("hero.trust4")}</span></div>
          </div>
        </div>
      </div>

      {/* ------------------------------------------------------------- workspace */}
      <section className="section home-workspace" id="werkruimte">
        <div className="site-container">
          <div className="section-head section-head-row">
            <div>
              <div className="overline"><span className="rule" /> {t("home.workspace.eyebrow")}</div>
              <h2 className="serif section-title">{t("home.workspace.title")}</h2>
              <p className="section-sub">{t("home.workspace.lead")}</p>
            </div>
            <a className="text-link" href="/workspace" onClick={spaClick("/workspace")}>
              {t("home.workspace.link")} <ArrowRight size={14} />
            </a>
          </div>
          <WorkspacePanel mode="embedded" />
        </div>
      </section>

      {/* --------------------------------------------------------------- overview */}
      <section className="section section-tinted">
        <div className="site-container">
          <div className="section-head">
            <div className="overline"><span className="rule" /> {t("home.overview.eyebrow")}</div>
            <h2 className="serif section-title">{t("home.overview.title")}</h2>
            <p className="section-sub">{t("home.overview.lead")}</p>
          </div>
          <div className="overview-grid">
            {overviewCards.map((c) => (
              <a key={c.href} className="overview-card" href={c.href} onClick={spaClick(c.href)}>
                <div className="overview-card-top">
                  <span className="overview-card-icon">{c.icon}</span>
                  <span className="overview-card-num">{c.n}</span>
                </div>
                <h3>{c.title}</h3>
                <p>{c.text}</p>
                <span className="overview-card-link">{c.cta} <ArrowRight size={14} /></span>
              </a>
            ))}
          </div>
        </div>
      </section>

      {/* ----------------------------------------------------------------- maker */}
      <section className="section home-maker">
        <div className="site-container home-maker-grid">
          <figure className="home-maker-photo">
            <img
              src="/kristof-gombosuren-sm.jpg"
              alt="Kristof Gombosuren"
              width={320}
              height={400}
            />
          </figure>
          <div className="home-maker-copy">
            <div className="overline"><span className="rule" /> {t("why.eyebrow")}</div>
            <h2>{t("home.why.cardTitle")}</h2>
            <p>{t("home.why.cardText")}</p>
            <p className="home-maker-stack">{t("home.why.stack")}</p>
            <div className="home-maker-actions">
              <a
                className="home-maker-linkedin"
                href="https://www.linkedin.com/in/kristofgb/"
                target="_blank"
                rel="noopener noreferrer"
              >
                Kristof Gombosuren · LinkedIn <ArrowUpRight size={15} />
              </a>
              <a className="text-link" href="/waarom-gratis" onClick={spaClick("/waarom-gratis")}>
                {t("home.why.link")} <ArrowRight size={14} />
              </a>
            </div>
          </div>
        </div>
      </section>
    </PageShell>
  );
}
