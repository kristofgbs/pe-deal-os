/**
 * Fetch helpers for the public KMO Overname-Radar API.
 * Uses the same /api base as the workspace; never sends prices or amounts.
 */

import type { MouseEvent as ReactMouseEvent } from "react";
import type {
  CheckoutRadarResponse,
  CheckoutReportResponse,
  Lang,
  MockPayResponse,
  PreviewResponse,
  PublicConfig,
  PublicReportResponse,
} from "./publicTypes";

export class PublicApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

/** Backend validation errors are written as "English / Nederlands"; keep only the UI language. */
export function localizeMessage(message: string, lang: Lang): string {
  const idx = message.indexOf(" / ");
  if (idx === -1) return message;
  const en = message.slice(0, idx).trim();
  const nl = message.slice(idx + 3).trim();
  const looksBilingual =
    en.split(/\s+/).length >= 3 && nl.split(/\s+/).length >= 3 && !/^[A-Z]{2,}\b/.test(en);
  if (!looksBilingual) return message;
  return lang === "nl" ? nl : en;
}

/** Client-side mirror of the KBO/BCE format check (same rules as the backend). */
export function kboClientIssue(raw: string): "format" | "prefix" | "check" | null {
  let s = raw.trim().toUpperCase().replace(/[\s.\-]/g, "");
  if (s.startsWith("BE")) s = s.slice(2);
  if (!/^\d{10}$/.test(s)) return "format";
  if (s[0] !== "0" && s[0] !== "1") return "prefix";
  if (97 - (Number(s.slice(0, 8)) % 97) !== Number(s.slice(8))) return "check";
  return null;
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(url, {
      ...init,
      headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
    });
  } catch {
    throw new PublicApiError("Geen verbinding met de server. Probeer opnieuw.", 0);
  }
  let body: unknown = null;
  try {
    body = await res.json();
  } catch {
    body = null;
  }
  if (!res.ok) {
    const detail = (body as { detail?: unknown } | null)?.detail;
    const lang: Lang = document.documentElement.lang === "en" ? "en" : "nl";
    const raw =
      typeof detail === "string"
        ? detail
        : Array.isArray(detail)
          ? detail.map((d) => (d as { msg?: string })?.msg || "").filter(Boolean).join(" ")
          : "";
    const message = localizeMessage(raw, lang);
    throw new PublicApiError(
      message || (lang === "en" ? `Request failed (${res.status}).` : `Aanvraag mislukt (${res.status}).`),
      res.status,
    );
  }
  return body as T;
}

export const publicApi = {
  config: () => request<PublicConfig>("/api/public/config"),
  preview: (enterprise_number: string, lang: Lang) =>
    request<PreviewResponse>("/api/public/preview", {
      method: "POST",
      body: JSON.stringify({ enterprise_number, lang }),
    }),
  checkoutReport: (payload: {
    enterprise_number: string;
    email: string;
    lang: Lang;
    instant_delivery_waiver: boolean;
  }) =>
    request<CheckoutReportResponse>("/api/public/checkout/report", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  mockPayReport: (orderId: string) =>
    request<MockPayResponse>(`/api/public/mock-pay/${encodeURIComponent(orderId)}`, { method: "POST" }),
  checkoutRadar: (payload: {
    email: string;
    company_name?: string;
    lang: Lang;
    sector_nace_codes: string[];
    region: string;
    min_equity_eur?: number | null;
    min_net_income_eur?: number | null;
    min_years_active?: number | null;
  }) =>
    request<CheckoutRadarResponse>("/api/public/checkout/radar", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  mockPayRadar: (subscriptionId: number) =>
    request<MockPayResponse>(`/api/public/mock-pay/radar/${subscriptionId}`, { method: "POST" }),
  inquiry: (payload: { name: string; firm?: string; email: string; criteria_text: string; lang: Lang }) =>
    request<{ ok: boolean; inquiry_id: number; message: string }>("/api/public/inquiries/custom-radar", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  billingPortal: (email: string, lang: Lang) =>
    request<{ ok: boolean; message: string }>("/api/public/billing-portal", {
      method: "POST",
      body: JSON.stringify({ email, lang }),
    }),
  report: (token: string) => request<PublicReportResponse>(`/api/public/reports/${encodeURIComponent(token)}`),
};

/** SPA navigation that keeps the server-rendered shell and pushes history. */
export function navigate(to: string, opts: { replace?: boolean } = {}): void {
  if (opts.replace) window.history.replaceState({}, "", to);
  else window.history.pushState({}, "", to);
  window.dispatchEvent(new Event("radar:navigate"));
  window.scrollTo({ top: 0, behavior: "auto" });
}

/** Plain left-click handler for internal SPA links. */
export function spaClick(to: string) {
  return (e: ReactMouseEvent) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
    e.preventDefault();
    if (to.startsWith("#")) {
      const el = document.querySelector(to);
      if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
      else navigate(to);
      return;
    }
    navigate(to);
  };
}
