# Deploying Praes

Praes runs in production as **one Vercel serverless Python function** serving the prebuilt React UI (`frontend/dist`) and the FastAPI API. SQLite state and generated PDF/XLSX files are mirrored to a private Vercel Blob store. There is no Stripe, no paid AI endpoint and no required email provider.

Live deployment: **https://praes.vercel.app**

## Production environment

| Variable | Value | Why |
| --- | --- | --- |
| `APP_ENV` | `production` | Blocks mock checkout and mock company data |
| `MOCK_MODE` | `false` | Uses real public data and deterministic report writer |
| `PUBLIC_DATA_MODE` | `live` | Forces the live public-data provider |
| `KBO_PROVIDER` | `be_public` | Free official KBO/BCE page + NBB consultation, no key |
| `PUBLIC_REPORT_WRITER` | `deterministic` | Free, no-model report composition |
| `PRAES_SYNC_FULFILMENT` | `1` | Generate the dossier inline before returning the link |
| `PRAES_DISABLE_SCHEDULER` | `1` | No in-process scheduler on serverless |
| `APP_BASE_URL` | `https://praes.vercel.app` | Canonical links and exports |
| `PE_DATA_DIR` | `/tmp/praes-data` | Writable serverless temp directory |
| `PE_DB_PATH` | `/tmp/praes-data/pe_os.db` | Writable SQLite path |
| `CRON_SECRET` | optional secret | Required only if `/api/cron/radar` is called manually outside Vercel cron |

Public pricing is always €0 (`free_mode: true`, all prices 0). Leave Stripe variables and model endpoints empty.

## Vercel setup

- Project: `praes` — framework preset other, no build command required; UI is committed in `frontend/dist`.
- Serverless entry point: `api/index.py`; configuration in `vercel.json` (rewrites, 60s max duration, cron).
- State: private Vercel Blob store `praes-state`, connected to the project.
- Cron: `vercel.json` schedules `GET /api/cron/radar` daily at 05:00 UTC. Vercel sends `x-vercel-cron: 1`; when `CRON_SECRET` is set, send `Authorization: Bearer <secret>` for manual runs.
- Deploy only when the build and tests pass:

```bash
cd frontend && npx tsc --noEmit && npm run build
cd ../backend && PYTHONPATH=. .venv/bin/pytest tests -q
cd .. && git add -A && git commit -m "…" && git push origin main
vercel deploy --prod --yes
```

## Public data providers

| `KBO_PROVIDER` | Status |
| --- | --- |
| `be_public` | Production. Free official KBO/BCE page + NBB annual accounts consultation; no credentials. |
| `be_official` | Optional official KBO SOAP + NBB API; needs `KBO_WS_*` / `NBB_API_KEY`. |
| `mock` | Deterministic fictional fixtures for local mode only. Refused in production. |
| `api_bce` / `cbeapi` / `custom_http` | Alternate adapters kept for compatibility; not used in production. |

Responses are cached in SQLite (`CACHE_TTL_HOURS`, default 24). All ratios, scores, red flags and report prose are computed/generated deterministically in Python (`backend/scoring.py`, `backend/reports.py`) so the public product has no model cost.

## Verify a deployment

```bash
curl -s https://praes.vercel.app/health
curl -s https://praes.vercel.app/api/public/config
# expect: "checkout_mode":"free", "free_mode":true, all pricing 0

# Full free dossier
curl -s -X POST https://praes.vercel.app/api/public/report \
  -H 'Content-Type: application/json' \
  -d '{"enterprise_number":"0403.170.701","lang":"nl"}'
# → { ok: true, status: "ready", amount_cents: 0, report_url: "/report/…" }

# PDF / Excel downloads return 200 with application/pdf and spreadsheet MIME types

# Free weekly sector screening (runs the first scan inline)
curl -s -X POST https://praes.vercel.app/api/public/radar \
  -H 'Content-Type: application/json' \
  -d '{"sector_nace_codes":["hvac"],"region":"flanders","lang":"nl"}'
# → { ok: true, amount_cents_monthly: 0, matches: [...], radar_url: "/radar?t=…" }
```

## Local run

```bash
./start.sh        # creates .venv, installs backend deps, serves http://127.0.0.1:8000
```

Defaults are mock mode with zero keys. To run local with live public data, set `MOCK_MODE=false`, `PUBLIC_DATA_MODE=live`, `KBO_PROVIDER=be_public`, `PUBLIC_REPORT_WRITER=deterministic` in `.env`.

## Legacy modules

`backend/agents.py`, `orchestrator.py`, `model_router.py`, `tools.py`, `billing.py` and `seed.py` remain for research and the 78-test suite. They are not linked in the public UI, require no production configuration, and never charge or email anyone. `/workspace` redirects to `/`.

## Notes

- Rate limits: `REPORT_RATE_LIMIT_PER_IP_PER_DAY` (default 25) and `RADAR_RATE_LIMIT_PER_IP_PER_DAY` (default 10) per hashed IP.
- Legal pages read `COMPANY_LEGAL_NAME`, `COMPANY_VAT`, `COMPANY_ADDRESS` and `SUPPORT_EMAIL`; set them in Vercel env.
- No raw IP addresses are stored; only salted hashes for daily limits.
- The score includes a filing-recency component, so scores can change slightly when the calendar year rolls over.
- The public product uses no Stripe, no paid model endpoint and no email provider by default.
