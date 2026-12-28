# Deploying Praes

## Option A — Vercel (public demo, zero-ops)

The repository ships `vercel.json` and `api/index.py`: one Python serverless function serves the UI, API, reports and workspace at a single URL.

```bash
vercel link
vercel storage create praes-state --type blob --access private --region fra1
vercel storage connect praes-state
vercel env add APP_ENV production           # value: development (mock data) or production
vercel env add MOCK_MODE production         # true for demo
vercel env add PUBLIC_DATA_MODE production  # mock
vercel env add PE_DATA_DIR production       # /tmp/praes-data
vercel env add PE_DB_PATH production        # /tmp/praes-data/pe_os.db
vercel env add PRAES_SYNC_FULFILMENT production  # 1 — run report + first digest inline
vercel env add PRAES_DISABLE_SCHEDULER production # 1
vercel env add APP_BASE_URL production      # https://<your-project>.vercel.app
vercel env add APP_PASSWORD production      # workspace access code
vercel deploy --prod
```

Notes: Vercel's disk is read-only outside `/tmp`; `backend/blob_sync.py` mirrors the SQLite database and generated PDF/XLSX files to a private Vercel Blob store around every API call, so all function instances share state. `vercel-blob` comes from `requirements.txt`. For a persistent production database without Blob, use Option B below.

## Option B — Docker on a VPS

One small server, two containers:

| Container | Role |
|---|---|
| `app` | FastAPI + the prebuilt React UI (`frontend/dist`). Serves the storefront, the report pages, `/api/public/*`, the Stripe webhook and the private `/workspace`. SQLite + generated reports live on the `radar_data` volume. |
| `caddy` | Automatic HTTPS (Let's Encrypt) for `$DOMAIN`, reverse proxy to `app:8000`, security headers. Only Caddy listens on ports 80/443. |

No Node.js is needed on the server: the UI is built inside the Docker image.

## 1. Prerequisites

- A Linux VPS with Docker Engine + Compose plugin, 1 GB RAM is enough.
- A domain (`DOMAIN=radar.example.be`) with an **A record** pointing to the server's IP. Caddy needs ports 80 and 443 reachable.
- A **Stripe** account with two prices:
  - one-time price of **€29** for the IC report → `STRIPE_PRICE_ID_REPORT`
  - recurring monthly price of **€49** for the Weekly Sector Screening → `STRIPE_PRICE_ID_RADAR_WEEKLY`
- A sender domain for email (Resend or SMTP) and, for real company data, KBO/BCE provider credentials.

## 2. Configure `.env`

```bash
git clone <your-repo> praes && cd praes
cp .env.example .env
nano .env
```

Minimum for production:

| Variable | Value |
|---|---|
| `APP_ENV` | `production` |
| `DOMAIN` | `app.example.be` |
| `APP_BASE_URL` | `https://app.example.be` |
| `MOCK_MODE` | `false` |
| `PUBLIC_DATA_MODE` | `live` |
| `KBO_PROVIDER` | `api_bce` (recommended), `cbeapi` (identity only) or `custom_http` |
| `KBO_API_KEY` / `KBO_API_SECRET` | API BCE v2 credentials (`X-API-Key` + `X-API-Secret`) |
| `STRIPE_SECRET_KEY` | Stripe secret key (`sk_live_…`) |
| `STRIPE_WEBHOOK_SECRET` | signing secret of the webhook endpoint (`whsec_…`) |
| `STRIPE_PRICE_ID_REPORT` | Stripe price ID for the €29 report |
| `STRIPE_PRICE_ID_RADAR_WEEKLY` | Stripe price ID for the €49/month screening |
| `EMAIL_PROVIDER` | `resend` or `smtp` |
| `RESEND_API_KEY` / `SMTP_*` | provider credentials |
| `EMAIL_FROM` | verified sender, e.g. `hello@yourdomain.be` |
| `OWNER_NOTIFY_EMAIL` | receives €299 custom screening leads and payment/generation failures |
| `SUPPORT_EMAIL`, `COMPANY_LEGAL_NAME`, `COMPANY_VAT`, `COMPANY_ADDRESS` | shown on the legal pages and footer — replace every placeholder |
| `APP_PASSWORD` | strong access code for the private `/workspace` |
| `TRUST_PROXY_HEADERS` | `true` (set by `docker-compose.yml`; real client IPs come through Caddy) |

Prices are **never** taken from the browser. The server charges the Stripe Price IDs above; the euro amounts in `.env.example` are display/config values only.

### Why mock data is blocked in production

With `APP_ENV=production`, `MOCK_MODE=false` or `PUBLIC_DATA_MODE=live`, the public company provider refuses `mock` and the app refuses mock-pay. Missing provider or Stripe keys surface as clear errors (`503`) instead of invented numbers.

## 3. Stripe setup

1. **Products → Prices**: create the two prices listed above (the amounts must match your displayed prices; Stripe Price IDs decide the real charge).
2. **Developers → Webhooks → Add endpoint**:
   - URL: `https://app.example.be/api/public/webhooks/stripe`
   - Events: `checkout.session.completed`, `customer.subscription.updated`, `customer.subscription.deleted`, `invoice.payment_failed`
   - Copy the signing secret into `STRIPE_WEBHOOK_SECRET`.
   - Webhook deliveries are signature-verified and recorded in `webhook_events`; duplicates are acknowledged without reprocessing.
3. **Settings → Billing → Customer portal**: enable it (invoices, payment method, cancel subscription). Optional: set `STRIPE_BILLING_PORTAL_RETURN_URL`, otherwise the homepage is used.
4. Do a live test purchase with a real card before announcing the product.

## 4. Launch

```bash
docker compose up -d --build
docker compose logs -f app
curl https://app.example.be/health
curl https://app.example.be/api/public/config
```

`/api/public/config` must show `"app_env":"production"`, `"mock_public_data":false` and `"checkout_mode":"stripe"`.

The container starts the FastAPI app with uvicorn; the background scheduler thread starts with the API and processes `weekly_sector_radar` subscriptions plus due scheduled jobs.

## 5. Seed the screening candidates

The weekly screening scans `kbo_seed_enterprises` by NACE code and region before it calls the provider per candidate. Import a CSV (columns: `enterprise_number, nace_code, name, region, status, municipality`; region = `flanders | brussels | wallonia`):

```bash
docker compose cp samples/kbo_seed_sample.csv app:/tmp/seed.csv
docker compose exec app python /app/backend/scripts/import_kbo_seed.py /tmp/seed.csv
# overwrite everything instead of upserting:
docker compose exec app python /app/backend/scripts/import_kbo_seed.py /tmp/seed.csv --truncate
```

Invalid KBO numbers (mod-97 check) are skipped and counted. The script never calls the network.

## 6. Public data providers

| `KBO_PROVIDER` | What is verified | What to check live |
|---|---|---|
| `api_bce` | API BCE v2 endpoints `GET /enterprise/{num}`, `/financial?years=3`, `/roles`; header auth `X-API-Key` + `X-API-Secret`; field mapping in `backend/kbo_adapter.py`. | Run one known company through `/api/public/preview` after setting the keys. Base URL defaults to `https://companybelgium.be/api/v2`. |
| `cbeapi` | Identity, NACE and address mapping (`/companies/{number}`). | **Not verified**: the financial statements schema is not machine-verified here and is not guessed. `cbeapi` raises a config error when annual accounts are requested. Use `api_bce`, `custom_http`, or extend the adapter after checking the real payload. |
| `custom_http` | Calls `GET {KBO_API_BASE_URL}/company/{enterprise_number}` with `Accept: application/json` and optional `X-API-Key`. | Must return JSON (wrapped in `{ "data": … }` or flat) with the normalized contract below. |

### `custom_http` contract

```json
{
  "data": {
    "enterprise_number": "0437123471",
    "name": "Example BV",
    "legal_form": "Besloten vennootschap (BV)",
    "status": "active",
    "start_date": "2009-04-15",
    "municipality": "Antwerpen",
    "postal_code": "2000",
    "region": "flanders",
    "nace_codes": [{ "code": "4322", "label": "Installatie van verwarming" }],
    "website": "https://example.be",
    "company_size_category": "small",
    "management_roles": [{ "name": "Jan Peeters", "role": "Bestuurder", "start_date": "2020-01-01" }],
    "recent_gazette_events": [{ "date": "2026-01-10", "description": "Annual accounts filed" }],
    "financial_years": [
      {
        "year": 2025, "filing_model": "full", "filing_date": "2026-05-12",
        "is_late_filing": false,
        "turnover_eur": 10400000, "gross_margin_eur": 3016000,
        "operating_profit_eur": 1392000, "depreciation_eur": 116000,
        "ebitda_eur": null, "net_income_eur": 962000, "equity_eur": 3520000,
        "total_assets_eur": 6000000, "current_assets_eur": 4250000,
        "short_term_debt_eur": 1850000, "long_term_debt_eur": 630000,
        "cash_eur": 1140000, "employees_fte": 42
      }
    ]
  }
}
```

Missing fields must be `null`, never invented. The app computes ratios, the Acquisition Fit Score, red flags and EBITDA proxies itself in Python (`backend/scoring.py`).

## 7. Email and the weekly screening

- `EMAIL_PROVIDER=mock` logs previews as *Draft only — not sent*. Set `resend` (`RESEND_API_KEY`) or `smtp` (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`).
- Subscriptions created through Stripe are activated by the webhook. The scheduler thread checks due subscriptions every few seconds and sends the digest plus Excel export link; enterprises already sent to a subscriber are never repeated.
- Run one test subscription in Stripe test mode and confirm the first digest arrives.

## 8. Backups and updates

```bash
# Backup: SQLite database + generated PDF/XLSX reports
docker run --rm -v kmo-radar_radar_data:/data -v "$PWD":/backup alpine \
  tar czf /backup/radar-backup-$(date +%F).tar.gz -C /data .

# Update
git pull && docker compose up -d --build
```

Caddy certificates live in the `caddy_data` volume and renew automatically.

## 9. Local run with the same image

```bash
docker build -t kmo-radar .
docker run --rm -p 8000:8000 -e MOCK_MODE=true -e APP_ENV=development -e APP_PASSWORD=dev \
  -v radar_local_data:/data kmo-radar
```

## 10. Go-live checklist

- [ ] Every placeholder in `.env` replaced (`SUPPORT_EMAIL`, `COMPANY_LEGAL_NAME`, `COMPANY_VAT`, `COMPANY_ADDRESS`, `EMAIL_FROM`).
- [ ] Legal pages reviewed for your jurisdiction (controller identity, VAT, right of withdrawal/waiver wording, processor list).
- [ ] `APP_ENV=production`, `MOCK_MODE=false`, `PUBLIC_DATA_MODE=live`, `APP_PASSWORD` set to a strong code.
- [ ] Stripe live prices + webhook secret set; one real test payment + refund done.
- [ ] Real email delivered (report ready, screening digest, custom screening lead to `OWNER_NOTIFY_EMAIL`).
- [ ] One known company checked end-to-end: preview → report → PDF/XLSX → audit log.
- [ ] Seed CSV imported and one weekly screening digest verified.
- [ ] Backups scheduled and restore tested.
