# PE Deal OS — One System, Six Layers

A working MVP of a Private Equity operating system for Belgian SMEs, in one folder.
Zero external services by default: SQLite, local document store, `MOCK_MODE=true`, no API keys.

## Quick start

**macOS / Linux**
```bash
./start.sh
```

**Windows**
```cmd
start.bat
```

Then open **http://127.0.0.1:5173**. API docs: **http://127.0.0.1:8000/docs**.

The script creates a local `.env` from `.env.example` on first run (never commit `.env`),
installs dependencies, starts the backend on port 8000 and the frontend on port 5173 (or the
next free port, printed in the terminal). Logs go to `.logs/`.

### Manual start
```bash
# backend
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp ../.env.example ../.env        # optional: defaults already work in mock mode
uvicorn main:app --host 127.0.0.1 --port 8000

# frontend (new terminal)
cd frontend
npm install
npm run dev                        # http://127.0.0.1:5173
```

On first start the backend creates `backend/pe_os.db`, seeds 7 fictional Belgian SMEs
(2 in portfolio with 6 months of KPIs, 1 EBITDA alert in Dec 2025), 3 confidential
data-room files, 2 pending approvals and 2 scheduled jobs.

## Layout

```
.env.example
README.md
PRESENTATION.md
start.sh / start.bat
backend/
  requirements.txt
  db.py               # Layer 5: SQLite schema, document store, append-only audit log
  model_router.py     # Layer 6: cheap / eu / frontier router + hard privacy rule
  tools.py            # Layer 4: KBO, NBB, Gazette, Web, Mail, Drive, Excel, Accounting, CRM
  agents.py           # Layer 3: Sourcing, DD, IC + red-team, Ops
  orchestrator.py     # Layer 2: harness, retries, idempotency, background scheduler
  seed.py             # idempotent Belgian seed data
  main.py             # FastAPI server + all REST endpoints
  tests/test_mvp.py   # 26 pytest checks
samples/
  management_accounts_note.txt   # fictional file to try the upload + auto-DD flow
frontend/
  vite.config.ts      # proxies /api and /health to http://127.0.0.1:8000
  src/
    App.tsx           # header + 4 tabs + slide-over deal drawer
    api.ts, types.ts
    styles.css        # pure CSS (no Tailwind, no chart libraries)
    components/       # DashboardTab, ChatTab, ApprovalTab, OpsAuditTab
```

## Six layers

| Layer | What it does |
|-------|--------------|
| L1 UI | Light executive UI: Dashboard + deal drawer, Chat, Approval inbox, Ops & Audit |
| L2 Orchestrator | Retries (max 3) with backoff, idempotent replay, step/timeout limits, scheduler |
| L3 Agents | Sourcing (public → cheap), DD (confidential → eu), IC + red-team (eu/frontier), Ops (confidential → eu) |
| L4 Tools | KBO / NBB / Gazette / Web (SSRF-guarded) + Mail / Drive / Excel / Accounting / CRM |
| L5 Data | SQLite `pe_os.db` + hashed document store in `backend/data/docs/` + append-only audit log |
| L6 Router | `cheap` / `eu` / `frontier` tiers, every call written to `audit_logs` |

### Hard rules (enforced in code and covered by tests)

- **Privacy**: `confidential` data never calls the `cheap` tier. It uses `eu`; `frontier`
  is only allowed when `FRONTIER_EU_APPROVED=true`, otherwise the router falls back to `eu`
  and flags `policy_fallback=true`. In Chat, selecting a deal or retrieving any confidential
  data-room chunk makes the whole request confidential.
- **Human approval**: `send_mail`, `upload_drive`, `sync_crm_status` and `post_accounting`
  only create `pending` rows (deduplicated by `idempotency_key`). The only place a side
  effect executes is `POST /api/approvals/{id}/decision` with `decision="approve"`, which
  also writes an audit entry.
- **Append-only audit**: `/api/audit-logs` is the only audit route (GET). No PUT, PATCH or
  DELETE endpoints exist.

## Verify

```bash
cd backend
python3 -m pytest -q          # 26 passed

cd ../frontend
npx tsc --noEmit && npm run build   # type check + production build OK
```

Live checks (backend running on 127.0.0.1:8000):

| Endpoint | Result |
|----------|--------|
| `GET /health` | 200 |
| `GET /api/dashboard` | 200 |
| `GET /api/deals` | 200 |
| `GET /api/approvals` | 200 |
| `POST /api/chat` (all deals and single deal) | 200, tier `eu`, privacy `CONFIDENTIAL -> EU` |
| `POST /api/deals/{id}/stage` (JSON or form) | 200 |
| `POST /api/approvals/{id}/decision` | 200 |
| `GET /api/audit-logs` | 200 |
| `GET /api/deals/export.xlsx` | 200, real `.xlsx` (~6 KB) |

## Demo in one flow

1. **Dashboard** — 6 KPI cards and pipeline bar chart.
2. **Run sourcing scan** — re-scores the 7 targets via `cheap` (public data) and queues
   one outreach draft per deal. Re-running never overwrites scores, memos or stages.
3. **Open a deal** — drawer shows KBO/NBB/Gazette data, contacts, documents and audit trail.
   Upload `samples/management_accounts_note.txt` (or any .txt/.csv/.pdf/.xlsx) and tick
   *Auto-run DD after upload* to see indexing + DD findings in one go. Re-uploading the
   same name with new content replaces the old chunks; identical content is a no-op.
4. **Run DD** — QoE findings with `[filename#chunk_idx]` citations on the `eu` tier.
5. **Run IC + red-team** — memo and adversarial critique side by side (with citations kept).
6. **Run Ops KPI check** — finds the single Dec 2025 EBITDA alert (−24%) and queues a mail
   and a CRM sync; re-running adds no duplicates.
7. **Approvals** — approve or reject; approval executes once and writes to the audit log.
8. **Chat** — grounded answers with citations and a `MODEL TIER` + privacy badge.
9. **Ops & Audit** — KPI table, scheduler toggle / run now, agent runs with Retry, read-only audit log.

## Configuration

`.env` is loaded from the repo root (or `backend/.env`) at startup; real environment
variables take precedence.

| Variable | Default | Meaning |
|----------|---------|---------|
| `MOCK_MODE` | `true` | Deterministic local answers/tools, no network, no keys |
| `CHEAP_MODEL_*` / `EU_MODEL_*` / `FRONTIER_MODEL_*` | local Ollama URLs | OpenAI-compatible endpoints per tier |
| `FRONTIER_EU_APPROVED` | `false` | Allow frontier tier on confidential data (after legal review) |

## Honest scope of this MVP

- **Mock mode by default.** KBO/NBB/Gazette/Web tools return synthetic data; mail, Drive,
  CRM and accounting approvals execute stubbed side effects. Live LLM calls use an
  OpenAI-compatible HTTP client, but the tool adapters are not real integrations yet.
- **Document search** is keyword + TF-IDF ranking, not semantic embeddings. PDF text
  extraction uses `pypdf`; scanned PDFs are not OCR'd.
- **No auth, no TLS.** The API is meant for `127.0.0.1` only. Add authentication and HTTPS
  before exposing it anywhere.
- **Single-process SQLite** with a background scheduler thread, appropriate for a demo
  or pilot, not a multi-tenant deployment.

## Before switching `MOCK_MODE=false`

- [ ] Set real `*_MODEL_BASE_URL` / `*_MODEL_API_KEY` values in `.env`.
- [ ] EU legal review, then set `FRONTIER_EU_APPROVED=true` only if permitted.
- [ ] Replace the mock tool stubs in `backend/tools.py` with real adapters.
- [ ] Add authentication and TLS in front of the API.
- [ ] Re-run `pytest` and `npm run build`.
