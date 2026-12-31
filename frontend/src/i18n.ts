import type { Lang } from "./publicTypes";

const NL: Record<string, string> = {
  "nav.how": "Werkwijze",
  "nav.why": "Waarom gratis",
  "nav.pricing": "Toegang",
  "nav.radar": "Sector Intelligence",
  "nav.workspace": "Portaal",
  "nav.langLabel": "Taal",

  "hero.eyebrow": "Openbare KBO/BCE- en NBB-cijfers · Volledig gratis",
  "hero.title": "Weet binnen tien seconden of een Belgisch bedrijf een overnamedoelwit is.",
  "hero.lead":
    "Voer een ondernemingsnummer in. Je krijgt meteen een gratis preview met omzet, winst, eigen vermogen, een Acquisition Fit Score en de eerste rode vlag. Het volledige IC-dossier open je gratis, zonder account of betaling.",
  "hero.inputLabel": "Ondernemingsnummer (KBO/BCE)",
  "hero.placeholder": "0403.170.701",
  "hero.cta": "Bekijk gratis preview",
  "hero.loading": "Bezig met ophalen…",
  "hero.samples": "Probeer een voorbeeld",
  "hero.samplesNote": "Voorbeelden uit demo-data",
  "hero.trust1": "Enkel openbare bronnen",
  "hero.trust2": "Elke score onderbouwd",
  "hero.trust3": "Geen account nodig",
  "hero.trust4": "Volledig gratis",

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
  "preview.flagMore": "Nog {n} signaal/signalen in het volledige dossier",
  "preview.lockedEyebrow": "In het volledige dossier",
  "preview.lockedTitle": "Het volledige IC-dossier",
  "preview.lockedText":
    "Acquisition Fit Score met onderbouwing per criterium, drie jaar financiële analyse, alle rode vlaggen, IC one-pager, red-team-kritiek, due-diligence-vragen en PDF- en Excel-export.",
  "preview.unlockCta": "Open het volledige dossier — gratis",
  "preview.freeBadge": "Gratis",
  "preview.moreInfo": "Bekijk wat je krijgt",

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
  "how.step2Title": "Bekijk de gratis preview",
  "how.step2Text": "Je ziet direct de kerncijfers, de Acquisition Fit Score en het eerste vastgestelde signaal. Geen account, geen betaling.",
  "how.step3Title": "Open het dossier of start de screening",
  "how.step3Text": "Open het volledige IC-dossier voor één bedrijf, of laat ons wekelijks nieuwe kandidaten in jouw sector screenen. Alles is gratis.",

  "why.eyebrow": "Waarom gratis",
  "why.title": "Gratis, omdat ik dit wilde bouwen.",
  "why.lead":
    "Praes is een passieproject van Kristof Gombosuren — 100% gratis, zonder account, abonnement of creditcard. Ik bouwde het om me te verdiepen in AI engineering en AI-native software: multi-agent-orchestration, retrieval-augmented generation (RAG), structured outputs en evaluatie op echte Belgische M&A-data.",
  "why.makerRole": "Maker van Praes · AI engineering & product",
  "why.free": "Gratis. Geen addertjes, geen paywall.",
  "why.agent.tag": "Agentic orchestration",
  "why.agent.title": "Multi-agent pipeline",
  "why.agent.text": "Gespecialiseerde agents voor sourcing, screening, red-team en IC-synthese, met expliciete tool-calling, rolafbakening en een deterministische fallback zodat elke run reproduceerbaar blijft.",
  "why.rag.tag": "Retrieval-augmented generation",
  "why.rag.title": "Grounded op openbare bronnen",
  "why.rag.text": "RAG over KBO/BCE-akten en NBB-jaarrekeningen: genormaliseerde feiten met bronjaar en citaties, geen verzonnen cijfers. De datapijplijn is keyless en draait rechtstreeks op publieke registers.",
  "why.structured.tag": "Structured outputs & evals",
  "why.structured.title": "JSON-schema, guardrails, audit trail",
  "why.structured.text": "Elke analyse wordt gevalideerd tegen een vast schema, gescoord door een transparant deterministisch model en gelogd in een audit trail. De LLM schrijft de duiding; cijfers en vlaggen blijven herleidbaar.",
  "why.stack.tag": "AI-native serverless stack",
  "why.stack.title": "FastAPI · Vercel · cron",
  "why.stack.text": "Serverless Python (FastAPI) op Vercel, SQLite met Vercel Blob-state, geplande radar-scans via cron, PDF/XLSX-rendering en een toegangsbeveiligde deal workspace — zonder externe SaaS-afhankelijkheid.",

  "pricing.eyebrow": "Toegang",
  "pricing.title": "Twee manieren. Volledig gratis.",
  "pricing.subtitle": "Geen account, geen betaling, geen creditcard. Kies wat je nodig hebt.",
  "pricing.card1.tag": "Eén bedrijf",
  "pricing.card1.name": "IC-dossier",
  "pricing.card1.desc": "Voor één Belgisch bedrijf, direct bruikbaar in je investeringscomité.",
  "pricing.card1.f1": "Acquisition Fit Score met onderbouwing per criterium",
  "pricing.card1.f2": "Volledige analyse van drie boekjaren",
  "pricing.card1.f3": "Alle rode vlaggen met bewijs en bronjaar",
  "pricing.card1.f4": "IC one-pager, investeringsthese en red-team-kritiek",
  "pricing.card1.f5": "Due-diligence-vragen en checklist",
  "pricing.card1.f6": "PDF en Excel (5 tabbladen) om te downloaden",
  "pricing.card1.cta": "Open IC-dossier",
  "pricing.card2.tag": "Elke week",
  "pricing.card2.name": "Wekelijkse Sector Screening",
  "pricing.card2.desc": "Nieuwe kandidaten in jouw sector en regio, direct op de pagina en optioneel per e-mail.",
  "pricing.card2.f1": "Wekelijkse screening van jouw sector(en) en regio",
  "pricing.card2.f2": "Nieuwe kandidaten met score en rode vlaggen",
  "pricing.card2.f3": "Resultaten op de pagina plus Excel-export",
  "pricing.card2.f4": "Filters op eigen vermogen, winst en leeftijd",
  "pricing.card2.f5": "Al gescande bedrijven worden niet herhaald",
  "pricing.card2.f6": "Geen account nodig",
  "pricing.card2.cta": "Start gratis screening",
  "pricing.card3.name": "Maatwerk Screening",
  "pricing.card3.desc": "Voor PE-funds en family offices met eigen zoekcriteria.",
  "pricing.card3.f1": "Criteria op maat: NACE, regio, omzet, winst, groei, balans",
  "pricing.card3.f2": "Persoonlijke afstemming binnen één werkdag",
  "pricing.card3.f3": "Eigen shortlist en wekelijkse opvolging",
  "pricing.card3.f4": "Rechtstreeks contact met de analist",
  "pricing.customNote": "Maatwerk nodig voor een fund of familieholding?",
  "pricing.customCta": "Bespreek maatwerk",

  "modal.close": "Sluiten",
  "modal.back": "Terug",
  "modal.report.eyebrow": "IC-dossier · Gratis",
  "modal.report.title": "Open het volledige dossier",
  "modal.report.desc": "Vul het ondernemingsnummer in. Het dossier wordt meteen aangemaakt — gratis, zonder account, betaling of e-mailadres.",
  "modal.report.number": "Ondernemingsnummer",
  "modal.report.numberPh": "0403.170.701",
  "modal.report.submit": "Open gratis dossier",
  "modal.report.preparing": "Dossier wordt aangemaakt…",
  "modal.report.secure": "Gratis · geen account · geen betaling",
  "modal.report.vat": "",

  "modal.radar.eyebrow": "Wekelijkse Sector Screening",
  "modal.radar.title": "Laat ons jouw sector screenen",
  "modal.radar.desc": "Kies je sectoren en regio. Je krijgt meteen een eerste shortlist en daarna elke week nieuwe kandidaten. Gratis, zonder account.",
  "modal.radar.company": "Bedrijf of fonds (optioneel)",
  "modal.radar.companyPh": "Bijv. Voorbeeld Capital",
  "modal.radar.sectors": "Sectoren",
  "modal.radar.sectorsHint": "Kies één of meer sectoren.",
  "modal.radar.region": "Regio",
  "modal.radar.minEquity": "Min. eigen vermogen (€)",
  "modal.radar.minNetIncome": "Min. nettoresultaat (€)",
  "modal.radar.minYears": "Min. jaren actief",
  "modal.radar.optional": "optioneel",
  "modal.radar.submit": "Start gratis screening",
  "modal.radar.scanning": "Eerste bedrijven scannen…",
  "modal.radar.scanningNote": "We halen de openbare cijfers op en bouwen je shortlist. Dit duurt enkele seconden.",
  "modal.radar.secure": "Gratis · geen account · geen betaling",
  "modal.radar.again": "Nieuwe screening starten",

  "radar.hero.title": "Elke week nieuwe overnamedoelwitten in jouw sector.",
  "radar.hero.lead":
    "We screenen openbare KBO/BCE- en NBB-gegevens op jouw sectoren en regio. Je krijgt enkel nieuwe kandidaten met Acquisition Fit Score en rode vlaggen — nooit hetzelfde bedrijf twee keer.",
  "radar.info.eyebrow": "Wat je krijgt",
  "radar.info.title": "Een shortlist die zichzelf aanvult.",
  "radar.steps.1": "Kies je sectoren, regio en minimumdrempels.",
  "radar.steps.2": "Wij screenen elke week nieuwe bedrijven in de openbare cijfers.",
  "radar.steps.3": "Je resultaten staan klaar op de pagina, met een Excel-export.",
  "radar.form.title": "Start je screening",
  "radar.form.price": "Gratis",
  "radar.form.priceNote": "geen account · geen betaling",
  "radar.results.eyebrow": "Screeningresultaat",
  "radar.results.title": "Kandidaten in jouw selectie",
  "radar.results.subtitle": "Elke week scannen we een volgende groep bedrijven in de openbare cijfers.",
  "radar.results.emptyTitle": "Nog geen nieuwe kandidaten",
  "radar.results.emptyText": "We hebben de beschikbare bedrijven in deze selectie gescreend. Nieuwe kandidaten verschijnen bij de volgende wekelijkse run.",
  "radar.results.matches": "kandidaten",
  "radar.results.scanned": "bedrijven gescreend",
  "radar.results.updated": "Laatst gescreend",
  "radar.results.next": "Volgende run",
  "radar.results.filters": "Selectie",
  "radar.results.download": "Download Excel",
  "radar.results.newSearch": "Nieuwe screening",
  "radar.results.permalink": "Bewaar deze link: je resultaten blijven hier bereikbaar.",
  "radar.results.loading": "Screening laden…",
  "radar.results.notFound": "Deze screening is niet gevonden. Start een nieuwe screening.",
  "radar.results.colCompany": "Onderneming",
  "radar.results.colScore": "Score",
  "radar.results.colRegion": "Regio",
  "radar.results.colNace": "Sector",
  "radar.results.colYear": "Boekjaar",
  "radar.results.colTurnover": "Omzet",
  "radar.results.colEquity": "Eigen vermogen",
  "radar.results.colFlags": "Rode vlaggen",
  "radar.results.colNumber": "Nummer",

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
  "custom.note": "Gratis. Geen verplichting tot afname.",

  "footer.tagline": "M&A-screening",
  "footer.disclaimer":
    "Analytische briefing op basis van uitsluitend openbare Belgische ondernemings- en jaarrekeninggegevens (KBO/BCE, NBB). Geen juridisch, fiscaal, financieel of beleggingsadvies. Cijfers zijn historisch; verifieer altijd in due diligence.",
  "footer.product": "Product",
  "footer.legal": "Juridisch",
  "footer.privacy": "Privacyverklaring",
  "footer.terms": "Algemene voorwaarden",
  "footer.workspace": "Portaal",
  "footer.why": "Waarom gratis",
  "footer.contact": "Contact",
  "footer.prokit": "Pro Kit voor due diligence",
  "footer.rights": "Alle rechten voorbehouden.",
  "footer.builtBy": "Gratis passieproject door",
  "footer.mock": "Demo-omgeving — gesimuleerde data",

  "portal.title": "Portaal",
  "portal.desc": "",
  "portal.cta": "Openen",
  "portal.sent": "",
  "portal.back": "Terug",

  "foot.copyright": "Praes",
};

const EN: Record<string, string> = {
  "nav.how": "How it works",
  "nav.why": "Why free",
  "nav.pricing": "Access",
  "nav.radar": "Sector Intelligence",
  "nav.workspace": "Workspace",
  "nav.langLabel": "Language",

  "hero.eyebrow": "Public KBO/BCE and NBB filings · Completely free",
  "hero.title": "Know in ten seconds whether a Belgian company is an acquisition target.",
  "hero.lead":
    "Enter an enterprise number. You immediately get a free preview with turnover, profit, equity, an Acquisition Fit Score and the first red flag. Open the full IC dossier for free, with no account or payment.",
  "hero.inputLabel": "Enterprise number (KBO/BCE)",
  "hero.placeholder": "0403.170.701",
  "hero.cta": "Get free preview",
  "hero.loading": "Fetching…",
  "hero.samples": "Try a sample",
  "hero.samplesNote": "Samples from demo data",
  "hero.trust1": "Public sources only",
  "hero.trust2": "Every score substantiated",
  "hero.trust3": "No account needed",
  "hero.trust4": "Completely free",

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
  "preview.flagMore": "{n} more signal(s) in the full dossier",
  "preview.lockedEyebrow": "In the full dossier",
  "preview.lockedTitle": "The full IC dossier",
  "preview.lockedText":
    "Acquisition Fit Score with criterion-by-criterion substantiation, three-year financial analysis, all red flags, IC one-pager, red-team critique, due diligence questions and PDF and Excel export.",
  "preview.unlockCta": "Open the full dossier — free",
  "preview.freeBadge": "Free",
  "preview.moreInfo": "See what you get",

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
  "how.step2Text": "You immediately see headline figures, the Acquisition Fit Score and the first detected signal. No account, no payment.",
  "how.step3Title": "Open the dossier or start screening",
  "how.step3Text": "Open the full IC dossier for one company, or let us screen new candidates in your sector every week. Everything is free.",

  "why.eyebrow": "Why it's free",
  "why.title": "Free, because I wanted to build it.",
  "why.lead":
    "Praes is a passion project by Kristof Gombosuren — 100% free, with no account, subscription or credit card. I built it to go deep on AI engineering and AI-native software: multi-agent orchestration, retrieval-augmented generation (RAG), structured outputs and evaluation on real Belgian M&A data.",
  "why.makerRole": "Maker of Praes · AI engineering & product",
  "why.free": "Free. No strings, no paywall.",
  "why.agent.tag": "Agentic orchestration",
  "why.agent.title": "Multi-agent pipeline",
  "why.agent.text": "Specialised agents for sourcing, screening, red-teaming and IC synthesis, with explicit tool calling, role separation and a deterministic fallback so every run stays reproducible.",
  "why.rag.tag": "Retrieval-augmented generation",
  "why.rag.title": "Grounded in public sources",
  "why.rag.text": "RAG over KBO/BCE filings and NBB annual accounts: normalised facts with source year and citations, no invented numbers. The data pipeline is keyless and runs directly on public registers.",
  "why.structured.tag": "Structured outputs & evals",
  "why.structured.title": "JSON schema, guardrails, audit trail",
  "why.structured.text": "Every analysis is validated against a strict schema, scored by a transparent deterministic model and logged in an audit trail. The LLM writes the narrative; figures and flags remain traceable.",
  "why.stack.tag": "AI-native serverless stack",
  "why.stack.title": "FastAPI · Vercel · cron",
  "why.stack.text": "Serverless Python (FastAPI) on Vercel, SQLite with Vercel Blob state, scheduled radar scans via cron, PDF/XLSX rendering and an access-controlled deal workspace — with no external SaaS dependency.",

  "pricing.eyebrow": "Access",
  "pricing.title": "Two ways in. Completely free.",
  "pricing.subtitle": "No account, no payment, no credit card. Choose what you need.",
  "pricing.card1.tag": "One company",
  "pricing.card1.name": "IC dossier",
  "pricing.card1.desc": "For one Belgian company, ready for your investment committee.",
  "pricing.card1.f1": "Acquisition Fit Score with criterion-by-criterion substantiation",
  "pricing.card1.f2": "Full analysis of three financial years",
  "pricing.card1.f3": "All red flags with evidence and source year",
  "pricing.card1.f4": "IC one-pager, investment thesis and red-team critique",
  "pricing.card1.f5": "Due diligence questions and checklist",
  "pricing.card1.f6": "PDF and Excel (5 tabs) to download",
  "pricing.card1.cta": "Open IC dossier",
  "pricing.card2.tag": "Every week",
  "pricing.card2.name": "Weekly Sector Screening",
  "pricing.card2.desc": "New candidates in your sector and region, right on the page and optionally by email.",
  "pricing.card2.f1": "Weekly screening of your sector(s) and region",
  "pricing.card2.f2": "New candidates with score and red flags",
  "pricing.card2.f3": "Results on the page plus Excel export",
  "pricing.card2.f4": "Filters on equity, profit and age",
  "pricing.card2.f5": "Companies already screened are never repeated",
  "pricing.card2.f6": "No account needed",
  "pricing.card2.cta": "Start free screening",
  "pricing.card3.name": "Custom Screening",
  "pricing.card3.desc": "For PE funds and family offices with their own search criteria.",
  "pricing.card3.f1": "Custom criteria: NACE, region, turnover, profit, growth, balance sheet",
  "pricing.card3.f2": "Personal alignment within one business day",
  "pricing.card3.f3": "Your own shortlist and weekly follow-up",
  "pricing.card3.f4": "Direct contact with the analyst",
  "pricing.customNote": "Need something tailored for a fund or family office?",
  "pricing.customCta": "Discuss custom screening",

  "modal.close": "Close",
  "modal.back": "Back",
  "modal.report.eyebrow": "IC dossier · Free",
  "modal.report.title": "Open the full dossier",
  "modal.report.desc": "Enter the enterprise number. The dossier is generated immediately — free, with no account, payment or email address.",
  "modal.report.number": "Enterprise number",
  "modal.report.numberPh": "0403.170.701",
  "modal.report.submit": "Open free dossier",
  "modal.report.preparing": "Generating dossier…",
  "modal.report.secure": "Free · no account · no payment",
  "modal.report.vat": "",

  "modal.radar.eyebrow": "Weekly Sector Screening",
  "modal.radar.title": "Let us screen your sector",
  "modal.radar.desc": "Pick your sectors and region. You get an immediate first shortlist and new candidates every week after. Free, no account.",
  "modal.radar.company": "Company or fund (optional)",
  "modal.radar.companyPh": "E.g. Example Capital",
  "modal.radar.sectors": "Sectors",
  "modal.radar.sectorsHint": "Pick one or more sectors.",
  "modal.radar.region": "Region",
  "modal.radar.minEquity": "Min. equity (€)",
  "modal.radar.minNetIncome": "Min. net result (€)",
  "modal.radar.minYears": "Min. years active",
  "modal.radar.optional": "optional",
  "modal.radar.submit": "Start free screening",
  "modal.radar.scanning": "Scanning first companies…",
  "modal.radar.scanningNote": "We retrieve the public figures and build your shortlist. This takes a few seconds.",
  "modal.radar.secure": "Free · no account · no payment",
  "modal.radar.again": "Start another screening",

  "radar.hero.title": "New acquisition targets in your sector, every week.",
  "radar.hero.lead":
    "We screen public KBO/BCE and NBB data for your sectors and region. You get only new candidates with an Acquisition Fit Score and red flags — never the same company twice.",
  "radar.info.eyebrow": "What you get",
  "radar.info.title": "A shortlist that fills itself.",
  "radar.steps.1": "Pick your sectors, region and minimum thresholds.",
  "radar.steps.2": "We screen new companies in the public filings every week.",
  "radar.steps.3": "Your results are ready on the page, with an Excel export.",
  "radar.form.title": "Start your screening",
  "radar.form.price": "Free",
  "radar.form.priceNote": "no account · no payment",
  "radar.results.eyebrow": "Screening results",
  "radar.results.title": "Candidates in your selection",
  "radar.results.subtitle": "Every week we scan the next group of companies in the public filings.",
  "radar.results.emptyTitle": "No new candidates yet",
  "radar.results.emptyText": "We screened the available companies in this selection. New candidates appear with the next weekly run.",
  "radar.results.matches": "candidates",
  "radar.results.scanned": "companies screened",
  "radar.results.updated": "Last screened",
  "radar.results.next": "Next run",
  "radar.results.filters": "Selection",
  "radar.results.download": "Download Excel",
  "radar.results.newSearch": "New screening",
  "radar.results.permalink": "Save this link: your results stay available here.",
  "radar.results.loading": "Loading screening…",
  "radar.results.notFound": "This screening was not found. Start a new screening.",
  "radar.results.colCompany": "Company",
  "radar.results.colScore": "Score",
  "radar.results.colRegion": "Region",
  "radar.results.colNace": "Sector",
  "radar.results.colYear": "Financial year",
  "radar.results.colTurnover": "Turnover",
  "radar.results.colEquity": "Equity",
  "radar.results.colFlags": "Red flags",
  "radar.results.colNumber": "Number",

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
  "custom.note": "Free. No obligation.",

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
  "footer.builtBy": "Free passion project by",
  "footer.mock": "Demo environment — simulated data",

  "portal.title": "Workspace",
  "portal.desc": "",
  "portal.cta": "Open",
  "portal.sent": "",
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
