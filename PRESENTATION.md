# PE Deal OS — 7-minute demo script

**One line:** one system, six layers — sourcing to portfolio operations for Belgian SMEs,
with a hard privacy boundary and human approval on every side effect.

**One-liner for the close:** every agent action is logged, every confidential document stays
on the EU model tier, nothing leaves the building without a human clicking Approve — and
nothing pretends to be sent when it wasn't.

---

## Before the meeting (3 minutes)

```bash
# 1. Fresh demo state (optional — deletes the local DB and generated docs; they are recreated on start)
rm -f backend/pe_os.db
rm -rf backend/data/docs/*

# 2. Start everything (one command, Python only)
./start.sh            # macOS / Linux terminal

# ...or, without the terminal: double-click start.command in Finder (macOS)
#    or start.bat (Windows). Do NOT double-click start.sh — macOS opens it in Xcode.
```

The Terminal window must stay open while you use the app. If the window shows an error,
read it; when started by double-click the window now pauses instead of vanishing.

The browser opens at **http://127.0.0.1:8000** and the terminal shows the **access code**:

```text
  Open         http://127.0.0.1:8000
  Access code  ABC123        (stored in .env; edit APP_PASSWORD to change)
  Mode         mock mode — zero API keys needed
```

Keep **http://127.0.0.1:8000/docs** in a second tab if you want to show the API (it asks for the
same code once). To find the code later: `grep APP_PASSWORD .env`.

> Tip: do a dry run once, then reset the DB again so the demo starts from the seeded state.
> After resetting, log out (Lock button, top right) and enter the code again.

---

## The flow (exact clicks and what to say)

### 0. Sign-in (20 s)
*Landing screen.*

- Enter the access code from the terminal and click **Enter workspace**.
- Say: *"The workspace is protected by a single-user access code, the server only listens on localhost, and browser access from other websites is blocked."*

### 1. Dashboard — the 10,000-foot view (45 s)
*Landing tab.*

- Point at the six KPI cards: **7 active deals, 2 pending approvals, 1 portfolio alert**.
- Point at the pipeline chart (Sourced, Screened, Due Diligence, Investment Committee, Portfolio, Passed).
- Say: *"This is the whole pipeline on one screen. Seven fictional Belgian SMEs are pre-loaded with KBO, NBB and Gazette data."*

### 2. Sourcing — agents scan public data (60 s)
*Dashboard → **Run sourcing scan**.*

- A toast confirms: *"Sourcing scan complete: 7 targets checked, outreach drafts queued for approval."*
- Say: *"Sourcing pulls public KBO/NBB/Gazette data, scores each target against our thesis on the cheap model tier and drafts an introductory email for the four targets still in screening."*
- Point at the header counter: **2 → 6 pending approvals**.
- Say: *"Two companies are already in the portfolio, so they get no investment outreach. And Jan Peeters already had a seeded draft, so there is no second email to him."*
- Optional: click **Run sourcing scan** again — nothing changes. *"Idempotent and non-destructive: re-running never overwrites analyst data and never duplicates approvals or contacts."*

### 3. Deal drawer — hub of the data (90 s)
*Click the **Flanders HVAC Group** row (stage Due Diligence).*

- Show the top: pipeline stage selector, score, KBO/NBB/Gazette data (including Gazette events), contacts.
- In **Documents**, tick **Auto-run DD after upload**, click **Upload** and pick
  `samples/management_accounts_note.txt` from this repo (or any `.txt` file).
- Say: *"The upload is indexed, split into chunks, stored with a content hash, then the DD agent runs immediately on the confidential EU tier."*
- When the drawer refreshes, point at:
  - **Quality-of-earnings findings** with `[filename#chunk_idx]` citations, built from the complete chunks.
  - The tag **MODEL TIER eu · confidential · simulated (mock mode)** — honest about mock mode.
  - The **audit trail** at the bottom — every step timestamped.
- Optional error demo: close the drawer (Esc), open **Antwerp Logistics** → **Run DD (EU)**.
  A toast appears: *"Agent run failed: no documents in the data room for deal 4 — upload data-room files before running DD."*
  Say: *"DD refuses to invent findings without documents, and model failures surface as errors — they are never replaced by pre-written output."* Close the drawer.

### 4. IC + red-team — second opinion (45 s)
*In the Flanders HVAC drawer → **Run IC + red-team**.*

- When it finishes, scroll to the two cards:
  - **IC memo** — grounded in the data room. Under **DATA ROOM CONSULTED** are the cited passages (e.g. `working_capital.txt#0`, `customer_concentration.txt#0`).
  - **Red-team critique** — adversarial review with recommendation "conditional".
- Say: *"The IC agent reads the data room itself, not just the DD summary. The red-team pass then attacks the memo. Both stay on the EU tier because frontier is not legally approved by default."*
- Close the drawer with **Esc**.

### 5. Ops KPI check — portfolio monitoring (60 s)
*Dashboard → **Run Ops KPI check**.*

- Toast: *"Ops check complete: 1 EBITDA alert found — follow-up queued for approval."*
- The **Portfolio alerts** card updates from the latest check.
- Switch to **Approvals**: two new items sit at the top — a follow-up email to Nele De Smedt (Ghent Solar EPC) and a CRM sync.
  Open the **Send email** card: it reads like a real letter (To, Subject, body).
- Click **Approve** on the email. The outcome appears in amber:
  **"Draft only — no email was sent to nele@ghentsolar.be (mock mode: no mail provider connected)."**
- Say: *"Approval is the only place a side effect can run, and in mock mode it honestly tells us nothing was actually sent. Connect a real mail provider and the same gate sends it."*
- Point at the header counter: it drops immediately.

### 6. Chat — grounded answers with a privacy guarantee (60 s)
*Chat tab.*

- Ask, with scope **All deals**: **"What does the data room say about customer concentration?"**
- Point at the answer + citations, then the badges under the bubble:
  **MODEL TIER · eu (EU)**, **CONFIDENTIAL -> EU**, and *mock*.
- Say: *"The chat found confidential data-room chunks, so the privacy guard forced the request to the EU tier. It cannot reach the cheap tier with confidential data — that rule is enforced in the router and covered by tests."*
- Optional second question: **"Which deals have an EBITDA alert?"**

### 7. Ops & Audit — control and transparency (45 s)
*Ops & Audit tab.*

- Point at:
  - **Portfolio KPIs** — the red December row at the top (−24%); the alert state comes from the latest Ops check.
  - **Scheduled jobs** — two jobs with last/next run and **Run now**.
  - **Recent agent runs** — status, attempts, retry for permanently failed runs.
  - **Audit log** — read-only. *"Only a read endpoint exists. No PUT, PATCH or DELETE."*

### 8. Close (20 s)
- Say: *"Six layers: UI, orchestrator, four agents, tools, data, and a router with a privacy boundary. It runs locally with one command and zero keys, bundles the web UI in the backend, has 35 automated tests and scored 100 on Lighthouse accessibility, best practices and SEO."*
- Offer to open the API docs (http://127.0.0.1:8000/docs).

---

## Q&A cheat sheet

| Question | Short answer |
|----------|--------------|
| Does our confidential data go to a US frontier model? | No. Confidential data is routed to the EU tier. Frontier requires `FRONTIER_EU_APPROVED=true` after legal sign-off; without it the router falls back to EU and flags `policy_fallback`. |
| Can agents send emails or change CRM by themselves? | Never. Side-effect tools only queue `pending` items. Only `POST /api/approvals/{id}/decision` with `approve` executes. In mock mode the result says "Draft only — not sent". |
| What happens when a model call fails? | The agent retries up to 3 times with backoff, then the run is marked `failed_permanent` with the error. Invalid model output also fails the run. Nothing is replaced by fake findings. |
| Does IC actually use the documents? | Yes. IC searches the data room itself, sends the full passages in its prompt and cites them in the memo (`_citations`, "Data room consulted"). Covered by a test. |
| Does DD truncate long documents? | No. Each chunk (max 800 chars) is passed in full. DD refuses to run when a deal has no documents. |
| What if the same job runs twice? | Idempotency keys replay the stored result or dedupe the approval request. Re-running sourcing or ops adds no duplicate deals, contacts or approvals, and portfolio companies never get outreach. |
| Is this using real AI now? | The router ships an OpenAI-compatible client for three tiers (example config: local Ollama `llama3.2` / `llama3.1`). In this demo `MOCK_MODE=true` returns deterministic, grounded answers labelled *simulated* — no keys, no network, no live model has been run yet. |
| How does document search work? | Keyword + TF-IDF ranking over chunks stored in SQLite, with inline `[filename#chunk]` citations. Not embeddings yet. |
| What's real vs mocked? | Real: SQLite persistence, audit log, approval gate, orchestration, privacy routing, document indexing, IC/DD document grounding, Excel export, access code, CORS restriction, full UI. Mocked in this demo: KBO/NBB/Gazette/web lookups, model answers, and mail/Drive/CRM/accounting side effects. |
| Who can reach the app? | It listens on `127.0.0.1` only; other websites are blocked by CORS; a single-user access code is required. No multi-user accounts or HTTPS yet. |
| Can we give it to multiple analysts? | Not yet — no user accounts or TLS, single-process SQLite. That is the first production step. |
| What would a pilot take? | Replace tool stubs with real adapters, set `MOCK_MODE=false` and real model endpoints, connect a mail provider, add SSO and HTTPS, then run it on one deal team. |

## Known caveats (say them first — it builds trust)

- Mock mode by default: KBO/NBB/Gazette and model answers are simulated and labelled; approved side effects say "Draft only — not sent".
- Keyword + TF-IDF search, not semantic embeddings; no OCR for scanned PDFs.
- Single-user access code over plain HTTP on localhost; no multi-user accounts or TLS.
- Single-process SQLite with an in-process scheduler thread; no multi-tenant support yet.
- Built with AI pair-programming.

## If something looks off

| Symptom | Fix |
|---------|-----|
| "Nothing happens" on macOS after double-clicking | You probably double-clicked `start.sh` (opens in Xcode). Double-click **`start.command`** instead, or run `./start.sh` in Terminal. |
| Terminal shows an error and closes | Double-click `start.command` now keeps the window open with the message. Send that text. |
| Page asks for an access code you don't have | It is printed when `./start.sh` starts; or `grep APP_PASSWORD .env`. Set `APP_PASSWORD=` empty in `.env` and restart to disable it. |
| Blank page / API errors | Check http://127.0.0.1:8000/health |
| Wrong data from a previous demo | Stop the server (Ctrl+C), `rm -f backend/pe_os.db`, `rm -rf backend/data/docs/*`, run `./start.sh` again |
| Start script fails on Python | Check `python3 --version` (3.11+ recommended); on Windows install Python and tick "Add to PATH" |
| UI changes not visible on port 8000 | Rebuild the bundle: `cd frontend && npm run build` (needs Node.js 18+) |
