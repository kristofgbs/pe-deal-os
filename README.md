<div align="center">
  <img src="docs/social-preview.png" alt="PE Deal OS — One system, six layers" width="100%" />
  <h3>One system, six layers — a private equity deal OS for Belgian SMEs.</h3>
  <p>
    <img alt="tests" src="https://img.shields.io/badge/tests-35%20passing-15803d?style=flat-square" />
    <img alt="API routes" src="https://img.shields.io/badge/API%20routes-23-2563eb?style=flat-square" />
    <img alt="SQLite tables" src="https://img.shields.io/badge/SQLite%20tables-9-0f172a?style=flat-square" />
    <img alt="privacy rule" src="https://img.shields.io/badge/confidential-never%20cheap-4f46e5?style=flat-square" />
    <img alt="mock mode" src="https://img.shields.io/badge/mock%20mode-zero%20keys%20needed-b45309?style=flat-square" />
  </p>
  <p>
    <a href="#quick-start"><b>Quick start</b></a> &nbsp;·&nbsp;
    <a href="#screenshots"><b>Screenshots</b></a> &nbsp;·&nbsp;
    <a href="#built-to-be-trusted"><b>Guardrails</b></a> &nbsp;·&nbsp;
    <a href="#the-six-layers"><b>Architecture</b></a> &nbsp;·&nbsp;
    <a href="#verify"><b>Verify</b></a> &nbsp;·&nbsp;
    <a href="PRESENTATION.md"><b>Demo script</b></a>
  </p>
</div>

A working MVP of a private equity operating system for Belgian SMEs, in a single folder.
Four agents cover the deal lifecycle — sourcing, due diligence, IC memo + red-team, portfolio KPI checks — behind a 3-tier model router that **never sends confidential data to the cheap tier**. Every side-effecting action waits for a human approval, and every AI call lands in an append-only audit log.

**One command, Python only, zero API keys.** SQLite, local document store, deterministic mock data, access code login. The web interface ships prebuilt in `frontend/dist` and is served by the backend — one process, one URL.

## Screenshots

| Dashboard | Deal drawer |
|:---:|:---:|
| [![Dashboard](docs/screenshots/dashboard.png)](docs/screenshots/dashboard.png) | [![Deal drawer](docs/screenshots/deal-drawer.png)](docs/screenshots/deal-drawer.png) |
| *Pipeline, KPI cards, searchable deals* | *DD findings + citations, IC memo grounded in the data room, red-team critique* |
| **Grounded chat** | **Approval inbox** |
| [![Chat](docs/screenshots/chat.png)](docs/screenshots/chat.png) | [![Approvals](docs/screenshots/approvals.png)](docs/screenshots/approvals.png) |
| *Data-room answers with `[file#chunk]` citations and the EU-tier badge* | *Outreach and follow-up emails wait for a human decision* |
| **Draft only in mock mode** | **Agent runs + audit trail** |
| [![Approved action](docs/screenshots/approval-approved.png)](docs/screenshots/approval-approved.png) | [![Ops and audit](docs/screenshots/ops-audit.png)](docs/screenshots/ops-audit.png) |
| *Approved actions say “Draft only — no email sent” until a real provider is connected* | *Orchestrator runs, model tier per call, read-only audit log* |

<sub>Also in `docs/screenshots/`: [sign-in screen](docs/screenshots/login.png) · [deal overview](docs/screenshots/deal-overview.png) · [portfolio KPIs](docs/screenshots/ops-kpis.png) · [error state](docs/screenshots/error-state.png). All screenshots are the real app with fictional data.</sub>

## Built to be trusted

| Guardrail | What it does |
|---|---|
| **Errors are errors** | A failed model call or invalid model output fails the run (with retries, then `failed_permanent`) and surfaces the error in the UI. It is never replaced by pre-written findings. |
| **Draft only in mock mode** | Approving an email or CRM sync in mock mode records *“Draft only — no email was sent (mock mode)”*. The UI never claims a side effect that did not happen. |
| **No outreach to portfolio companies** | Sourcing skips outreach for deals already in `portfolio` or `passed`. |
| **No duplicate outreach** | Stable per-company keys plus a per-contact guard: Jan Peeters gets one draft, even after a sourcing re-run. |
| **IC really reads the data room** | The IC agent searches the documents itself, includes the full passages in its prompt and cites them in the memo. |
| **DD reads complete chunks** | No 600-character cut: the whole retrieved passage goes to the model. DD refuses to run when the data room is empty. |
| **Alerts stay live** | Each Ops check re-evaluates every KPI row and persists the alert flag; the dashboard count is computed from the figures, never stale. |
| **Private by default** | Single-user access code (generated on first run), CORS restricted to loopback origins, server bound to `127.0.0.1`, no secrets in git. |
| **Human approval + audit** | Mail, Drive, CRM and accounting only queue approvals; the audit API is read-only (GET only). |

## The six layers

| Layer | What it does |
|:---:|---|
| **L1 · UI** | Institutional light interface: Dashboard + slide-over deal drawer, Chat, Approvals, Ops & Audit, access screen. Pure CSS — no chart or UI libraries. |
| **L2 · Orchestrator** | Agent harness: retries (max 3, 1 s / 2 s backoff), idempotent replay of successful runs, 25-step / 120 s limits, background scheduler. |
| **L3 · Agents** | Sourcing (public → cheap), DD (confidential → EU), IC + adversarial red-team (EU; frontier only after sign-off), Ops KPI checks (EU). |
| **L4 · Tools** | KBO, NBB, Gazette, Web (SSRF-guarded), Mail, Drive, Excel export, Accounting, CRM. Side effects only queue approvals. |
| **L5 · Data** | SQLite `pe_os.db` with 9 tables, hashed document store in `backend/data/docs/`, append-only audit log. |
| **L6 · Model router** | `cheap` / `eu` / `frontier` tiers with a hard privacy rule and a fallback flag; every call, error included, is written to the audit log. |

### Three hard rules, enforced in code and covered by tests

- **Privacy** — `confidential` never calls `cheap`. It routes to `eu`; `frontier` is used only when `FRONTIER_EU_APPROVED=true`, otherwise the router falls back to `eu` with `policy_fallback=true`. In Chat, selecting a deal or retrieving any confidential chunk makes the request confidential.
- **Human approval** — `send_mail`, `upload_drive`, `sync_crm_status` and `post_accounting` only create `pending` rows, deduplicated by `idempotency_key`. Only `POST /api/approvals/{id}/decision` with `approve` executes a side effect.
- **Append-only audit** — `GET /api/audit-logs` is the only audit route. No PUT, PATCH or DELETE exists (they return `404`/`405`).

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
  Stop         Ctrl+C
  ────────────────────────────────────────────────────
```

Enter the code once. It is generated on first run and stored in `.env` (set `APP_PASSWORD=` empty to disable login). API docs: **http://127.0.0.1:8000/docs** (also behind the code).

<details>
<summary><b>What start.sh does, project layout, configuration & dev mode</b></summary>

`start.sh` / `start.command` / `start.bat`: create the virtualenv, install `backend/requirements.txt` (only when it changed), and run `backend/run.py`. `run.py` copies `.env.example` → `.env` on first run, generates the access code, picks a free port, serves the bundled UI + API, and opens the browser. No Node.js is needed to run the app.

```text
.env.example
README.md · PRESENTATION.md
start.sh · start.command · start.bat
backend/
  run.py              # one-command launcher (env, access code, port, browser)
  db.py               # L5: SQLite schema, document store, append-only audit log
  model_router.py     # L6: cheap / eu / frontier router + privacy guard
  tools.py            # L4: KBO, NBB, Gazette, Web, Mail, Drive, Excel, Accounting, CRM
  agents.py           # L3: Sourcing, DD, IC + red-team, Ops
  orchestrator.py     # L2: harness, retries, idempotency, scheduler
  seed.py · main.py   # idempotent seed data · FastAPI app (also serves the UI)
  tests/              # 35 pytest checks
frontend/
  dist/               # prebuilt UI (committed) — served by the backend at /
  src/                # React 18 + TypeScript + Vite; pure-CSS charts
samples/              # fictional file to try upload + auto-DD
docs/                 # screenshots, brand banner, LinkedIn thumbnail
```

`.env` is read from the repo root; real environment variables win.

| Variable | Default | Meaning |
|---|---|---|
| `MOCK_MODE` | `true` | Deterministic local answers and tools; no network, no keys. `false` calls the model endpoints below. |
| `APP_PASSWORD` | generated | Single-user access code. Empty = no login (localhost only). |
| `CORS_ORIGINS` | empty | Extra browser origins allowed to call the API. Loopback origins are always allowed. |
| `CHEAP_MODEL_*` / `EU_MODEL_*` / `FRONTIER_MODEL_*` | local Ollama URLs | OpenAI-compatible endpoint per tier |
| `FRONTIER_EU_APPROVED` | `false` | Allow frontier tier on confidential data (after legal review) |

**Development** (hot reload): terminal 1 — `cd backend && .venv/bin/python -m uvicorn main:app --reload --port 8000`; terminal 2 — `cd frontend && npm install && npm run dev` (Vite on `127.0.0.1:5173`, proxies `/api` to the backend). After UI changes run `npm run build` so the bundled UI served on port 8000 is current.

</details>

## Verify

```bash
cd backend && python3 -m pytest -q          # 35 passed (265 assertions)
cd ../frontend && npx tsc --noEmit && npm run build
```

| Check | Result |
|---|---|
| Backend tests | **35 passed**, 265 assertions, 3.82 s |
| Type check + production build | clean — 59.7 KB gzip JS + 6.7 KB gzip CSS |
| Routes | 23 total: 13 GET + 10 POST (22 under `/api` + `/health`); audit API is GET-only |
| Browser walkthrough | sign-in, wrong-code error, 4 tabs + deal drawer, upload → auto-DD → IC (citations) → Ops → approve (draft only) → chat, DD-without-docs error state, 0 console errors |
| Lighthouse (local, bundled UI) | Accessibility **100** · Best Practices **100** · SEO **100** |
| Local API latency (mock, loopback, n = 30) | medians 0.68–2.53 ms, p95 ≤ 4.44 ms |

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
```

`companies` · `deals` · `contacts` · `portfolio_kpis` · `doc_chunks` · `approval_actions` · `agent_runs` · `scheduled_jobs` · `audit_logs`

</details>

## Demo in one flow

1. **Unlock** — enter the access code printed in the terminal.
2. **Dashboard** — six KPI cards and the pipeline chart.
3. **Run sourcing scan** — scores the 7 targets on the cheap tier and queues outreach drafts for the four targets still in screening. Portfolio companies are skipped; Jan Peeters already has a draft, so no duplicate.
4. **Open a deal** — KBO / NBB / Gazette data, contacts, documents, audit trail. Upload `samples/management_accounts_note.txt` with *Auto-run DD after upload*. (Try *Run DD* on a deal without documents: you get a clear error, not fake findings.)
5. **Run DD** — QoE findings with `[filename#chunk]` citations on the EU tier, built from the complete chunks.
6. **Run IC + red-team** — memo (grounded in the data room, with a “Data room consulted” list) and adversarial critique side by side.
7. **Run Ops KPI check** — finds the December EBITDA alert (−24%), updates every KPI flag and queues a mail and a CRM update; re-running adds no duplicates.
8. **Approvals** — approve once. In mock mode the outcome reads *“Draft only — no email was sent”*; the result is persisted and audited.
9. **Chat** — grounded answers with citations and a `MODEL TIER` + privacy badge.
10. **Ops & Audit** — KPI table, scheduler, agent runs with Retry, read-only audit log.

A 7-minute script with exact clicks and a Q&A cheat sheet is in **[PRESENTATION.md](PRESENTATION.md)**.

## Honest scope

- **Mock mode by default.** KBO / NBB / Gazette / web tools return synthetic data; in mock mode the model answers are deterministic templates (labelled *simulated* in the UI) and approved side effects are recorded as *Draft only — not sent*. The router ships with an OpenAI-compatible client for three tiers (example: local Ollama `llama3.2` / `llama3.1`); no live LLM or real integration has been run or tested in this repo yet. Model failures are surfaced as errors.
- **Document search** is keyword + TF-IDF ranking, not semantic embeddings. PDFs are read with `pypdf`; scanned PDFs are not OCR'd.
- **No payments.** Single-user localhost app with an access code; SQLite and uploaded documents are stored unencrypted on your machine. The server binds to `127.0.0.1`; CORS only allows loopback origins. Put HTTPS and proper authentication in front before exposing it anywhere else.
- **Single-process SQLite** with a background scheduler thread; agents run sequentially. Built for a demo or pilot, not multi-tenant production.
- **Built with AI pair-programming** (Dec 2026), reviewed end-to-end in a real browser.

### Before switching `MOCK_MODE=false`

- [ ] In `.env`, set `MOCK_MODE=false` and fill in real `*_MODEL_BASE_URL` / `*_MODEL_API_KEY` values.
- [ ] EU legal review, then set `FRONTIER_EU_APPROVED=true` only if permitted.
- [ ] Replace the mock tool stubs in `backend/tools.py` with real adapters (and make `send_mail` actually send).
- [ ] Add HTTPS / proper authentication before exposing the API beyond localhost.
- [ ] Re-run `pytest` and `npm run build`.
