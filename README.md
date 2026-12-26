<div align="center">
  <img src="docs/social-preview.png" alt="PE Deal OS — from first look to portfolio ops" width="100%" />
  <h3>One system, six layers — a private equity deal OS for Belgian SMEs.</h3>
  <p>
    <img alt="tests" src="https://img.shields.io/badge/tests-26%20passing-15803d?style=flat-square" />
    <img alt="REST endpoints" src="https://img.shields.io/badge/REST%20endpoints-20-2563eb?style=flat-square" />
    <img alt="SQLite tables" src="https://img.shields.io/badge/SQLite%20tables-9-0f172a?style=flat-square" />
    <img alt="privacy rule" src="https://img.shields.io/badge/confidential-never%20cheap-4f46e5?style=flat-square" />
    <img alt="mock mode" src="https://img.shields.io/badge/mock%20mode-zero%20keys%20needed-b45309?style=flat-square" />
  </p>
  <p>
    <a href="#quick-start"><b>Quick start</b></a> &nbsp;·&nbsp;
    <a href="#screenshots"><b>Screenshots</b></a> &nbsp;·&nbsp;
    <a href="#the-six-layers"><b>Architecture</b></a> &nbsp;·&nbsp;
    <a href="#verify"><b>Verify</b></a> &nbsp;·&nbsp;
    <a href="PRESENTATION.md"><b>Demo script</b></a>
  </p>
</div>

A working MVP of a private equity operating system for Belgian SMEs, in a single folder.
Four agents cover the deal lifecycle — sourcing, due diligence, IC memo + red-team, portfolio KPI checks — behind a 3-tier model router that **never sends confidential data to the cheap tier**. Every side-effecting action waits for a human approval, and every AI call lands in an append-only audit log.

Runs locally in one command with **zero API keys**: SQLite, local document store, deterministic mock data.

## Screenshots

| Dashboard | Deal drawer |
|:---:|:---:|
| [![Dashboard](docs/screenshots/dashboard.png)](docs/screenshots/dashboard.png) | [![Deal drawer](docs/screenshots/deal-drawer.png)](docs/screenshots/deal-drawer.png) |
| *Pipeline, KPI cards, searchable deals* | *DD findings with citations, IC memo, red-team critique* |
| **Grounded chat** | **Approval inbox** |
| [![Chat](docs/screenshots/chat.png)](docs/screenshots/chat.png) | [![Approvals](docs/screenshots/approvals.png)](docs/screenshots/approvals.png) |
| *Data-room answers with `[file#chunk]` citations and the EU-tier badge* | *Outreach and follow-up emails wait for a human decision* |
| **Approved once, logged forever** | **Agent runs + audit trail** |
| [![Approved action](docs/screenshots/approval-approved.png)](docs/screenshots/approval-approved.png) | [![Ops and audit](docs/screenshots/ops-audit.png)](docs/screenshots/ops-audit.png) |
| *The result is persisted on the approval; nothing runs twice* | *Orchestrator runs, model tier per call, read-only audit log* |

<sub>All screenshots are the real app, seeded with fictional data, in mock mode. More: [portfolio KPIs](docs/screenshots/ops-kpis.png).</sub>

## The six layers

| Layer | What it does |
|:---:|---|
| **L1 · UI** | Executive light-mode interface: Dashboard + slide-over deal drawer, Chat, Approvals, Ops & Audit. Pure CSS — no chart or UI libraries. |
| **L2 · Orchestrator** | Agent harness: retries (max 3, 1 s / 2 s backoff), idempotent replay of successful runs, 25-step / 120 s limits, background scheduler. |
| **L3 · Agents** | Sourcing (public → cheap), DD (confidential → EU), IC + adversarial red-team (EU; frontier only after sign-off), Ops KPI checks (EU). |
| **L4 · Tools** | KBO, NBB, Gazette, Web (SSRF-guarded), Mail, Drive, Excel export, Accounting, CRM. Side effects only queue approvals. |
| **L5 · Data** | SQLite `pe_os.db` with 9 tables, hashed document store in `backend/data/docs/`, append-only audit log. |
| **L6 · Model router** | `cheap` / `eu` / `frontier` tiers with a hard privacy rule and a fallback flag; every call is written to the audit log. |

### Three hard rules, enforced in code and covered by tests

- **Privacy** — `confidential` never calls `cheap`. It routes to `eu`; `frontier` is used only when `FRONTIER_EU_APPROVED=true`, otherwise the router falls back to `eu` with `policy_fallback=true`. In Chat, selecting a deal or retrieving any confidential chunk makes the request confidential.
- **Human approval** — `send_mail`, `upload_drive`, `sync_crm_status` and `post_accounting` only create `pending` rows, deduplicated by `idempotency_key`. Only `POST /api/approvals/{id}/decision` with `approve` executes a side effect.
- **Append-only audit** — `GET /api/audit-logs` is the only audit route. No PUT, PATCH or DELETE exists (they return `405`).

## Quick start

Requires **Python 3.11+** and **Node 18+**.

```bash
# macOS / Linux
./start.sh
```

```cmd
:: Windows
start.bat
```

Open **http://127.0.0.1:5173** (the script prints the exact URL). API docs: **http://127.0.0.1:8000/docs**.

`start.sh` creates a local `.env` from `.env.example` on first run, installs dependencies, starts the backend on port 8000 and the frontend on the first free port from 5173. Logs go to `.logs/`. On first start the backend seeds 7 fictional Belgian SMEs (2 in portfolio with 6 months of KPIs and 1 EBITDA alert), 3 confidential data-room files, 2 pending approvals and 2 scheduled jobs.

<details>
<summary><b>Manual start, project layout & configuration</b></summary>

```bash
# backend
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --host 127.0.0.1 --port 8000

# frontend (new terminal)
cd frontend
npm install
npm run dev
```

```text
.env.example
README.md · PRESENTATION.md
start.sh · start.bat
backend/
  db.py               # L5: SQLite schema, document store, append-only audit log
  model_router.py     # L6: cheap / eu / frontier router + privacy guard
  tools.py            # L4: KBO, NBB, Gazette, Web, Mail, Drive, Excel, Accounting, CRM
  agents.py           # L3: Sourcing, DD, IC + red-team, Ops
  orchestrator.py     # L2: harness, retries, idempotency, scheduler
  seed.py · main.py   # idempotent seed data · FastAPI endpoints
  tests/              # 26 pytest checks
frontend/src/         # React 18 + TypeScript + Vite; pure-CSS charts
samples/              # fictional file to try upload + auto-DD
docs/                 # screenshots + social preview banner
```

`.env` is read from the repo root (or `backend/.env`); real environment variables win.

| Variable | Default | Meaning |
|---|---|---|
| `MOCK_MODE` | `true` | Deterministic local answers and tools; no network, no keys |
| `CHEAP_MODEL_*` / `EU_MODEL_*` / `FRONTIER_MODEL_*` | local Ollama URLs | OpenAI-compatible endpoint per tier |
| `FRONTIER_EU_APPROVED` | `false` | Allow frontier tier on confidential data (after legal review) |

</details>

## Verify

```bash
cd backend && python3 -m pytest -q          # 26 passed (206 assertions)
cd ../frontend && npx tsc --noEmit && npm run build
```

| Check | Result |
|---|---|
| Backend tests | **26 passed**, 206 assertions, 3.67 s |
| Type check + production build | clean — 58.6 KB gzip JS + 5.3 KB gzip CSS |
| API routes | 12 GET + 8 POST; audit API is GET-only (PUT/DELETE → 405) |
| Browser walkthrough | 4 tabs + deal drawer: upload → auto-DD → IC → Ops → approve → chat, 0 console errors |
| Local API latency (mock, loopback) | medians 0.60–2.32 ms, p95 ≤ 2.46 ms (n = 30) |
| Lighthouse (local dev) | Accessibility 98 · Best Practices 100 · SEO 60 |

<details>
<summary><b>20 endpoints & 9 tables</b></summary>

```text
GET  /health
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
```

`companies` · `deals` · `contacts` · `portfolio_kpis` · `doc_chunks` · `approval_actions` · `agent_runs` · `scheduled_jobs` · `audit_logs`

</details>

## Demo in one flow

1. **Dashboard** — six KPI cards and the pipeline chart.
2. **Run sourcing scan** — scores the 7 targets on the cheap tier and queues one outreach draft per deal. Re-running never overwrites scores, memos or stages.
3. **Open a deal** — KBO / NBB / Gazette data, contacts, documents, audit trail. Upload `samples/management_accounts_note.txt` with *Auto-run DD after upload*.
4. **Run DD** — QoE findings with `[filename#chunk]` citations on the EU tier.
5. **Run IC + red-team** — memo and adversarial critique side by side.
6. **Run Ops KPI check** — finds the December EBITDA alert (−24%) and queues a mail and a CRM update; re-running adds no duplicates.
7. **Approvals** — approve once; the result is persisted and written to the audit log.
8. **Chat** — grounded answers with citations and a `MODEL TIER` + privacy badge.
9. **Ops & Audit** — KPI table, scheduler, agent runs with Retry, read-only audit log.

A 7-minute script with exact clicks and a Q&A cheat sheet is in **[PRESENTATION.md](PRESENTATION.md)**.

## Honest scope

- **Mock mode by default.** KBO / NBB / Gazette / web tools return synthetic data; mail, Drive, CRM and accounting approvals perform simulated side effects. The router ships with an OpenAI-compatible client for three tiers (default example: local Ollama `llama3.2` / `llama3.1`), but no live LLM or real integration has been run in this repo yet.
- **Document search** is keyword + TF-IDF ranking, not semantic embeddings. PDFs are read with `pypdf`; scanned PDFs are not OCR'd.
- **No auth, no TLS, no payments.** Single-user localhost demo; SQLite and uploaded documents are stored unencrypted. Add authentication and HTTPS before exposing it anywhere.
- **Single-process SQLite** with a background scheduler thread; agents run sequentially. Built for a demo or pilot, not multi-tenant production.
- **Built with AI pair-programming** (Dec 2026), reviewed end-to-end in a real browser.

### Before switching `MOCK_MODE=false`

- [ ] Set real `*_MODEL_BASE_URL` / `*_MODEL_API_KEY` values in `.env`.
- [ ] EU legal review, then set `FRONTIER_EU_APPROVED=true` only if permitted.
- [ ] Replace the mock tool stubs in `backend/tools.py` with real adapters.
- [ ] Add authentication and TLS in front of the API.
- [ ] Re-run `pytest` and `npm run build`.
