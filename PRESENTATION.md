# PE Deal OS — 7-minute demo script

**One line:** one system, six layers — sourcing to portfolio operations for Belgian SMEs,
with a hard privacy boundary and human approval on every side effect.

**One-liner for the close:** every agent action is logged, every confidential document stays
on the EU model tier, and nothing leaves the building without a human clicking Approve.

---

## Before the meeting (5 minutes)

```bash
# 1. Fresh demo state (deletes local DB and generated docs; they are recreated on start)
rm -f backend/pe_os.db
rm -rf backend/data/docs/*

# 2. Start everything
./start.sh          # macOS / Linux   ·   start.bat on Windows
```

Open **http://127.0.0.1:5173** and keep **http://127.0.0.1:8000/docs** in a second tab.

Confirm the header shows **"Mock mode · zero API keys"** and **"2 pending approvals"**.

> Tip: do a dry run once, then reset the DB again so the demo starts from the seeded state.

---

## The flow (exact clicks and what to say)

### 1. Dashboard — the 10,000-foot view (45 s)
*Landing tab.*

- Point at the six KPI cards: **7 active deals, 2 pending approvals, 1 portfolio alert**.
- Point at the bar chart: pipeline distribution across stages (Sourced → Screening → DD → IC → Portfolio → Passed).
- Say: *"This is the whole pipeline on one screen. Seven fictional Belgian SMEs are pre-loaded with KBO, NBB and Gazette data."*

### 2. Sourcing — agents scan public data (60 s)
*Dashboard → **Run sourcing scan**.*

- Button spins, then the table refreshes. Say: *"The Sourcing agent scans the target list, pulls public KBO/NBB/Gazette data, scores fit against our thesis and drafts an outreach email for each target."*
- Say: *"Public data runs on the cheap model tier. The seven outreach drafts land in the Approval inbox — nothing is sent automatically."*
- Optional click: **Run sourcing scan** again. Point at unchanged scores and say: *"Idempotent and non-destructive. Re-running never overwrites analyst data and never duplicates approvals."*
- Click **Export pipeline .xlsx** to show a real Excel export.

### 3. Deal drawer — hub of the data (90 s)
*Click any deal row with stage **DD** (open the drawer).*

- Show the sections top to bottom:
  - **Pipeline position** — stage selector and score. Change stage once to show it saves.
  - **KBO / NBB / Gazette** — registry data, financials, Gazette events, contacts.
  - **Documents** — files already in the data room.
- Tick **Auto-run DD after upload**, click **Upload** and pick `samples/management_accounts_note.txt`
  from this repo (or any `.txt` file from your laptop).
- Say: *"The upload is indexed, split into chunks, stored with a content hash, then the DD agent runs immediately on the confidential EU tier."*
- When the drawer refreshes, point at:
  - **Quality-of-earnings findings** with `[filename#chunk_idx]` citations.
  - **MODEL TIER · eu · confidential** tag.
  - **Audit trail** at the bottom — every step timestamped.

### 4. IC + red-team — second opinion (45 s)
*In the same drawer → **Run IC + red-team**.*

- When it finishes, point at the two side-by-side cards:
  - **IC memo** — recommendation, thesis, risks.
  - **Red-team critique** — adversarial review (amber tick).
- Say: *"The IC agent writes the memo, then a separate adversarial red-team pass attacks it. Everything is grounded in the DD findings and stays on the EU tier because frontier is not legally approved by default."*
- Close the drawer with **Esc**.

### 5. Ops KPI check — portfolio monitoring (60 s)
*Dashboard → **Run Ops KPI check**.*

- Switch to **Approvals**: two new items appeared — a **Send email** and a
  **Sync CRM status** for the December EBITDA alert. Open the email card: the draft is
  shown as a real letter (recipient, subject, body), ready for a human decision.
- Say: *"One portfolio company missed EBITDA budget by 24% in December. Ops caught it, drafted a follow-up mail and a CRM update — both wait for a human."*
- Click the **Send email** card's **Approve & execute** button. It flips to **Approved** with the execution result, and the pending counter in the header drops immediately.
- Say: *"Approval is the only place a side effect runs, and the approval itself is written to the audit log."*

### 6. Chat — grounded answers with a privacy guarantee (60 s)
*Chat tab.*

- Ask, with scope **All deals**: **"What does the data room say about customer concentration?"**
- Point at the answer + citations, then the badges under the bubble:
  **MODEL TIER · eu (EU)** and **CONFIDENTIAL -> EU**.
- Say: *"The chat found confidential data-room chunks, so the privacy guard forced the request to the EU tier. It cannot reach the cheap tier with confidential data — that rule is enforced in the router and covered by tests."*
- Optional second question: **"Which deals have an EBITDA alert?"**

### 7. Ops & Audit — control and transparency (45 s)
*Ops & Audit tab.*

- Scroll through, pointing:
  - **Portfolio KPIs** — the one red December row (−24%).
  - **Scheduled jobs** — two jobs with last/next run and a **Run now** button.
  - **Recent agent runs** — status, attempts, retry for permanent failures.
  - **Audit log** — read-only. Say: *"Only a read endpoint exists. No PUT, no PATCH, no DELETE."*

### 8. Close (20 s)
- Say: *"Six layers: UI, orchestrator, four agents, tools, data, and a router with a privacy boundary. It runs locally with zero keys, has 26 automated tests, and is built to plug in real KBO/NBB, LLM and mail integrations next."*
- Offer to open http://127.0.0.1:8000/docs to show the API.

---

## Q&A cheat sheet

| Question | Short answer |
|----------|--------------|
| Does our confidential data go to a US frontier model? | No. Confidential data is routed to the EU tier. Frontier requires `FRONTIER_EU_APPROVED=true` after legal sign-off; without it the router falls back to EU and flags `policy_fallback`. |
| Can agents send emails or change CRM by themselves? | Never. Side-effect tools only queue `pending` items. Only `POST /api/approvals/{id}/decision` with `approve` executes, once. |
| What if an agent fails? | The orchestrator retries up to 3 times with backoff; permanent failures show on the run row with a Retry button. Config errors fail fast. |
| What happens if the same job runs twice? | Idempotency keys replay the stored result or dedupe the approval request. Re-running sourcing or ops adds no duplicate deals, contacts or approvals. |
| Is this using real AI now? | The router has an OpenAI-compatible client for three tiers. In this demo `MOCK_MODE=true` returns deterministic, grounded local answers so it runs with zero keys and zero network. |
| How does document search work? | Keyword + TF-IDF ranking over chunks stored in SQLite, with inline `[filename#chunk]` citations. Not embeddings yet. |
| What's real vs mocked? | Real: SQLite persistence, audit log, approval gate, orchestration, privacy routing, document indexing, Excel export, full UI. Mocked in this demo: KBO/NBB/Gazette/web lookups and mail/Drive/CRM/accounting side effects. |
| Where does it run? | Locally: FastAPI on port 8000, Vite/React on 5173, SQLite file in `backend/`. |
| Can we give it to multiple analysts? | Not yet — no auth or TLS, single-process SQLite. That is the first production step. |
| What would a pilot take? | Replace tool stubs with real adapters, set real model endpoints and keys, add SSO and HTTPS, then run on one deal team. |

## Known caveats (say them first — it builds trust)

- Mock mode by default; no real KBO/NBB/Gazette or LLM calls without `.env` keys.
- Keyword + TF-IDF search, not semantic embeddings; no OCR for scanned PDFs.
- No authentication or TLS; localhost demo only.
- Single-process SQLite with an in-process scheduler thread; no multi-tenant support yet.

## If something looks off

| Symptom | Fix |
|---------|-----|
| Blank page / API errors | Make sure the backend is running at http://127.0.0.1:8000/health |
| Wrong data from a previous demo | Stop the servers, `rm -f backend/pe_os.db`, `rm -rf backend/data/docs/*`, run `./start.sh` |
| Start script fails on Python | Check `python3 --version` (3.11+ recommended) and logs in `.logs/` |
