<div align="center">
  <img src="docs/social-preview.png" alt="PE Deal OS — One system, six layers" width="100%" />
  <h3>PE Deal OS — the engine behind KMO Overname-Radar and a private PE workspace.</h3>
  <p>
    <img alt="tests" src="https://img.shields.io/badge/tests-50%20passing-15803d?style=flat-square" />
    <img alt="API routes" src="https://img.shields.io/badge/API%20routes-35-2563eb?style=flat-square" />
    <img alt="SQLite tables" src="https://img.shields.io/badge/SQLite%20tables-16-0f172a?style=flat-square" />
    <img alt="privacy rule" src="https://img.shields.io/badge/confidential-never%20cheap-4f46e5?style=flat-square" />
    <img alt="mock mode" src="https://img.shields.io/badge/mock%20mode-zero%20keys%20needed-b45309?style=flat-square" />
  </p>
  <p>
    <a href="#public-product-kmo-overname-radar"><b>Public product</b></a> &nbsp;·&nbsp;
    <a href="#quick-start"><b>Quick start</b></a> &nbsp;·&nbsp;
    <a href="#built-to-be-trusted"><b>Guardrails</b></a> &nbsp;·&nbsp;
    <a href="#verify"><b>Verify</b></a> &nbsp;·&nbsp;
    <a href="DEPLOY.md"><b>Deploy</b></a> &nbsp;·&nbsp;
    <a href="#private-workspace"><b>Workspace</b></a>
  </p>
</div>

One FastAPI process serves two surfaces from the same SQLite database and design system:

1. **KMO Overname-Radar** (`/`) — a public, monetisable product for Belgian SMEs. Free KBO/BCE preview → €29 IC dossier (PDF + Excel) → €49/month weekly sector radar → €299/month custom radar. Dutch and English, Stripe Checkout, Resend/SMTP email.
2. **PE Deal OS workspace** (`/workspace`) — the private PE operating system: sourcing, due diligence, IC memo + red-team, portfolio KPI checks, behind a 3-tier model router that **never sends confidential data to the cheap tier**. Every side-effecting action waits for a human approval.

**One command, Python only, zero API keys.** SQLite, local document store, deterministic mock data, access-code login. The web interface ships prebuilt in `frontend/dist` and is served by the backend.

## Public product: KMO Overname-Radar

| Surface | Route | Access |
|---|---|---|
| Storefront (NL/EN) | `/` | Public — hero KBO lookup, free preview, pricing, custom-radar form |
| Weekly Sector Radar | `/radar` | Public — plan details + subscription checkout |
| IC report | `/report/{token}` | Private link per order — polling while generating, 10-section dossier, PDF/Excel, print view |
| Legal | `/legal/privacy`, `/legal/terms` | Public |
| Private workspace | `/workspace` | `APP_PASSWORD` access code |
| Public API | `/api/public/*` | Public, rate-limited (10 previews per IP hash per day) |

| Plan | Price | What the buyer gets |
|---|---|---|
| Free preview | €0 | Company identity, latest-year headline figures, Acquisition Fit Score (total + band), first red flag. Locked sections are visibly blurred and never sent by the API. |
| IC dossier | €29 one-time | 10-section investment-committee dossier: summary, thesis, financial commentary, score breakdown, 3-year analysis, all red flags, red-team critique, diligence questions + checklist, valuation points, PDF + Excel (5 tabs). |
| Weekly Sector Radar | €49/month | Weekly scan of chosen sectors and region, new candidates only, email digest + Excel export. |
| Maatwerk Radar | €299/month | Inquiry form → lead stored and emailed to `OWNER_NOTIFY_EMAIL`; personal follow-up. |

### How it works

1. **Preview** — enter a KBO/BCE number (mod-97 validated client and server side). The backend fetches the company from the configured provider, computes the score and red flags in deterministic Python (`scoring.py`), and returns only the free slice.
2. **Checkout** — the browser sends the enterprise number, email, language and waiver flag only. The server resolves the Stripe Price ID from `.env`; the client never sends an amount. In mock mode a clearly labelled "Simuleer betaling (mock)" step runs instead.
3. **Generation** — after payment (Stripe webhook or mock-pay) a background job fetches up to 3 financial years, computes metrics and scores, generates grounded prose through the model router (template prose in mock mode, labelled as mock), and writes `report.pdf` + `report.xlsx` to `backend/data/reports/<order_id>/` (or `/data/reports` in Docker).
4. **Delivery** — the report page polls `/api/public/reports/{token}`, then shows the dossier, downloads and print button. The weekly radar runs through the orchestrator job `weekly_sector_radar`, sending each subscriber only companies they have not received before.

### Guardrails specific to the public product

- **Preview never leaks** — `/api/public/preview` contains no breakdown, no older years, no diligence questions and at most one red flag; the other red flags are only counted. Locked blocks in the UI are decorative placeholder lines.
- **Server-side prices** — `STRIPE_PRICE_ID_REPORT` and `STRIPE_PRICE_ID_RADAR_WEEKLY` come from `.env`; request bodies with prices or amounts are ignored/stripped.
- **Mock-pay is hard-blocked** — `POST /api/public/mock-pay/*` returns `403` unless `MOCK_MODE=true` **and** `APP_ENV != production`. Mock public data is refused when `MOCK_MODE=false`, `PUBLIC_DATA_MODE=live` or `APP_ENV=production`.
- **Webhook safety** — Stripe signatures are verified; every event ID is claimed in `webhook_events` so retries are idempotent; failed processing is logged.
- **Errors are errors** — missing provider keys, unknown companies, unconfigured Stripe or a failed generation surface as clear messages; numbers are `null — never 0`, never invented.
- **Privacy** — email addresses are stored only for orders/subscriptions/inquiries; preview rate limiting stores a salted hash of the IP, never the raw address; the report link token is an unguessable URL-safe secret.
- **Mock labelling** — mock reports show a demo banner, mock checkout shows "geen betaling uitgevoerd", and mock-mode prose is labelled as simulated sample text.

### Public data providers

| `KBO_PROVIDER` | Status |
|---|---|
| `mock` | Deterministic fictional fixtures. Allowed only in local/demo mode. |
| `api_bce` | API BCE v2 (`/enterprise/{num}`, `/financial?years=3`, `/roles`, headers `X-API-Key` + `X-API-Secret`). Documented endpoints verified; live credentials not tested in this repo. |
| `cbeapi` | CBEAPI identity + NACE. Financial statements schema is **not** machine-verified, so requesting annual accounts raises a configuration error instead of guessing. |
| `custom_http` | Your own endpoint returning the normalized company contract; see [DEPLOY.md](DEPLOY.md). |

All provider responses are cached in SQLite for 24 hours (`CACHE_TTL_HOURS`) and every figure is computed in Python — the LLM only writes grounded prose, validated and retried before being shown.

## Quick start

Requires **Python 3.11+** only.

```bash
# macOS / Linux (Terminal)
./start.sh
```

**macOS without Terminal:** double-click **`start.command`** in Finder.
Do not double-click `start.sh` — macOS opens `.sh` files in Xcode instead of running them.

```cmd
:: Windows — double-click start.bat (or run it in cmd)
start.bat
```

The script sets up a virtual environment once, starts **one** server on `http://127.0.0.1:8000` (next free port if busy), opens your browser, and prints the **access code**:

```text
  PE DEAL OS  ·  One system, six layers
  ────────────────────────────────────────────────────
  Open         http://127.0.0.1:8000
  Access code  ABC123        (stored in .env; edit APP_PASSWORD to change)
  Mode         mock mode — zero API keys needed
  Stop         Ctrl+C    (keep this window open while you use the app)
  ────────────────────────────────────────────────────
```

- **Storefront:** `http://127.0.0.1:8000/` — no login needed.
- **Private workspace:** `http://127.0.0.1:8000/workspace` — enter the access code once (generated on first run and stored in `.env`; set `APP_PASSWORD=` empty to disable login on localhost only).
- **API docs:** `http://127.0.0.1:8000/docs` (behind the access code; `/api/public/*` is always public).

<details>
<summary><b>What start.sh does, project layout, configuration & dev mode</b></summary>

`start.sh` / `start.command` / `start.bat`: create the virtualenv, install `backend/requirements.txt` (only when it changed), and run `backend/run.py`. `run.py` copies `.env.example` → `.env` on first run, generates the access code, picks a free port, serves the bundled UI + API, and opens the browser. No Node.js is needed to run the app.

```text
.env.example · .gitignore
README.md · DEPLOY.md · PRESENTATION.md
Dockerfile · docker-compose.yml · Caddyfile
start.sh · start.command · start.bat
backend/
  run.py              # one-command launcher (env, access code, port, browser)
  main.py             # FastAPI app: public routes, workspace routes, SPA fallback
  config.py           # env, pricing, sector presets, verdict labels, legal fields
  db.py               # SQLite schema (16 tables), document store, audit log, cache
  kbo_adapter.py      # KBO/BCE providers (mock | api_bce | cbeapi | custom_http)
  scoring.py          # deterministic metrics, Acquisition Fit Score, red flags
  radar.py            # weekly radar subscriptions, matching, digests, Excel export
  reports.py          # IC dossier builder: HTML/Markdown preview, PDF, XLSX
  billing.py          # Stripe Checkout, webhook verification, billing portal
  mailer.py           # email (mock | resend | smtp)
  model_router.py     # cheap / eu / frontier router + privacy guard
  tools.py            # KBO, NBB, Gazette, Web, Mail, Drive, Excel, Accounting, CRM
  agents.py           # Sourcing, DD, IC + red-team, Ops, weekly radar prose
  orchestrator.py     # harness, retries, idempotency, scheduler, weekly_sector_radar
  seed.py             # idempotent demo data for the workspace
  scripts/import_kbo_seed.py  # CSV → kbo_seed_enterprises
  tests/              # 50 pytest checks (test_public_radar.py: 15 new)
frontend/
  dist/               # prebuilt UI (committed) — served by the backend
  src/                # React 18 + TypeScript + Vite; pure CSS, no chart/UI libs
    main.tsx          # path router: /, /radar, /report/*, /legal/*, /workspace
    PublicSite.tsx · PreviewPanel.tsx · ReportCheckoutModal.tsx · RadarPage.tsx
    RadarForm.tsx · ReportPage.tsx · LegalPage.tsx · SiteChrome.tsx
    i18n.ts (NL/EN) · legalContent.ts · publicApi.ts · publicTypes.ts · public.css
samples/              # fictional upload file + radar seed CSV
docs/                 # screenshots, brand banner, LinkedIn thumbnail
```

`.env` is read from the repo root; real environment variables win. Full variable reference: [`.env.example`](.env.example) and [DEPLOY.md](DEPLOY.md).

| Variable | Default | Meaning |
|---|---|---|
| `APP_ENV` | `development` | `production` hard-blocks mock checkout and mock public data |
| `APP_BASE_URL` | `http://127.0.0.1:8000` | Base URL for Stripe redirects and emailed links |
| `MOCK_MODE` | `true` | Deterministic local answers/tools; `false` calls the real model endpoints and billing |
| `PUBLIC_DATA_MODE` | `mock` | `mock` or `live`; `live` forces a real KBO provider |
| `KBO_PROVIDER` | `mock` | `mock` \| `api_bce` \| `cbeapi` \| `custom_http` |
| `KBO_API_KEY` / `KBO_API_SECRET` / `KBO_API_BASE_URL` | empty | Provider credentials and optional base URL |
| `STRIPE_SECRET_KEY` / `STRIPE_WEBHOOK_SECRET` | empty | Stripe API + webhook signing secret |
| `STRIPE_PRICE_ID_REPORT` / `STRIPE_PRICE_ID_RADAR_WEEKLY` | empty | Server-side price IDs (amounts never come from the client) |
| `EMAIL_PROVIDER` | `mock` | `mock` \| `resend` \| `smtp`; `EMAIL_FROM`, `OWNER_NOTIFY_EMAIL` |
| `APP_PASSWORD` | generated | Access code for `/workspace` |
| `COMPANY_LEGAL_NAME` / `COMPANY_VAT` / `COMPANY_ADDRESS` / `SUPPORT_EMAIL` | empty | Shown on legal pages and footer — fill before going live |
| `PRO_KIT_URL` | empty | Optional footer link to a self-hosted Pro source kit |
| `PREVIEW_RATE_LIMIT_PER_IP_PER_DAY` | `10` | Free previews per hashed IP per day |
| `CACHE_TTL_HOURS` | `24` | SQLite cache for provider responses |
| `PDF_ENGINE` | `weasyprint_or_fallback` | Uses WeasyPrint when installed, otherwise built-in ReportLab |
| `FRONTIER_EU_APPROVED` | `false` | Allow frontier tier on confidential data (after legal review) |
| `CORS_ORIGINS` | empty | Extra allowed browser origins (loopback always allowed) |
| `DOMAIN` / `TRUST_PROXY_HEADERS` | — | Docker + Caddy deployment only |

**Development** (hot reload): terminal 1 — `cd backend && .venv/bin/python -m uvicorn main:app --reload --port 8000`; terminal 2 — `cd frontend && npm install && npm run dev` (Vite on `127.0.0.1:5173`, proxies `/api` to the backend). After UI changes run `npm run build` so the bundled UI served on port 8000 is current.

</details>

## Built to be trusted

| Guardrail | What it does |
|---|---|
| **Errors are errors** | A failed model call, provider error or invalid model output fails the run (with retries, then `failed_permanent`) and surfaces the error. Missing public data is `null` and shown as "N.v.t.", never replaced by invented numbers. |
| **Draft only in mock mode** | Approving an email or CRM sync in mock mode records *"Draft only — no email was sent (mock mode)"*. Mock checkout says no payment was taken; mock radar says no email was sent. |
| **No fabricated prices** | Public checkout reads the price IDs from `.env` only; the browser submits no amounts. |
| **Free preview stays free** | The preview API returns one red flag, no score breakdown and no older years; the locked UI blocks are blurred placeholders. |
| **Mock cannot leak into production** | `APP_ENV=production` or `MOCK_MODE=false` disables mock-pay (403) and mock company data (clear config error). |
| **No outreach to portfolio companies** | Sourcing skips outreach for deals already in `portfolio` or `passed`. |
| **No duplicate outreach** | Stable per-company keys plus a per-contact guard: Jan Peeters gets one draft, even after a sourcing re-run. |
| **IC really reads the data room** | The IC agent searches the documents itself, includes the full passages in its prompt and cites them in the memo. |
| **DD reads complete chunks** | No 600-character cut: the whole retrieved passage goes to the model. DD refuses to run when the data room is empty. |
| **Alerts stay live** | Each Ops check re-evaluates every KPI row and persists the alert flag; the dashboard count is computed from the figures, never stale. |
| **Private by default** | Single-user access code (generated on first run), CORS restricted to loopback origins, public and workspace routes separated, no secrets in git. |
| **Human approval + audit** | Mail, Drive, CRM and accounting only queue approvals; `GET /api/audit-logs` is the only audit route. |
| **Webhook idempotency** | Stripe event IDs are recorded in `webhook_events`; duplicate deliveries are acknowledged without side effects. |

## The six layers (private workspace)

| Layer | What it does |
|:---:|---|
| **L1 · UI** | Institutional light interface: Dashboard + slide-over deal drawer, Chat, Approvals, Ops & Audit, access screen. Pure CSS — no chart or UI libraries. |
| **L2 · Orchestrator** | Agent harness: retries (max 3, 1 s / 2 s backoff), idempotent replay of successful runs, 25-step / 120 s limits, background scheduler (workspace jobs + `weekly_sector_radar`). |
| **L3 · Agents** | Sourcing (public → cheap), DD (confidential → EU), IC + adversarial red-team (EU; frontier only after sign-off), Ops KPI checks (EU), weekly radar digests. |
| **L4 · Tools** | KBO, NBB, Gazette, Web (SSRF-guarded), Mail, Drive, Excel export, Accounting, CRM. Side effects only queue approvals. |
| **L5 · Data** | SQLite `pe_os.db` with 16 tables, hashed document store in `backend/data/docs/`, generated reports in `backend/data/reports/`, append-only audit log. |
| **L6 · Model router** | `cheap` / `eu` / `frontier` tiers with a hard privacy rule and a fallback flag; every call, error included, is written to the audit log. |

### Three hard rules, enforced in code and covered by tests

- **Privacy** — `confidential` never calls `cheap`. It routes to `eu`; `frontier` is used only when `FRONTIER_EU_APPROVED=true`, otherwise the router falls back to `eu` with `policy_fallback=true`. In Chat, selecting a deal or retrieving any confidential chunk makes the request confidential.
- **Human approval** — `send_mail`, `upload_drive`, `sync_crm_status` and `post_accounting` only create `pending` rows, deduplicated by `idempotency_key`. Only `POST /api/approvals/{id}/decision` with `approve` executes a side effect.
- **Append-only audit** — `GET /api/audit-logs` is the only audit route. No PUT, PATCH or DELETE exists (they return `404`).

## Verify

```bash
cd backend && .venv/bin/python -m pytest -q          # 50 passed
cd ../frontend && npx tsc --noEmit && npm run build  # type check + production build
```

| Check | Result |
|---|---|
| Backend tests | **50 passed** (35 workspace + 15 public radar), ~3 s |
| Type check + production build | clean — 88 KB gzip JS + 14 KB gzip CSS |
| Routes | 35 API routes (13 public radar + 22 workspace) + `/health`; audit API GET-only |
| Browser walkthrough (desktop 1440 + mobile 390) | NL/EN storefront, sample preview, locked blur, KBO validation, report checkout → mock pay → polling → full dossier, PDF + Excel download (HTTP 200, valid PDF/ZIP), radar modal + `/radar` page, custom inquiry, billing portal, legal pages, workspace login + dashboard, report 404 state; no console errors on normal flows; no horizontal overflow on mobile |
| Seed importer | `import_kbo_seed.py` tested: 7 inserted, 7 updated on re-run, mod-97 validation |

<details>
<summary><b>Routes & tables</b></summary>

```text
GET  /health
GET  /api/auth/status                        POST /api/auth/login
POST /api/auth/logout
GET  /api/dashboard                          GET  /api/stats
GET  /api/deals                              GET  /api/deals/{id}
GET  /api/deals/export.xlsx                  POST /api/deals/{id}/stage
POST /api/documents/upload                   GET  /api/documents/search
POST /api/chat
GET  /api/approvals                          POST /api/approvals/{id}/decision
POST /api/orchestrator/run                   GET  /api/orchestrator/runs
POST /api/orchestrator/runs/{id}/retry
GET  /api/ops/kpis                           GET  /api/ops/scheduled-jobs
POST /api/ops/scheduled-jobs/{id}/toggle     POST /api/ops/scheduled-jobs/{id}/run-now
GET  /api/audit-logs

GET  /api/public/config
POST /api/public/preview
POST /api/public/checkout/report             POST /api/public/checkout/radar
POST /api/public/mock-pay/{order_id}         POST /api/public/mock-pay/radar/{subscription_id}
GET  /api/public/reports/{token}             GET  /api/public/reports/{token}/pdf
GET  /api/public/reports/{token}/xlsx        GET  /api/public/radar/exports/{token}
POST /api/public/inquiries/custom-radar      POST /api/public/billing-portal
POST /api/public/webhooks/stripe
```

`companies` · `deals` · `contacts` · `portfolio_kpis` · `doc_chunks` · `approval_actions` · `agent_runs` · `scheduled_jobs` · `audit_logs` · `report_orders` · `radar_subscriptions` · `preview_rate_limits` · `public_company_cache` · `webhook_events` · `custom_radar_inquiries` · `kbo_seed_enterprises`

</details>

## Private workspace

The workspace at `/workspace` is the original PE Deal OS, unchanged in behaviour and protected by `APP_PASSWORD` when set. Its dashboard also shows live storefront figures (report revenue, paid/ready dossiers, radar MRR, custom-radar leads) from the same database. It uses the same design language as the storefront.

| Dashboard | Deal drawer |
|:---:|:---:|
| [![Dashboard](docs/screenshots/dashboard.png)](docs/screenshots/dashboard.png) | [![Deal drawer](docs/screenshots/deal-drawer.png)](docs/screenshots/deal-drawer.png) |
| *Pipeline, KPI cards, searchable deals* | *DD findings + citations, IC memo grounded in the data room, red-team critique* |
| **Grounded chat** | **Approval inbox** |
| [![Chat](docs/screenshots/chat.png)](docs/screenshots/chat.png) | [![Approvals](docs/screenshots/approvals.png)](docs/screenshots/approvals.png) |
| *Data-room answers with `[file#chunk]` citations and the EU-tier badge* | *Outreach and follow-up emails wait for a human decision* |
| **Draft only in mock mode** | **Agent runs + audit trail** |
| [![Approved action](docs/screenshots/approval-approved.png)](docs/screenshots/approval-approved.png) | [![Ops and audit](docs/screenshots/ops-audit.png)](docs/screenshots/ops-audit.png) |
| *Approved actions say "Draft only — no email sent" until a real provider is connected* | *Orchestrator runs, model tier per call, read-only audit log* |

<sub>Also in `docs/screenshots/`: [sign-in screen](docs/screenshots/login.png) · [deal overview](docs/screenshots/deal-overview.png) · [portfolio KPIs](docs/screenshots/ops-kpis.png) · [error state](docs/screenshots/error-state.png). All screenshots are the real app with fictional data.</sub>

### Demo in one flow

1. **Unlock** — open `/workspace` and enter the access code printed in the terminal.
2. **Dashboard** — six KPI cards and the pipeline chart.
3. **Run sourcing scan** — scores the 7 targets on the cheap tier and queues outreach drafts for the four targets still in screening. Portfolio companies are skipped; Jan Peeters already has a draft, so no duplicate.
4. **Open a deal** — KBO / NBB / Gazette data, contacts, documents, audit trail. Upload `samples/management_accounts_note.txt` with *Auto-run DD after upload*. (Try *Run DD* on a deal without documents: you get a clear error, not fake findings.)
5. **Run DD** — QoE findings with `[filename#chunk]` citations on the EU tier, built from the complete chunks.
6. **Run IC + red-team** — memo (grounded in the data room, with a "Data room consulted" list) and adversarial critique side by side.
7. **Run Ops KPI check** — finds the December EBITDA alert (−24%), updates every KPI flag and queues a mail and a CRM update; re-running adds no duplicates.
8. **Approvals** — approve once. In mock mode the outcome reads *"Draft only — no email was sent"*; the result is persisted and audited.
9. **Chat** — grounded answers with citations and a `MODEL TIER` + privacy badge.
10. **Ops & Audit** — KPI table, scheduler, agent runs with Retry, read-only audit log.

A 7-minute script with exact clicks and a Q&A cheat sheet is in **[PRESENTATION.md](PRESENTATION.md)**.

## Deploy

`Dockerfile`, `docker-compose.yml` and `Caddyfile` are included: one app container behind Caddy (automatic HTTPS), SQLite + reports on a named volume, Stripe webhook and weekly scheduler in the same process. Step-by-step instructions, Stripe setup, CSV seeding, provider contracts and the go-live checklist are in **[DEPLOY.md](DEPLOY.md)**.

## Honest scope

- **Mock mode by default.** Local demo data is fictional and clearly labelled; mock checkout takes no payment and sends no email. Live modes (Stripe, Resend/SMTP, API BCE v2 credentials, live model endpoints) are implemented but **not tested against live accounts in this repo** — verify each with the checklist in [DEPLOY.md](DEPLOY.md).
- **Providers:** `api_bce` field mapping follows the documented API BCE v2 endpoints; `cbeapi` annual-accounts parsing is not verified and raises a configuration error rather than guessing; `custom_http` expects the normalized contract in DEPLOY.md.
- **Reports** are PDF (ReportLab; WeasyPrint used when installed) and Excel with 5 tabs. The score, red flags and metrics are deterministic Python; only the narrative prose comes from the model tier (template prose in mock mode).
- **Document search** in the workspace is keyword + TF-IDF ranking, not semantic embeddings. Scanned PDFs are not OCR'd.
- **Single-process SQLite** with a background scheduler thread; agents run sequentially. Built for a pilot or small production deployment, not multi-tenant scale. SQLite and generated reports are stored unencrypted on disk — use disk encryption and the backup recipe in DEPLOY.md.
- **Legal pages ship with placeholders** (`privacy@yourdomain.be`, `KMO Overname-Radar`, etc.) configured via `COMPANY_LEGAL_NAME`, `COMPANY_VAT`, `COMPANY_ADDRESS` and `SUPPORT_EMAIL`. Have them reviewed before going live; the €29 report asks for an explicit instant-delivery waiver because the digital dossier is delivered immediately.
- **Built with AI pair-programming** (Dec 2026), reviewed end-to-end in a real browser.

### Before going live

- [ ] Fill every legal/contact placeholder in `.env` and review `/legal/privacy` + `/legal/terms`.
- [ ] Set `APP_ENV=production`, `MOCK_MODE=false`, `PUBLIC_DATA_MODE=live`, a strong `APP_PASSWORD`.
- [ ] Configure `KBO_PROVIDER=api_bce` (or `custom_http`) with real credentials and verify one known company end-to-end.
- [ ] Create Stripe prices, set both Price IDs + webhook secret, run the customer portal, do a real test payment + refund.
- [ ] Configure Resend or SMTP and verify the report-ready mail, radar digest and custom-radar lead.
- [ ] Import a real KBO seed CSV and verify one weekly radar digest.
- [ ] Re-run `pytest` and `npm run build`.
