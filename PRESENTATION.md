# Praes — product brief

**One line:** Belgian acquisition targets, screened for free.

**Live:** https://praes.vercel.app · **Maker:** [Kristof Gombosuren](https://www.linkedin.com/in/kristofgb/)

## The problem

Screening a Belgian SME starts with public data that is scattered across KBO/BCE identity records and annual accounts filed with the National Bank of Belgium. Pulling the numbers, checking solvency, margins, governance changes and filing discipline takes hours before a first investment-committee conversation.

## The product

Enter one KBO/BCE enterprise number and Praes returns a complete acquisition dossier in seconds:

- Acquisition Fit Score /100 with a transparent breakdown
- Three financial years analysed: margins, growth, solvency, liquidity, net debt
- Red flags with evidence and source year
- IC one-pager, investment thesis, red-team critique, diligence checklist, valuation points
- PDF and Excel export, private permalink, print view

A second free surface, **Sector Intelligence**, screens Belgian companies by sector and region every week. It keeps candidates fresh, never repeats a company, and exports an Excel workbook. Dutch and English.

## Why it is free

Praes is built by Kristof Gombosuren as a free product:

- No account, no payment, no credit card, no email, no trial
- No paid AI dependency: scoring and report composition are deterministic Python
- Only public data: KBO/BCE and NBB filings
- Fixed low cost: one Vercel serverless function + SQLite/Blob state + a daily cron

## Demo flow

1. Open **https://praes.vercel.app**.
2. Enter `0403.170.701` (or any valid Belgian enterprise number) and click **Genereer gratis dossier**.
3. Show the dossier: score, financials, red flags, thesis, red-team, downloads.
4. Open **Sector Intelligence**, choose HVAC + Flanders, start the screening and show the candidate cards and Excel export.
5. Open **Waarom gratis** for the maker story and technical stack, then **Toegang** for the FAQ.

## Stack

React 18 + TypeScript + Vite · FastAPI (Python 3.11) on Vercel · SQLite + Vercel Blob · deterministic scoring/report composer · ReportLab + openpyxl · Vercel Cron · Inter typography · warm paper / ink / claret brand.

The repository also retains experimental agent modules (multi-agent orchestration, RAG, structured outputs, evals, append-only audit trail) behind 78 passing pytest checks; they are not linked in the public product and require no paid model.

## Status

- 78 backend tests passing
- TypeScript check and production build passing
- Live verified: dossier creation, PDF + Excel downloads, weekly screening (€0), all routes, responsive 320px–2560px
- Public GitHub repository, live on Vercel
