<div align="center">
  <img src="docs/social-preview.png" alt="Praes — Acquisition targets, screened for free." width="100%" />
  <h3>Belgian acquisition targets, screened for free.</h3>
  <p>Public KBO/BCE and NBB filings turned into a complete acquisition dossier in seconds.</p>
  <p>
    <a href="https://praes.vercel.app"><b>praes.vercel.app</b></a> &nbsp;·&nbsp;
    Built by <a href="https://www.linkedin.com/in/kristofgb/"><b>Kristof Gombosuren</b></a>
  </p>
  <p>
    <img alt="tests" src="https://img.shields.io/badge/tests-78%20passing-15803d?style=flat-square" />
    <img alt="price" src="https://img.shields.io/badge/price-%E2%82%AC0%20forever-7a1a21?style=flat-square" />
    <img alt="account" src="https://img.shields.io/badge/account-none-0c0e10?style=flat-square" />
    <img alt="data" src="https://img.shields.io/badge/data-KBO%20%C2%B7%20NBB-7a1a21?style=flat-square" />
    <img alt="stack" src="https://img.shields.io/badge/stack-FastAPI%20%C2%B7%20React%20%C2%B7%20Vercel-0c0e10?style=flat-square" />
  </p>
  <p>
    <a href="#what-you-get"><b>What you get</b></a> &nbsp;·&nbsp;
    <a href="#how-it-works"><b>How it works</b></a> &nbsp;·&nbsp;
    <a href="#free-by-design"><b>Free by design</b></a> &nbsp;·&nbsp;
    <a href="#stack"><b>Stack</b></a> &nbsp;·&nbsp;
    <a href="#local-development"><b>Local development</b></a> &nbsp;·&nbsp;
    <a href="DEPLOY.md"><b>Deploy</b></a>
  </p>
</div>

---

**Praes** is a free M&A screening tool for Belgian companies. Enter a KBO/BCE enterprise number and Praes turns public KBO/BCE and NBB filings into a complete investment-committee dossier in seconds — in Dutch or English, without an account, payment, email address or paid AI.

Live: **https://praes.vercel.app**

## Screenshots

| Home | Sector Intelligence |
| --- | --- |
| <img src="docs/screenshots/home.png" alt="Praes home — screening hero" /> | <img src="docs/screenshots/radar.png" alt="Praes weekly sector screening results" /> |

| Report dossier | Why it is free |
| --- | --- |
| <img src="docs/screenshots/report.png" alt="Praes IC dossier" /> | <img src="docs/screenshots/why-free.png" alt="Praes — why it is free" /> |

<p align="center">
  <img src="docs/screenshots/mobile.png" alt="Praes on mobile" width="320" />
</p>

## What you get

- **Full IC dossier from one KBO number** — no preview tier, no unlock modal, no paywall.
- **Acquisition Fit Score /100** with a transparent breakdown across financial quality, balance sheet, stability, filing discipline and succession signals.
- **Three financial years** analysed from filed annual accounts, including ratios, growth, margins, solvency and liquidity.
- **Red flags with evidence** — equity erosion, profit decline, liquidity crunch, late filings, governance turnover and more, each tied to a source year.
- **IC one-pager, investment thesis, red-team critique, due-diligence questions and valuation points.**
- **PDF and Excel export** (5 tabs) from a private permalink; print stylesheet included.
- **Weekly Sector Screening** — pick sectors, region and optional financial filters, receive new candidates only, with an Excel export and a permalink that stays up to date.
- **Dutch and English**, responsive from 320px phones to ultrawide monitors, and readable on every screen in between.

## How it works

1. **Validate** — the enterprise number is checked client-side and server-side with the Belgian mod-97 rule.
2. **Fetch public data** — KBO/BCE identity, NACE codes, management roles, gazette events and up to three years of NBB annual accounts are retrieved from public sources and cached.
3. **Compute in Python** — ratios, the Acquisition Fit Score and red flags are deterministic calculations in `backend/scoring.py`; no number is invented and missing data stays `null` / “N.v.t.”.
4. **Compose the dossier** — the report writer assembles the narrative, tables, PDF and Excel. In production `PUBLIC_REPORT_WRITER=deterministic`, so generation needs no model key and costs nothing.
5. **Screen a sector** — the weekly radar scans seeded Belgian companies by NACE code and region, filters duplicates, writes an Excel workbook and refreshes through `/api/cron/radar` (Vercel cron).

## Free by design

- **€0, no account, no payment, no credit card, no email.** No Stripe, no subscriptions, no tracking cookies.
- **No paid AI dependency.** The public product uses deterministic scoring and the deterministic report writer. The repository also keeps experimental agent modules (multi-agent orchestration, RAG, structured outputs, evals, append-only audit trail) for research and tests, but they are not linked in the public UI and no paid model is required.
- **Only public data** from KBO/BCE (FOD Economie) and annual accounts filed with the National Bank of Belgium.
- **Rate-limited and private by default** — Hashed-IP daily limits for dossiers and radar screenings; report permalinks use unguessable tokens.
- **Legal pages included** — `/legal/privacy` and `/legal/terms`.

## Routes

| Route | Purpose |
| --- | --- |
| `/` | Free screening: enter a KBO/BCE number and generate the full dossier |
| `/radar` | Weekly Sector Screening form and permalink results (`/radar?t=…`) |
| `/report/{token}` | Private dossier page with PDF / Excel downloads and print view |
| `/werkwijze` | Method, deliverables and stack |
| `/waarom-gratis` | Why Praes is free — maker and technical background |
| `/toegang` | What you get and FAQ |
| `/legal/privacy`, `/legal/terms` | Privacy policy and terms of service |
| `/workspace` | Legacy URL — redirects to `/` |

### Public API

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/api/public/config` | Public configuration, sectors, regions, legal details |
| `POST` | `/api/public/report` | Create a free full dossier from an enterprise number |
| `GET` | `/api/public/reports/{token}` | Fetch the dossier JSON |
| `GET` | `/api/public/reports/{token}/pdf` · `/xlsx` | Download PDF / Excel |
| `POST` | `/api/public/radar` | Start a free weekly sector screening |
| `GET` | `/api/public/radar/{token}` | Fetch the latest screening results |
| `GET` | `/api/public/radar/exports/{token}` | Download the screening workbook |
| `GET` | `/api/cron/radar` | Vercel cron refresh (daily schedule in `vercel.json`) |

`/health` and FastAPI `/docs` are available for operations.

## Stack

| Layer | Choice |
| --- | --- |
| Frontend | React 18, TypeScript, Vite, hand-written CSS; Inter typeface; no UI or chart libraries |
| Brand | Warm paper `#f2efe8`, ink `#0c0e10`, claret `#7a1a21`, claret panel gradient, cream `#f4efe4` |
| Backend | Python 3.11+, FastAPI, SQLite, deterministic scoring and report composer, ReportLab/openpyxl |
| Hosting | Vercel serverless Python function serving `frontend/dist` + API; private Vercel Blob store for state and generated files |
| Radar | Vercel cron → `/api/cron/radar`, seeded KBO/NBB candidates, Excel export |
| Quality | 78 pytest checks, TypeScript strict check, production build, responsive audit from 320px to 2560px |

## Project layout

```text
api/index.py                 # Vercel serverless entry point
vercel.json                  # Rewrites, function config, cron
backend/
  main.py                    # FastAPI app: public routes, report/radar, legacy modules, SPA fallback
  config.py                  # Environment, sector presets, regions, limits
  db.py                      # SQLite schema, caching, rate limits, audit log
  kbo_adapter.py             # Public KBO/BCE + NBB providers (be_public, be_official, mock, custom_http)
  scoring.py                 # Deterministic metrics, Acquisition Fit Score, red flags, grounding checks
  reports.py                 # Report payload, PDF (ReportLab) and Excel (openpyxl) generation
  billing.py                 # Free report/radar fulfilment; legacy checkout helpers
  radar.py                   # Weekly screening, dedupe, Excel export, optional digest email
  mailer.py                  # Optional email provider (mock by default)
  blob_sync.py               # Vercel Blob state mirroring
  run.py                     # One-command local launcher
  agents.py · orchestrator.py · model_router.py · tools.py · seed.py
                             # Experimental agent/RAG pipeline retained for tests and research
  tests/                     # 78 pytest checks
frontend/
  src/
    main.tsx                 # SPA router, canonical URLs, language
    HomePage.tsx             # Screening hero + overview + maker strip
    ReportPage.tsx           # Dossier view, downloads, print layout
    RadarPage.tsx · RadarForm.tsx
    HowItWorksPage.tsx · WhyFreePage.tsx · AccessPage.tsx · LegalPage.tsx
    SiteChrome.tsx · Brand.tsx · ReportCheckoutModal.tsx
    i18n.ts · legalContent.ts · publicApi.ts · publicTypes.ts
    styles.css · public.css · fonts.css
  public/                    # Fonts, photos, brand images, favicon, robots, sitemap
  dist/                      # Prebuilt UI served by the backend (committed)
docs/
  brand/                     # Cover artwork, social preview, LinkedIn project image, logos
  screenshots/               # Current site screenshots used in this README
DEPLOY.md · PRESENTATION.md · README.md
```

## Local development

Requires **Python 3.11+**; Node.js only when rebuilding the frontend.

```bash
# One command: creates .venv, installs backend deps, serves UI + API on http://127.0.0.1:8000
./start.sh
```

`start.sh` / `start.command` / `start.bat` use `.env.example` on first run. The defaults run in deterministic mock mode — zero API keys, zero network calls.

```bash
# Backend API with reload
cd backend && .venv/bin/python -m uvicorn main:app --reload --port 8000

# Frontend with hot reload (Vite on http://127.0.0.1:5173, proxies /api to :8000)
cd frontend && npm install && npm run dev

# Production UI build (committed dist/)
cd frontend && npm run build
```

Key environment variables for production: `APP_ENV=production`, `MOCK_MODE=false`, `PUBLIC_DATA_MODE=live`, `KBO_PROVIDER=be_public`, `PUBLIC_REPORT_WRITER=deterministic`. Full reference in [`.env.example`](.env.example) and [DEPLOY.md](DEPLOY.md).

## Verify

```bash
cd backend && .venv/bin/python -m pytest tests -q        # 78 passed
cd frontend && npx tsc --noEmit && npm run build        # type check + production build
```

Live checks cover: dossier creation, PDF/Excel downloads (valid PDF and XLSX), weekly screening with live public data (10 matches, €0, zero errors), all routes returning 200, and responsive overflow checks at 320, 360, 390, 430, 768, 820, 1024, 1280, 1440, 1920 and 2560 px.

## Notes

- **Live provider** — production uses `KBO_PROVIDER=be_public`, which reads the free official KBO/BCE page and NBB consultation; no key or subscription is needed.
- **Score recency** — the Acquisition Fit Score includes a filing-recency component (a current-year filing scores higher than a two-year-old one), so scores can shift slightly as the calendar year rolls over.
- **No paid services** — Stripe, email providers and model endpoints are optional legacy settings and are not required for any public feature.
- **Maker** — Praes is built by [Kristof Gombosuren](https://www.linkedin.com/in/kristofgb/). Questions or feedback are welcome on LinkedIn.

<div align="center">
  <sub>Praes · M&amp;A Screening · Belgium · free forever</sub>
</div>
