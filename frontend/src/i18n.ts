import type { Lang } from "./publicTypes";

const NL: Record<string, string> = {
  "nav.how": "Werkwijze",
  "nav.pricing": "Prijzen",
  "nav.radar": "Sector Intelligence",
  "nav.workspace": "Portaal",
  "nav.langLabel": "Taal",

  "hero.eyebrow": "Openbare KBO/BCE- en NBB-cijfers · Geen account nodig",
  "hero.title": "Weet binnen tien seconden of een Belgisch bedrijf een overnamedoelwit is.",
  "hero.lead":
    "Voer een ondernemingsnummer in. Je krijgt meteen een gratis preview met omzet, winst, eigen vermogen, een Acquisition Fit Score en de eerste rode vlag. Het volledige IC-dossier ontgrendel je voor €29.",
  "hero.inputLabel": "Ondernemingsnummer (KBO/BCE)",
  "hero.placeholder": "0403.170.701",
  "hero.cta": "Bekijk gratis preview",
  "hero.loading": "Bezig met ophalen…",
  "hero.samples": "Probeer een voorbeeld",
  "hero.samplesNote": "Voorbeelden uit demo-data",
  "hero.trust1": "Enkel openbare bronnen",
  "hero.trust2": "Elke score onderbouwd",
  "hero.trust3": "Geen account nodig",
  "hero.trust4": "Rapport enkel via beveiligde link",

  "preview.eyebrow": "Gratis preview",
  "preview.score": "Acquisition Fit Score",
  "preview.band.strong": "Sterk profiel",
  "preview.band.moderate": "Gemiddeld profiel",
  "preview.band.weak": "Zwak profiel",
  "preview.newSearch": "Ander bedrijf zoeken",
  "preview.demoNote": "Demodata — gesimuleerde bedrijfsfiche voor demonstratie.",
  "preview.disclaimer": "Analytische briefing op basis van openbare jaarrekeningen. Geen beleggingsadvies.",
  "preview.year": "Boekjaar",
  "preview.turnover": "Omzet",
  "preview.netIncome": "Nettoresultaat",
  "preview.equity": "Eigen vermogen",
  "preview.netMargin": "Nettomarge",
  "preview.employees": "Personeel (VTE)",
  "preview.filingDate": "Neerlegging",
  "preview.filingModel": "Schema",
  "preview.na": "N.v.t.",
  "preview.flagTitle": "Eerste vastgesteld signaal",
  "preview.flagNone": "Geen rode vlaggen vastgesteld op basis van de beschikbare cijfers.",
  "preview.flagMore": "Nog {n} verborgen signaal/signalen in het volledige dossier",
  "preview.lockedEyebrow": "Vergrendeld in de gratis preview",
  "preview.lockedTitle": "Het volledige IC-dossier",
  "preview.lockedText":
    "Acquisition Fit Score met onderbouwing per criterium, drie jaar financiële analyse, alle rode vlaggen, IC one-pager, red-team-kritiek, due-diligence-vragen en PDF- en Excel-export.",
  "preview.unlockCta": "Ontgrendel het dossier — €29",
  "preview.unavailableCta": "Binnenkort beschikbaar",
  "preview.unavailableNote": "Online bestellen is tijdelijk niet beschikbaar. De gratis analyse hierboven werkt wel.",
  "preview.moreInfo": "Bekijk alle prijzen",

  "locked.ic.title": "IC one-pager & investeringsthese",
  "locked.ic.desc": "Samenvatting, these, financiële duiding en waarderingspunten.",
  "locked.redteam.title": "Red-team-kritiek",
  "locked.redteam.desc": "Waar het optimistische verhaal misloopt.",
  "locked.dd.title": "Due-diligence-checklist",
  "locked.dd.desc": "Gerichte vragen en verificatiepunten per signaal.",
  "locked.data.title": "Volledige cijfers & score",
  "locked.data.desc": "Drie boekjaren, score-opbouw, alle rode vlaggen, Excel en PDF.",

  "how.eyebrow": "Werkwijze",
  "how.title": "Drie stappen van nummer tot investeringsbeslissing.",
  "how.step1Title": "Zoek op KBO-nummer",
  "how.step1Text": "Voer het ondernemingsnummer in. Wij halen de openbare fiche en de laatst neergelegde jaarrekening op.",
  "how.step2Title": "Lees de gratis preview",
  "how.step2Text": "Je ziet direct de kerncijfers, de Acquisition Fit Score en het eerste vastgestelde signaal. Geen account, geen creditcard.",
  "how.step3Title": "Ontgrendel het dossier of het abonnement",
  "how.step3Text": "Bestel eenmalig het volledige IC-dossier voor één bedrijf, of laat ons wekelijks nieuwe kandidaten in jouw sector screenen.",

  "pricing.eyebrow": "Prijzen",
  "pricing.title": "Eén dossier, of een doorlopende screening.",
  "pricing.subtitle": "Alle prijzen in euro, exclusief btw. Geen verborgen kosten.",
  "pricing.oneOff": "eenmalig",
  "pricing.perMonth": "per maand",
  "pricing.card1.name": "IC-dossier",
  "pricing.card1.desc": "Voor één Belgisch bedrijf, direct bruikbaar in je investeringscomité.",
  "pricing.card1.f1": "Acquisition Fit Score met onderbouwing per criterium",
  "pricing.card1.f2": "Volledige analyse van drie boekjaren",
  "pricing.card1.f3": "Alle rode vlaggen met bewijs en bronjaar",
  "pricing.card1.f4": "IC one-pager, investeringsthese en red-team-kritiek",
  "pricing.card1.f5": "Due-diligence-vragen en checklist",
  "pricing.card1.f6": "PDF en Excel (5 tabbladen) om te downloaden",
  "pricing.card1.cta": "Bestel IC-dossier",
  "pricing.card2.badge": "Meest gekozen",
  "pricing.card2.name": "Wekelijkse Sector Screening",
  "pricing.card2.desc": "Nieuwe kandidaten in jouw sector en regio, elke week in je inbox.",
  "pricing.card2.f1": "Wekelijkse screening van jouw sector(en) en regio",
  "pricing.card2.f2": "Nieuwe kandidaten met score en rode vlaggen",
  "pricing.card2.f3": "E-maildigest plus Excel-export",
  "pricing.card2.f4": "Filters op eigen vermogen, winst en leeftijd",
  "pricing.card2.f5": "Al rondgestuurde bedrijven worden niet herhaald",
  "pricing.card2.f6": "Maandelijks opzegbaar",
  "pricing.card2.cta": "Start screening",
  "pricing.unavailableCta": "Tijdelijk niet beschikbaar",
  "pricing.unavailableNote": "Online bestellen is tijdelijk niet beschikbaar. De gratis bedrijfsanalyse blijft volledig werken.",
  "pricing.card3.name": "Maatwerk Screening",
  "pricing.card3.desc": "Voor PE-funds en family offices met eigen zoekcriteria.",
  "pricing.card3.f1": "Criteria op maat: NACE, regio, omzet, winst, groei, balans",
  "pricing.card3.f2": "Persoonlijke afstemming binnen één werkdag",
  "pricing.card3.f3": "Eigen shortlist en wekelijkse opvolging",
  "pricing.card3.f4": "Rechtstreeks contact met de analist",
  "pricing.card3.cta": "Bespreek maatwerk",
  "pricing.portal": "Bestaand abonnement beheren",

  "modal.close": "Sluiten",
  "modal.back": "Terug",
  "modal.report.eyebrow": "IC-dossier",
  "modal.report.title": "Ontgrendel het volledige dossier",
  "modal.report.desc": "Vul je e-mailadres in. Na betaling wordt het dossier aangemaakt en kom je op je persoonlijke rapportpagina terecht.",
  "modal.report.email": "E-mailadres",
  "modal.report.emailPh": "jij@voorbeeld.be",
  "modal.report.number": "Ondernemingsnummer",
  "modal.report.numberPh": "0403.170.701",
  "modal.report.waiver":
    "Ik vraag uitdrukkelijk dat het digitale dossier onmiddellijk na betaling wordt aangemaakt en geleverd. Ik begrijp dat ik daardoor het herroepingsrecht verlies zodra de levering is gestart.",
  "modal.report.total": "Totaal vandaag",
  "modal.report.vat": "excl. btw",
  "modal.report.secure": "Beveiligde betaling via Stripe. Je kaartgegevens komen nooit op onze servers.",
  "modal.report.pay": "Betaal €{amount}",
  "modal.report.paying": "Bezig…",
  "modal.report.mockNote": "Testmodus: er wordt geen betaling uitgevoerd.",
  "modal.report.mockPay": "Simuleer betaling (mock)",
  "modal.report.preparing": "Dossier wordt aangemaakt…",

  "modal.radar.eyebrow": "Wekelijkse Sector Screening",
  "modal.radar.title": "Laat ons jouw sector wekelijks screenen",
  "modal.radar.desc": "Kies je sectoren en regio. Elke week krijg je nieuwe kandidaten met score en rode vlaggen in je inbox.",
  "modal.radar.email": "E-mailadres",
  "modal.radar.emailPh": "jij@voorbeeld.be",
  "modal.radar.company": "Bedrijf of fonds (optioneel)",
  "modal.radar.companyPh": "Bijv. Voorbeeld Capital",
  "modal.radar.sectors": "Sectoren",
  "modal.radar.sectorsHint": "Kies één of meer sectoren.",
  "modal.radar.region": "Regio",
  "modal.radar.minEquity": "Min. eigen vermogen (€)",
  "modal.radar.minNetIncome": "Min. nettoresultaat (€)",
  "modal.radar.minYears": "Min. jaren actief",
  "modal.radar.optional": "optioneel",
  "modal.radar.pay": "Start voor €{amount}/maand",
  "modal.radar.mockPay": "Activeer testabonnement (mock)",
  "modal.radar.mockNote": "Testmodus: er wordt geen betaling uitgevoerd.",
  "modal.radar.secure": "Beveiligde betaling via Stripe. Maandelijks opzegbaar.",
  "modal.radar.successTitle": "Je screening is actief",
  "modal.radar.successText":
    "We screenen jouw sectoren wekelijks. Het eerste overzicht wordt binnen enkele ogenblikken aangemaakt en daarna elke week opnieuw.",
  "modal.radar.mockSuccess": "Testabonnement actief — er is niets aangerekend. In mock-modus worden e-mails niet echt verstuurd.",
  "modal.radar.again": "Nieuwe screening starten",

  "custom.eyebrow": "Maatwerk Screening",
  "custom.title": "Jouw zoekcriteria, wekelijks gescand.",
  "custom.desc": "Beschrijf in eigen woorden welke Belgische bedrijven je zoekt. We nemen binnen één werkdag contact op om de screening af te stemmen.",
  "custom.name": "Naam",
  "custom.namePh": "Voor- en achternaam",
  "custom.firm": "Bedrijf of fonds (optioneel)",
  "custom.firmPh": "Bijv. Voorbeeld Capital",
  "custom.email": "E-mailadres",
  "custom.emailPh": "jij@voorbeeld.be",
  "custom.criteria": "Zoekcriteria",
  "custom.criteriaPh": "Bijv. HVAC- en onderhoudsbedrijven in Vlaanderen, omzet boven €5 miljoen, winstgevend, minstens 10 jaar actief.",
  "custom.cta": "Vraag maatwerk aan",
  "custom.sending": "Verzenden…",
  "custom.note": "€299 per maand, exclusief btw. Geen verplichting tot afname.",

  "footer.tagline": "M&A-screening",
  "footer.disclaimer":
    "Analytische briefing op basis van uitsluitend openbare Belgische ondernemings- en jaarrekeninggegevens (KBO/BCE, NBB). Geen juridisch, fiscaal, financieel of beleggingsadvies. Cijfers zijn historisch; verifieer altijd in due diligence.",
  "footer.product": "Product",
  "footer.legal": "Juridisch",
  "footer.privacy": "Privacyverklaring",
  "footer.terms": "Algemene voorwaarden",
  "footer.workspace": "Portaal",
  "footer.contact": "Contact",
  "footer.prokit": "Pro Kit voor due diligence",
  "footer.rights": "Alle rechten voorbehouden.",
  "footer.mock": "Demo-omgeving — gesimuleerde data en betalingen",

  "portal.title": "Abonnement beheren",
  "portal.desc": "Vul het e-mailadres van je abonnement in. We sturen je een beveiligde link om je abonnement of facturatie te beheren.",
  "portal.cta": "Stuur beheerlink",
  "portal.sent": "Als dit e-mailadres aan een abonnement gekoppeld is, ontvang je een beveiligde beheerlink.",
  "portal.back": "Terug",

  "foot.copyright": "Praes",
};

const EN: Record<string, string> = {
  "nav.how": "How it works",
  "nav.pricing": "Pricing",
  "nav.radar": "Sector Intelligence",
  "nav.workspace": "Workspace",
  "nav.langLabel": "Language",

  "hero.eyebrow": "Public KBO/BCE and NBB filings · No account needed",
  "hero.title": "Know in ten seconds whether a Belgian company is an acquisition target.",
  "hero.lead":
    "Enter an enterprise number. You immediately get a free preview with turnover, profit, equity, an Acquisition Fit Score and the first red flag. Unlock the full IC dossier for €29.",
  "hero.inputLabel": "Enterprise number (KBO/BCE)",
  "hero.placeholder": "0403.170.701",
  "hero.cta": "Get free preview",
  "hero.loading": "Fetching…",
  "hero.samples": "Try a sample",
  "hero.samplesNote": "Samples from demo data",
  "hero.trust1": "Public sources only",
  "hero.trust2": "Every score substantiated",
  "hero.trust3": "No account needed",
  "hero.trust4": "Report via secure link only",

  "preview.eyebrow": "Free preview",
  "preview.score": "Acquisition Fit Score",
  "preview.band.strong": "Strong profile",
  "preview.band.moderate": "Moderate profile",
  "preview.band.weak": "Weak profile",
  "preview.newSearch": "Search another company",
  "preview.demoNote": "Demo data — simulated company record for demonstration.",
  "preview.disclaimer": "Analytical briefing based on public annual accounts. Not investment advice.",
  "preview.year": "Financial year",
  "preview.turnover": "Turnover",
  "preview.netIncome": "Net result",
  "preview.equity": "Equity",
  "preview.netMargin": "Net margin",
  "preview.employees": "Employees (FTE)",
  "preview.filingDate": "Filed",
  "preview.filingModel": "Schema",
  "preview.na": "N/A",
  "preview.flagTitle": "First detected signal",
  "preview.flagNone": "No red flags detected based on the available figures.",
  "preview.flagMore": "{n} more hidden signal(s) in the full dossier",
  "preview.lockedEyebrow": "Locked in the free preview",
  "preview.lockedTitle": "The full IC dossier",
  "preview.lockedText":
    "Acquisition Fit Score with criterion-by-criterion substantiation, three-year financial analysis, all red flags, IC one-pager, red-team critique, due diligence questions and PDF and Excel export.",
  "preview.unlockCta": "Unlock the dossier — €29",
  "preview.unavailableCta": "Coming soon",
  "preview.unavailableNote": "Online ordering is temporarily unavailable. The free analysis above still works.",
  "preview.moreInfo": "See all pricing",

  "locked.ic.title": "IC one-pager & investment thesis",
  "locked.ic.desc": "Summary, thesis, financial commentary and valuation points.",
  "locked.redteam.title": "Red-team critique",
  "locked.redteam.desc": "Where the optimistic story breaks down.",
  "locked.dd.title": "Due diligence checklist",
  "locked.dd.desc": "Targeted questions and verification points per signal.",
  "locked.data.title": "Full figures & score",
  "locked.data.desc": "Three financial years, score breakdown, all red flags, Excel and PDF.",

  "how.eyebrow": "How it works",
  "how.title": "Three steps from number to investment decision.",
  "how.step1Title": "Search by KBO number",
  "how.step1Text": "Enter the enterprise number. We retrieve the public record and the latest filed annual accounts.",
  "how.step2Title": "Read the free preview",
  "how.step2Text": "You immediately see headline figures, the Acquisition Fit Score and the first detected signal. No account, no credit card.",
  "how.step3Title": "Unlock the dossier or the subscription",
  "how.step3Text": "Buy the full IC dossier once for a single company, or let us screen new candidates in your sector every week.",

  "pricing.eyebrow": "Pricing",
  "pricing.title": "One dossier, or continuous screening.",
  "pricing.subtitle": "All prices in euro, excluding VAT. No hidden fees.",
  "pricing.oneOff": "one-off",
  "pricing.perMonth": "per month",
  "pricing.card1.name": "IC dossier",
  "pricing.card1.desc": "For one Belgian company, ready for your investment committee.",
  "pricing.card1.f1": "Acquisition Fit Score with criterion-by-criterion substantiation",
  "pricing.card1.f2": "Full analysis of three financial years",
  "pricing.card1.f3": "All red flags with evidence and source year",
  "pricing.card1.f4": "IC one-pager, investment thesis and red-team critique",
  "pricing.card1.f5": "Due diligence questions and checklist",
  "pricing.card1.f6": "PDF and Excel (5 tabs) to download",
  "pricing.card1.cta": "Order IC dossier",
  "pricing.card2.badge": "Most chosen",
  "pricing.card2.name": "Weekly Sector Screening",
  "pricing.card2.desc": "New candidates in your sector and region, in your inbox every week.",
  "pricing.card2.f1": "Weekly screening of your sector(s) and region",
  "pricing.card2.f2": "New candidates with score and red flags",
  "pricing.card2.f3": "Email digest plus Excel export",
  "pricing.card2.f4": "Filters on equity, profit and age",
  "pricing.card2.f5": "Companies already sent are never repeated",
  "pricing.card2.f6": "Cancel monthly",
  "pricing.card2.cta": "Start screening",
  "pricing.unavailableCta": "Temporarily unavailable",
  "pricing.unavailableNote": "Online ordering is temporarily unavailable. The free company analysis remains fully available.",
  "pricing.card3.name": "Custom Screening",
  "pricing.card3.desc": "For PE funds and family offices with their own search criteria.",
  "pricing.card3.f1": "Custom criteria: NACE, region, turnover, profit, growth, balance sheet",
  "pricing.card3.f2": "Personal alignment within one business day",
  "pricing.card3.f3": "Your own shortlist and weekly follow-up",
  "pricing.card3.f4": "Direct contact with the analyst",
  "pricing.card3.cta": "Discuss custom screening",
  "pricing.portal": "Manage an existing subscription",

  "modal.close": "Close",
  "modal.back": "Back",
  "modal.report.eyebrow": "IC dossier",
  "modal.report.title": "Unlock the full dossier",
  "modal.report.desc": "Enter your email address. After payment the dossier is generated and you land on your personal report page.",
  "modal.report.email": "Email address",
  "modal.report.emailPh": "you@example.be",
  "modal.report.number": "Enterprise number",
  "modal.report.numberPh": "0403.170.701",
  "modal.report.waiver":
    "I expressly request that the digital dossier be created and delivered immediately after payment. I understand that I thereby lose the right of withdrawal once delivery has started.",
  "modal.report.total": "Total today",
  "modal.report.vat": "excl. VAT",
  "modal.report.secure": "Secure payment via Stripe. Your card details never touch our servers.",
  "modal.report.pay": "Pay €{amount}",
  "modal.report.paying": "Processing…",
  "modal.report.mockNote": "Test mode: no payment is taken.",
  "modal.report.mockPay": "Simulate payment (mock)",
  "modal.report.preparing": "Generating dossier…",

  "modal.radar.eyebrow": "Weekly Sector Screening",
  "modal.radar.title": "Let us screen your sector every week",
  "modal.radar.desc": "Pick your sectors and region. Every week you receive new candidates with score and red flags in your inbox.",
  "modal.radar.email": "Email address",
  "modal.radar.emailPh": "you@example.be",
  "modal.radar.company": "Company or fund (optional)",
  "modal.radar.companyPh": "E.g. Example Capital",
  "modal.radar.sectors": "Sectors",
  "modal.radar.sectorsHint": "Pick one or more sectors.",
  "modal.radar.region": "Region",
  "modal.radar.minEquity": "Min. equity (€)",
  "modal.radar.minNetIncome": "Min. net result (€)",
  "modal.radar.minYears": "Min. years active",
  "modal.radar.optional": "optional",
  "modal.radar.pay": "Start for €{amount}/month",
  "modal.radar.mockPay": "Activate test subscription (mock)",
  "modal.radar.mockNote": "Test mode: no payment is taken.",
  "modal.radar.secure": "Secure payment via Stripe. Cancel monthly.",
  "modal.radar.successTitle": "Your screening is active",
  "modal.radar.successText":
    "We screen your sectors every week. The first overview is generated within moments and then every week.",
  "modal.radar.mockSuccess": "Test subscription active — nothing was charged. In mock mode emails are not actually sent.",
  "modal.radar.again": "Start another screening",

  "custom.eyebrow": "Custom Screening",
  "custom.title": "Your search criteria, scanned weekly.",
  "custom.desc": "Describe in your own words which Belgian companies you are looking for. We contact you within one business day to align the screening.",
  "custom.name": "Name",
  "custom.namePh": "First and last name",
  "custom.firm": "Company or fund (optional)",
  "custom.firmPh": "E.g. Example Capital",
  "custom.email": "Email address",
  "custom.emailPh": "you@example.be",
  "custom.criteria": "Search criteria",
  "custom.criteriaPh": "E.g. HVAC and maintenance companies in Flanders, turnover above €5 million, profitable, at least 10 years active.",
  "custom.cta": "Request custom screening",
  "custom.sending": "Sending…",
  "custom.note": "€299 per month, excluding VAT. No obligation.",

  "footer.tagline": "Belgian M&A screening",
  "footer.disclaimer":
    "Analytical briefing derived solely from public Belgian corporate and annual account data (KBO/BCE, NBB). Not legal, tax, financial or investment advice. Figures are historical; always verify in due diligence.",
  "footer.product": "Product",
  "footer.legal": "Legal",
  "footer.privacy": "Privacy policy",
  "footer.terms": "Terms of service",
  "footer.workspace": "Workspace",
  "footer.contact": "Contact",
  "footer.prokit": "Pro Kit for due diligence",
  "footer.rights": "All rights reserved.",
  "footer.mock": "Demo environment — simulated data and payments",

  "portal.title": "Manage subscription",
  "portal.desc": "Enter the email address of your subscription. We will send you a secure link to manage your subscription or billing.",
  "portal.cta": "Send management link",
  "portal.sent": "If this email is linked to a subscription, you will receive a secure management link.",
  "portal.back": "Back",

  "foot.copyright": "Praes",
};

const DICTS: Record<Lang, Record<string, string>> = { nl: NL, en: EN };

export function makeT(lang: Lang) {
  return (key: string, vars?: Record<string, string | number>): string => {
    let text = DICTS[lang][key] ?? DICTS.nl[key] ?? key;
    if (vars) {
      for (const [k, v] of Object.entries(vars)) text = text.replace(`{${k}}`, String(v));
    }
    return text;
  };
}

export type TFunc = ReturnType<typeof makeT>;

export const BAND_LABELS: Record<Lang, Record<string, string>> = {
  nl: { strong: "Sterk profiel", moderate: "Gemiddeld profiel", weak: "Zwak profiel" },
  en: { strong: "Strong profile", moderate: "Moderate profile", weak: "Weak profile" },
};

export const SEVERITY_LABELS: Record<Lang, Record<string, string>> = {
  nl: { high: "Hoog", medium: "Gemiddeld", low: "Laag" },
  en: { high: "High", medium: "Medium", low: "Low" },
};

export const REGION_LABELS: Record<Lang, Record<string, string>> = {
  nl: { flanders: "Vlaanderen", brussels: "Brussel", wallonia: "Wallonië", all: "Heel België" },
  en: { flanders: "Flanders", brussels: "Brussels", wallonia: "Wallonia", all: "All of Belgium" },
};

export const MODEL_LABELS: Record<Lang, Record<string, string>> = {
  nl: {
    micro: "Microschema",
    abbreviated: "Verkort schema",
    full: "Volledig schema",
    "micro-abbreviated": "Micro/verkort schema",
  },
  en: {
    micro: "Micro schema",
    abbreviated: "Abbreviated schema",
    full: "Full schema",
    "micro-abbreviated": "Micro/abbreviated schema",
  },
};

export function formatEur(value: number | null | undefined, t: TFunc, opts: { decimals?: boolean } = {}): string {
  if (value === null || value === undefined || Number.isNaN(value)) return t("preview.na");
  const frac = opts.decimals ? 2 : 0;
  try {
    return new Intl.NumberFormat("nl-BE", {
      style: "currency",
      currency: "EUR",
      minimumFractionDigits: frac,
      maximumFractionDigits: frac,
    }).format(value);
  } catch {
    return `€ ${value.toFixed(frac)}`;
  }
}

export function formatNumber(value: number | null | undefined, t: TFunc, suffix = ""): string {
  if (value === null || value === undefined || Number.isNaN(value)) return t("preview.na");
  try {
    return new Intl.NumberFormat("nl-BE", { maximumFractionDigits: 1 }).format(value) + suffix;
  } catch {
    return `${value}${suffix}`;
  }
}

export function formatPct(value: number | null | undefined, t: TFunc, signed = false): string {
  if (value === null || value === undefined || Number.isNaN(value)) return t("preview.na");
  const sign = signed && value > 0 ? "+" : "";
  try {
    return sign + new Intl.NumberFormat("nl-BE", { maximumFractionDigits: 1 }).format(value) + "%";
  } catch {
    return `${sign}${value}%`;
  }
}

export function formatDate(iso: string | null | undefined, t: TFunc): string {
  if (!iso) return t("preview.na");
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso).slice(0, 10);
  try {
    return new Intl.DateTimeFormat("nl-BE", { day: "2-digit", month: "short", year: "numeric" }).format(d);
  } catch {
    return String(iso).slice(0, 10);
  }
}
