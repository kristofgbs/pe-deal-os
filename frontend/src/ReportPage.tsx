import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  ChevronLeft,
  FileSpreadsheet,
  FileText,
  Loader2,
  Printer,
  ShieldAlert,
  Clock,
  XCircle,
} from "lucide-react";
import { publicApi, PublicApiError, spaClick } from "./publicApi";
import {
  BAND_LABELS,
  formatDate,
  formatEur,
  formatNumber,
  formatPct,
  MODEL_LABELS,
  REGION_LABELS,
  SEVERITY_LABELS,
  makeT,
} from "./i18n";
import type { Lang, PublicReportResponse, RedFlag, ScoreBreakdown, YearMetrics } from "./publicTypes";
import { LangToggle } from "./SiteChrome";

interface Props {
  token: string;
  lang: Lang;
  setLang: (lang: Lang) => void;
}

const COPY = {
  nl: {
    back: "Terug naar de site",
    print: "Afdrukken / PDF",
    pdf: "Download PDF",
    xlsx: "Download Excel",
    demo: "Demodossier — gesimuleerde bedrijfsdata en proeftekst. Niet gebruiken voor een echt investeringsbesluit.",
    dossier: "Investeringscomité-dossier",
    generated: "Opgesteld op",
    score: "Acquisition Fit Score",
    verdict: "Oordeel",
    exec: "Samenvatting",
    thesis: "Investeringsthese",
    finComment: "Financiële duiding",
    breakdown: "Score-opbouw",
    finTable: "Financiële analyse",
    finNote: "Bedragen in euro. N.v.t. = niet beschikbaar in het neergelegde schema.",
    flags: "Rode vlaggen",
    noFlags: "Geen rode vlaggen vastgesteld op basis van de beschikbare cijfers.",
    checklist: "Due-diligence-checklist",
    questions: "Due-diligence-vragen",
    critique: "Red-team-kritiek",
    valuation: "Waarderingspunten",
    company: "Onderneming",
    management: "Bestuur en vertegenwoordiging",
    gazette: "Recente Belgische Staatsblad-publicaties",
    sources: "Bronnen",
    disclaimer: "Disclaimer",
    order: "Ordernummer",
    downloads: "Rapportbestanden",
    pendingTitle: "Dit dossier is nog niet gestart",
    pendingText: "Deze aanvraag is nog niet verwerkt. Probeer het opnieuw vanaf de startpagina.",
    generatingTitle: "Je dossier wordt opgesteld",
    generatingText: "We halen de cijfers op, berekenen de score, schrijven de analyse en maken de PDF en Excel aan. Dit duurt meestal enkele seconden tot een minuut.",
    generatingStep1: "Openbare cijfers ophalen",
    generatingStep2: "Score en rode vlaggen berekenen",
    generatingStep3: "Analyse schrijven en toetsen aan de cijfers",
    generatingStep4: "PDF en Excel aanmaken",
    failedTitle: "Het dossier kon niet worden aangemaakt",
    failedText: "Er ging technisch iets mis bij het opstellen van je rapport. Probeer het opnieuw vanaf de startpagina.",
    notFoundTitle: "Rapport niet gevonden",
    notFoundText: "Deze link is ongeldig of het rapport bestaat niet (meer).",
    homeCta: "Naar de startpagina",
    year: "Boekjaar",
    field: "Kenmerk",
    financials: "Cijfers",
    label_turnover: "Omzet",
    label_gross: "Brutomarge",
    label_ebitda: "EBITDA-proxy",
    label_operating: "Operationeel resultaat",
    label_net: "Nettoresultaat",
    label_equity: "Eigen vermogen",
    label_assets: "Totaal activa",
    label_cash: "Liquide middelen",
    label_netdebt: "Nettoschuld (proxy)",
    label_solvency: "Solvabiliteit",
    label_current: "Current ratio",
    label_netmargin: "Nettomarge",
    label_roe: "ROE",
    label_turnover_growth: "Omzetgroei j-o-j",
    label_net_growth: "Winstgroei j-o-j",
    label_employees: "Personeel (VTE)",
    label_filing: "Neerlegging",
    label_model: "Schema",
    label_late: "Laat neergelegd",
    yes: "Ja",
    no: "Nee",
    latest: "Laatste boekjaar",
    allYears: "Alle beschikbare boekjaren",
    points: "punten",
    of: "van",
    role: "Functie",
    since: "Sinds",
    noMgmt: "Geen bestuursgegevens beschikbaar.",
    noGazette: "Geen recente publicaties gevonden.",
    analysisBy: "Analytische samenvatting",
    tier: "tier",
    model: "model",
    mockAnalysis: "Analytische samenvatting: gesimuleerde proeftekst (mock-modus, geen echt model gebruikt).",
    deterministicAnalysis: "Analytische samenvatting: opgesteld volgens vaste regels rechtstreeks uit de cijfers (geen AI-model gebruikt).",
    mockLabel: "Demo",
    readOnly: "Dit dossier is persoonlijk en enkel bereikbaar via deze beveiligde link. Bewaar de link zorgvuldig.",
    number: "Ondernemingsnummer",
    legalForm: "Rechtsvorm",
    status: "Status",
    founded: "Opgericht",
    yearsActive: "Jaren actief",
    municipality: "Gemeente",
    region: "Regio",
    size: "Grootte",
    source: "Bron",
    website: "Website",
    yearModel: "Boekjaar / schema",
    printShort: "Afdrukken",
    loading: "Dossier laden…",
    sourceNote: "Alle cijfers zijn afkomstig uit openbare Belgische bronnen. Historie kan onvolledig zijn; verifieer altijd in due diligence.",
    financialNote: "De EBITDA-proxy is afgeleid uit operationeel resultaat plus afschrijvingen en is geen officieel EBITDA-cijfer.",
  },
  en: {
    back: "Back to site",
    print: "Print / PDF",
    pdf: "Download PDF",
    xlsx: "Download Excel",
    demo: "Demo dossier — simulated company data and sample prose. Do not use for a real investment decision.",
    dossier: "Investment committee dossier",
    generated: "Generated on",
    score: "Acquisition Fit Score",
    verdict: "Verdict",
    exec: "Executive summary",
    thesis: "Investment thesis",
    finComment: "Financial commentary",
    breakdown: "Score breakdown",
    finTable: "Financial analysis",
    finNote: "Amounts in euro. N/A = not available in the filed schema.",
    flags: "Red flags",
    noFlags: "No red flags detected based on the available figures.",
    checklist: "Due diligence checklist",
    questions: "Due diligence questions",
    critique: "Red-team critique",
    valuation: "Valuation discussion points",
    company: "Company",
    management: "Directors and representation",
    gazette: "Recent Belgian Gazette publications",
    sources: "Sources",
    disclaimer: "Disclaimer",
    order: "Order number",
    downloads: "Report files",
    pendingTitle: "This dossier has not started yet",
    pendingText: "This request has not been processed yet. Try again from the homepage.",
    generatingTitle: "Your dossier is being prepared",
    generatingText: "We retrieve the figures, calculate the score, write the analysis and create the PDF and Excel files. This usually takes seconds to a minute.",
    generatingStep1: "Retrieving public figures",
    generatingStep2: "Calculating score and red flags",
    generatingStep3: "Writing the analysis and grounding it in the figures",
    generatingStep4: "Creating PDF and Excel files",
    failedTitle: "The dossier could not be generated",
    failedText: "Something went wrong technically while preparing your report. Try again from the homepage.",
    notFoundTitle: "Report not found",
    notFoundText: "This link is invalid or the report no longer exists.",
    homeCta: "Go to homepage",
    year: "Financial year",
    field: "Item",
    financials: "Figures",
    label_turnover: "Turnover",
    label_gross: "Gross margin",
    label_ebitda: "EBITDA proxy",
    label_operating: "Operating profit",
    label_net: "Net result",
    label_equity: "Equity",
    label_assets: "Total assets",
    label_cash: "Cash",
    label_netdebt: "Net debt (proxy)",
    label_solvency: "Solvency",
    label_current: "Current ratio",
    label_netmargin: "Net margin",
    label_roe: "ROE",
    label_turnover_growth: "Turnover growth YoY",
    label_net_growth: "Profit growth YoY",
    label_employees: "Employees (FTE)",
    label_filing: "Filed",
    label_model: "Schema",
    label_late: "Late filing",
    yes: "Yes",
    no: "No",
    latest: "Latest financial year",
    allYears: "All available financial years",
    points: "points",
    of: "of",
    role: "Role",
    since: "Since",
    noMgmt: "No director data available.",
    noGazette: "No recent publications found.",
    analysisBy: "Analytical summary",
    tier: "tier",
    model: "model",
    mockAnalysis: "Analytical summary: simulated sample text (mock mode, no real model used).",
    deterministicAnalysis: "Analytical summary: written with fixed rules directly from the figures (no AI model used).",
    mockLabel: "Demo",
    readOnly: "This dossier is personal and accessible only through this secure link. Keep the link safe.",
    number: "Enterprise number",
    legalForm: "Legal form",
    status: "Status",
    founded: "Founded",
    yearsActive: "Years active",
    municipality: "Municipality",
    region: "Region",
    size: "Size",
    source: "Source",
    website: "Website",
    yearModel: "Financial year / schema",
    printShort: "Print",
    loading: "Loading dossier…",
    sourceNote: "All figures come from public Belgian sources. History may be incomplete; always verify in due diligence.",
    financialNote: "The EBITDA proxy is derived from operating profit plus depreciation and is not an official EBITDA figure.",
  },
};

type Copy = Record<keyof (typeof COPY)["nl"], string>;

const NA = "—";

function numOrNa(v: number | null | undefined, fmt: (v: number | null | undefined) => string): string {
  return v === null || v === undefined ? NA : fmt(v);
}

function ReportTable({ years, c, lang }: { years: YearMetrics[]; c: Copy; lang: Lang }) {
  const t = makeT(lang);
  const rows: { label: string; render: (y: YearMetrics) => string }[] = [
    { label: c.label_turnover, render: (y) => numOrNa(y.turnover_eur, (v) => formatEur(v, t)) },
    { label: c.label_gross, render: (y) => numOrNa(y.gross_margin_eur, (v) => formatEur(v, t)) },
    { label: c.label_ebitda, render: (y) => numOrNa(y.ebitda_proxy_eur, (v) => formatEur(v, t)) },
    { label: c.label_operating, render: (y) => numOrNa(y.operating_profit_eur, (v) => formatEur(v, t)) },
    { label: c.label_net, render: (y) => numOrNa(y.net_income_eur, (v) => formatEur(v, t)) },
    { label: c.label_equity, render: (y) => numOrNa(y.equity_eur, (v) => formatEur(v, t)) },
    { label: c.label_assets, render: (y) => numOrNa(y.total_assets_eur, (v) => formatEur(v, t)) },
    { label: c.label_cash, render: (y) => numOrNa(y.cash_eur, (v) => formatEur(v, t)) },
    { label: c.label_netdebt, render: (y) => numOrNa(y.net_debt_proxy_eur, (v) => formatEur(v, t)) },
    { label: c.label_solvency, render: (y) => numOrNa(y.solvency_pct, (v) => formatPct(v, t)) },
    { label: c.label_current, render: (y) => numOrNa(y.current_ratio, (v) => formatNumber(v, t, "×")) },
    { label: c.label_netmargin, render: (y) => numOrNa(y.net_margin_pct, (v) => formatPct(v, t)) },
    { label: c.label_roe, render: (y) => numOrNa(y.roe_pct, (v) => formatPct(v, t)) },
    { label: c.label_turnover_growth, render: (y) => numOrNa(y.turnover_growth_yoy_pct, (v) => formatPct(v, t, true)) },
    { label: c.label_net_growth, render: (y) => numOrNa(y.net_income_growth_yoy_pct, (v) => formatPct(v, t, true)) },
    { label: c.label_employees, render: (y) => numOrNa(y.employees_fte, (v) => formatNumber(v, t)) },
    { label: c.label_filing, render: (y) => (y.filing_date ? formatDate(y.filing_date, t) : NA) },
    { label: c.label_model, render: (y) => (y.filing_model ? MODEL_LABELS[lang][y.filing_model] || y.filing_model : NA) },
    {
      label: c.label_late,
      render: (y) =>
        y.is_late_filing === null || y.is_late_filing === undefined ? NA : y.is_late_filing ? c.yes : c.no,
    },
  ];
  return (
    <div className="rep-table-wrap">
      <table className="rep-table">
        <thead>
          <tr>
            <th>{c.field}</th>
            {years.map((y, i) => (
              <th key={`${y.year}-${i}`} className={i === 0 ? "latest-col" : ""}>
                {y.year ?? NA}
                {i === 0 && <span className="th-sub">{c.latest}</span>}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.label}>
              <td>{r.label}</td>
              {years.map((y, i) => (
                <td key={`${y.year}-${i}`} className={i === 0 ? "latest-col" : ""}>
                  {r.render(y)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function BreakdownCard({ b }: { b: ScoreBreakdown }) {
  const pct = b.max > 0 ? Math.round((b.points / b.max) * 100) : 0;
  return (
    <div className="bd-card">
      <div className="bd-head">
        <strong>{b.label}</strong>
        <span className="bd-points">
          {b.points} / {b.max}
        </span>
      </div>
      <div className="bd-bar" aria-hidden="true">
        <span style={{ width: `${Math.max(0, Math.min(100, pct))}%` }} />
      </div>
      <ul className="bd-items">
        {b.items.map((it) => (
          <li key={it.key}>
            <span className="bd-item-note">{it.note}</span>
            <span className="bd-item-pts">
              {it.points}/{it.max}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function FlagsList({ flags, c, lang }: { flags: RedFlag[]; c: Copy; lang: Lang }) {
  if (!flags.length) {
    return <p className="rep-noflags">{c.noFlags}</p>;
  }
  return (
    <div className="rep-flags">
      {flags.map((f) => (
        <div className={`rep-flag sev-${f.severity}`} key={`${f.code}-${f.title}`}>
          <div className="rep-flag-head">
            <span className="flag-icon"><ShieldAlert size={16} /></span>
            <strong>{f.title}</strong>
            <span className={`sev-chip sev-${f.severity}`}>{SEVERITY_LABELS[lang][f.severity] || f.severity}</span>
            {f.year && <span className="rep-flag-year">{f.year}</span>}
          </div>
          <p>{f.evidence}</p>
        </div>
      ))}
    </div>
  );
}

function sourceLabel(source?: string): string {
  const labels: Record<string, string> = {
    be_public: "KBO/BCE + NBB",
    be_official: "KBO/BCE + NBB",
    api_bce: "KBO/BCE",
    cbeapi: "KBO/BCE",
    mock: "Demo / mock",
  };
  return source ? labels[source] || source : "—";
}

export default function ReportPage({ token, lang, setLang }: Props) {
  const [data, setData] = useState<PublicReportResponse | null>(null);
  const [error, setError] = useState<{ status: number; message: string } | null>(null);
  const [loading, setLoading] = useState(true);
  const [pollTick, setPollTick] = useState(0);
  const syncedLang = useRef(false);
  const poll = useRef({ token: "", count: 0 });
  const t = useMemo(() => makeT(lang), [lang]);

  useEffect(() => {
    let alive = true;
    let timer: number | undefined;
    if (poll.current.token !== token) poll.current = { token, count: 0 };

    const load = async () => {
      try {
        const res = await publicApi.report(token);
        if (!alive) return;
        setData(res);
        setError(null);
        setLoading(false);
        if (res.status === "paid_generating" && poll.current.count < 150) {
          poll.current.count += 1;
          timer = window.setTimeout(() => {
            if (alive) setPollTick((n) => n + 1);
          }, 1600);
        }
      } catch (err) {
        if (!alive) return;
        const status = err instanceof PublicApiError ? err.status : 0;
        setError({
          status,
          message: err instanceof Error ? err.message : "Report could not be loaded.",
        });
        setLoading(false);
      }
    };
    void load();
    return () => {
      alive = false;
      if (timer) window.clearTimeout(timer);
    };
  }, [token, pollTick]);

  useEffect(() => {
    if (data?.lang && !syncedLang.current) {
      syncedLang.current = true;
      if (data.lang !== lang) setLang(data.lang);
    }
  }, [data?.lang, lang, setLang]);

  const report = data?.status === "ready" ? data.report : undefined;
  const rlang: Lang = report?.lang || data?.lang || lang;
  const c: Copy = COPY[rlang];
  const rt = useMemo(() => makeT(rlang), [rlang]);

  let body: ReactNode;

  if (loading) {
    body = (
      <div className="rep-state">
        <Loader2 size={26} className="spin" />
        <p>{c.loading}</p>
      </div>
    );
  } else if (error) {
    body = (
      <div className="rep-state">
        <XCircle size={30} className="rep-state-icon bad" />
        <h1 className="serif">{c.notFoundTitle}</h1>
        <p>{error.status === 404 ? c.notFoundText : error.message}</p>
        <a className="btn btn-primary" href="/" onClick={spaClick("/")}>{c.homeCta}</a>
      </div>
    );
  } else if (data && data.status === "pending_payment") {
    body = (
      <div className="rep-state">
        <Clock size={30} className="rep-state-icon" />
        <h1 className="serif">{c.pendingTitle}</h1>
        <p>{c.pendingText}</p>
        {data.company_name && <p className="rep-state-sub">{data.company_name} · {data.formatted_number}</p>}
        <a className="btn btn-primary" href="/" onClick={spaClick("/")}>{c.homeCta}</a>
      </div>
    );
  } else if (data && data.status === "paid_generating") {
    body = (
      <div className="rep-state rep-generating">
        <Loader2 size={30} className="spin rep-state-icon" />
        <h1 className="serif">{c.generatingTitle}</h1>
        <p>{c.generatingText}</p>
        {data.company_name && (
          <p className="rep-state-sub">
            {data.company_name} · {data.formatted_number}
          </p>
        )}
        <ul className="gen-steps">
          <li className="done">{c.generatingStep1}</li>
          <li className="active">{c.generatingStep2}</li>
          <li>{c.generatingStep3}</li>
          <li>{c.generatingStep4}</li>
        </ul>
      </div>
    );
  } else if (data && data.status === "failed") {
    body = (
      <div className="rep-state">
        <XCircle size={30} className="rep-state-icon bad" />
        <h1 className="serif">{c.failedTitle}</h1>
        <p>{data.message || c.failedText}</p>
        <a className="btn btn-primary" href="/" onClick={spaClick("/")}>{c.homeCta}</a>
      </div>
    );
  } else if (report) {
    const latest = report.metrics.latest;
    const years = report.metrics.yearly || [];
    const bandLabel = BAND_LABELS[rlang][report.score.band] || report.score.band;
    const verdict = report.verdict_label || report.llm.verdict_label;
    const regionLabel = report.company.region ? REGION_LABELS[rlang][report.company.region] || report.company.region : NA;
    const modelLabel = latest.filing_model ? MODEL_LABELS[rlang][latest.filing_model] || latest.filing_model : NA;

    body = (
      <article className="rep-doc">
        <header className="rep-hero">
          <div className="rep-hero-main">
            <div className="overline">
              {c.dossier}
              {report.mock_mode && <span className="demo-tag">{c.mockLabel}</span>}
            </div>
            <h1 className="serif rep-company">{report.company.name}</h1>
            <div className="rep-company-meta">
              <span>{report.company.formatted_number}</span>
              {report.company.legal_form && <span>{report.company.legal_form}</span>}
              {report.company.municipality && <span>{report.company.municipality}</span>}
              {regionLabel !== NA && <span>{regionLabel}</span>}
            </div>
            <div className="rep-hero-facts">
              <div>
                <span className="rep-fact-label">{c.verdict}</span>
                <span className="verdict-chip serif">{verdict}</span>
              </div>
              <div>
                <span className="rep-fact-label">{c.generated}</span>
                <span>{formatDate(report.generated_at || data?.generated_at, rt)}</span>
              </div>
              <div>
                <span className="rep-fact-label">{c.order}</span>
                <span className="mono">{report.order_id}</span>
              </div>
            </div>
          </div>
          <div className={`rep-score band-${report.score.band}`}>
            <div className="score-block score-block-lg">
              <span className="score-num serif">{report.score.total}</span>
              <span className="score-of">/ 100</span>
            </div>
            <span className="rep-score-caption">{c.score}</span>
            <strong className="rep-score-band serif">{bandLabel}</strong>
          </div>
        </header>

        {report.mock_mode && (
          <div className="rep-demo-banner">
            <AlertTriangle size={15} /> {c.demo}
          </div>
        )}

        <div className="rep-layout">
          <div className="rep-main">
            <section className="rep-section">
              <h2 className="serif rep-h2"><span className="rep-hnum">01</span>{c.exec}</h2>
              <p className="rep-lead">{report.llm.executive_summary}</p>
            </section>

            <section className="rep-section">
              <h2 className="serif rep-h2"><span className="rep-hnum">02</span>{c.thesis}</h2>
              <ul className="rep-bullets thesis">
                {report.llm.investment_thesis.map((x, i) => (
                  <li key={i}>{x}</li>
                ))}
              </ul>
            </section>

            <section className="rep-section">
              <h2 className="serif rep-h2"><span className="rep-hnum">03</span>{c.finComment}</h2>
              <p>{report.llm.financial_commentary}</p>
            </section>

            <section className="rep-section">
              <h2 className="serif rep-h2"><span className="rep-hnum">04</span>{c.breakdown}</h2>
              <div className="bd-grid">
                {report.score.breakdown.map((b) => (
                  <BreakdownCard b={b} key={b.key} />
                ))}
              </div>
            </section>

            <section className="rep-section">
              <h2 className="serif rep-h2"><span className="rep-hnum">05</span>{c.finTable}</h2>
              <ReportTable years={years} c={c} lang={rlang} />
              <p className="rep-fineprint">
                {c.finNote} {years.some((y) => y.ebitda_is_proxy) && c.financialNote}
              </p>
            </section>

            <section className="rep-section">
              <h2 className="serif rep-h2">
                <span className="rep-hnum">06</span>{c.flags}
                <span className="rep-count">{report.red_flags.length}</span>
              </h2>
              <FlagsList flags={report.red_flags} c={c} lang={rlang} />
            </section>

            <section className="rep-section">
              <h2 className="serif rep-h2"><span className="rep-hnum">07</span>{c.critique}</h2>
              <blockquote className="rep-critique">{report.llm.red_team_critique}</blockquote>
            </section>

            <section className="rep-section rep-two-col">
              <div>
                <h2 className="serif rep-h2"><span className="rep-hnum">08</span>{c.questions}</h2>
                <ol className="rep-numbered">
                  {report.diligence_questions.map((q, i) => (
                    <li key={i}>{q}</li>
                  ))}
                </ol>
              </div>
              <div>
                <h2 className="serif rep-h2"><span className="rep-hnum">09</span>{c.checklist}</h2>
                <ul className="rep-checks">
                  {report.llm.diligence_checklist.map((q, i) => (
                    <li key={i}>{q}</li>
                  ))}
                </ul>
              </div>
            </section>

            <section className="rep-section">
              <h2 className="serif rep-h2"><span className="rep-hnum">10</span>{c.valuation}</h2>
              <ul className="rep-bullets">
                {report.llm.valuation_discussion_points.map((q, i) => (
                  <li key={i}>{q}</li>
                ))}
              </ul>
            </section>

            <p className="rep-disclaimer">
              <strong>{c.disclaimer}:</strong> {report.disclaimer}
            </p>
          </div>

          <aside className="rep-side">
            <div className="rep-side-card rep-downloads">
              <h3 className="serif">{c.downloads}</h3>
              {data?.downloads && (
                <>
                  <a className="btn btn-primary btn-block" href={data.downloads.pdf} download>
                    <FileText size={15} /> {c.pdf}
                  </a>
                  <a className="btn btn-ghost btn-block" href={data.downloads.xlsx} download>
                    <FileSpreadsheet size={15} /> {c.xlsx}
                  </a>
                </>
              )}
              <button type="button" className="btn btn-ghost btn-block" onClick={() => window.print()}>
                <Printer size={15} /> {c.print}
              </button>
              <p className="rep-side-note">{c.readOnly}</p>
            </div>

            <div className="rep-side-card">
              <h3 className="serif">{c.company}</h3>
              <dl className="rep-facts">
                <div><dt>{c.number}</dt><dd>{report.company.formatted_number}</dd></div>
                {report.company.legal_form && <div><dt>{c.legalForm}</dt><dd>{report.company.legal_form}</dd></div>}
                {report.company.status && <div><dt>{c.status}</dt><dd>{report.company.status}</dd></div>}
                {report.company.start_date && <div><dt>{c.founded}</dt><dd>{formatDate(report.company.start_date, rt)}</dd></div>}
                {report.company.years_active !== null && report.company.years_active !== undefined && (
                  <div><dt>{c.yearsActive}</dt><dd>{formatNumber(report.company.years_active, rt)}</dd></div>
                )}
                {report.company.municipality && <div><dt>{c.municipality}</dt><dd>{report.company.municipality}{report.company.postal_code ? ` (${report.company.postal_code})` : ""}</dd></div>}
                {regionLabel !== NA && <div><dt>{c.region}</dt><dd>{regionLabel}</dd></div>}
                {report.company.company_size_category && <div><dt>{c.size}</dt><dd>{report.company.company_size_category}</dd></div>}
                <div><dt>{c.yearModel}</dt><dd>{latest.year ?? NA} · {modelLabel}</dd></div>
                <div><dt>{c.source}</dt><dd>{sourceLabel(report.data_source)}</dd></div>
                {report.company.website && (
                  <div>
                    <dt>{c.website}</dt>
                    <dd>
                      <a href={report.company.website} target="_blank" rel="noopener noreferrer">{report.company.website}</a>
                    </dd>
                  </div>
                )}
              </dl>
              {report.company.nace_codes && report.company.nace_codes.length > 0 && (
                <div className="rep-nace">
                  {report.company.nace_codes.map((n) => (
                    <span className="nace-chip" key={n.code}>
                      <strong>{n.code}</strong> {n.label || n.description || ""}
                    </span>
                  ))}
                </div>
              )}
            </div>

            {report.company.management_roles && report.company.management_roles.length > 0 && (
              <div className="rep-side-card">
                <h3 className="serif">{c.management}</h3>
                <ul className="rep-people">
                  {report.company.management_roles.map((m, i) => (
                    <li key={i}>
                      <span className="rep-person-name">{String(m.name || NA)}</span>
                      <span className="rep-person-role">{String(m.role || "")}</span>
                      {m.start_date && <span className="rep-person-date">{c.since} {formatDate(String(m.start_date), rt)}</span>}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {report.company.recent_gazette_events && report.company.recent_gazette_events.length > 0 && (
              <div className="rep-side-card">
                <h3 className="serif">{c.gazette}</h3>
                <ul className="rep-gazette">
                  {report.company.recent_gazette_events.map((g, i) => (
                    <li key={i}>
                      <span className="rep-gazette-date">{g.date ? formatDate(String(g.date), rt) : ""}</span>
                      <span>{String(g.description || g.type || JSON.stringify(g))}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            <div className="rep-side-card rep-side-muted">
              <h3 className="serif">{c.sources}</h3>
              <ul className="rep-sources">
                {report.sources.map((s) => (
                  <li key={s}>{s}</li>
                ))}
              </ul>
              <p className="rep-side-note">{c.sourceNote}</p>
              <p className="rep-side-note">
                {report.mock_mode
                  ? c.mockAnalysis
                  : report.llm._writer === "deterministic" || report.llm._model_tier === "deterministic"
                    ? c.deterministicAnalysis
                    : `${c.analysisBy}: ${c.tier} ${report.llm._model_tier || "—"} · ${c.model} ${report.llm._model || "—"}`}
              </p>
            </div>
            <p className="rep-side-disclaimer">{report.disclaimer}</p>
          </aside>
        </div>
      </article>
    );
  } else {
    body = null;
  }

  return (
    <div className="report-page">
      <header className="rep-topbar no-print">
        <div className="rep-topbar-inner">
          <a className="rep-back" href="/" onClick={spaClick("/")}>
            <ChevronLeft size={16} /> Praes
          </a>
          <div className="rep-topbar-actions">
            {report && (
              <>
                {data?.downloads && (
                  <>
                    <a className="rep-topbtn" href={data.downloads.pdf} download title={c.pdf}>
                      <FileText size={15} /> <span>PDF</span>
                    </a>
                    <a className="rep-topbtn" href={data.downloads.xlsx} download title={c.xlsx}>
                      <FileSpreadsheet size={15} /> <span>Excel</span>
                    </a>
                  </>
                )}
                <button type="button" className="rep-topbtn" onClick={() => window.print()} title={c.print}>
                  <Printer size={15} /> <span>{c.printShort}</span>
                </button>
              </>
            )}
            <LangToggle lang={lang} setLang={setLang} t={t} />
          </div>
        </div>
      </header>

      {body}

      <footer className="rep-footer no-print">
        <div className="rep-footer-inner">
          <a href="/" onClick={spaClick("/")}><ArrowLeft size={13} /> {c.back}</a>
          <div className="rep-footer-links">
            <a
              href="https://www.linkedin.com/in/kristofgb/"
              target="_blank"
              rel="noopener noreferrer"
            >
              {t("footer.builtBy")} Kristof Gombosuren
            </a>
            <a href="/legal/privacy" onClick={spaClick("/legal/privacy")}>{t("footer.privacy")}</a>
            <a href="/legal/terms" onClick={spaClick("/legal/terms")}>{t("footer.terms")}</a>
            <a href="/workspace" onClick={spaClick("/workspace")}>{t("footer.workspace")}</a>
          </div>
        </div>
      </footer>
    </div>
  );
}
