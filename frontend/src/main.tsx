import React, { useEffect, useState } from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import PublicSite from "./PublicSite";
import ReportPage from "./ReportPage";
import RadarPage from "./RadarPage";
import LegalPage from "./LegalPage";
import HowItWorksPage from "./HowItWorksPage";
import WhyFreePage from "./WhyFreePage";
import AccessPage from "./AccessPage";
import { navigate } from "./publicApi";
import type { Lang } from "./publicTypes";
import "./fonts.css";
import "./styles.css";
import "./public.css";

const LANG_KEY = "radar_lang";

const HASH_ROUTES: Record<string, string> = {
  hoe: "/werkwijze",
  gratis: "/waarom-gratis",
  prijzen: "/toegang",
  maatwerk: "/toegang#maatwerk",
};

function initialLang(): Lang {
  try {
    const stored = window.localStorage.getItem(LANG_KEY);
    if (stored === "nl" || stored === "en") return stored;
  } catch {
    // storage unavailable — default to Dutch
  }
  return "nl";
}

function titleFor(path: string, lang: Lang): string {
  const nl = lang === "nl";
  if (path.startsWith("/workspace")) {
    if (path.startsWith("/workspace/chat")) return nl ? "Chat — Portaal — Praes" : "Chat — Workspace — Praes";
    if (path.startsWith("/workspace/approvals")) return nl ? "Approvals — Portaal — Praes" : "Approvals — Workspace — Praes";
    if (path.startsWith("/workspace/ops")) return nl ? "Ops & Audit — Portaal — Praes" : "Ops & Audit — Workspace — Praes";
    return nl ? "Dashboard — Portaal — Praes" : "Dashboard — Workspace — Praes";
  }
  if (path.startsWith("/report/")) return nl ? "IC-dossier — Praes" : "IC dossier — Praes";
  if (path.startsWith("/legal/privacy")) return nl ? "Privacyverklaring — Praes" : "Privacy policy — Praes";
  if (path.startsWith("/legal/terms")) return nl ? "Algemene voorwaarden — Praes" : "Terms of service — Praes";
  if (path.startsWith("/radar")) return "Sector Intelligence — Praes";
  if (path.startsWith("/werkwijze") || path.startsWith("/how-it-works")) {
    return nl ? "Werkwijze — Praes" : "How it works — Praes";
  }
  if (path.startsWith("/waarom-gratis") || path.startsWith("/why-free")) {
    return nl ? "Waarom gratis — Praes" : "Why it's free — Praes";
  }
  if (path.startsWith("/toegang") || path.startsWith("/access")) {
    return nl ? "Toegang — Praes" : "Access — Praes";
  }
  return "Praes | M&A Screening";
}

function Root() {
  const [loc, setLoc] = useState<string>(
    () => window.location.pathname + window.location.search,
  );
  const path = loc.split("?")[0];
  const [lang, setLangState] = useState<Lang>(initialLang);

  useEffect(() => {
    const sync = () => setLoc(window.location.pathname + window.location.search);
    window.addEventListener("popstate", sync);
    window.addEventListener("radar:navigate", sync);
    return () => {
      window.removeEventListener("popstate", sync);
      window.removeEventListener("radar:navigate", sync);
    };
  }, []);

  // Old section deep links (/#hoe, /#gratis, /#prijzen, /#maatwerk) → their own page.
  useEffect(() => {
    if (window.location.pathname !== "/" || !window.location.hash) return;
    const target = HASH_ROUTES[window.location.hash.slice(1)];
    if (target) navigate(target, { replace: true });
  }, [loc]);

  useEffect(() => {
    document.documentElement.lang = lang;
    document.title = titleFor(path, lang);
    const canonical = document.querySelector('link[rel="canonical"]');
    if (canonical) {
      const clean = path === "/" ? "/" : path.replace(/\/$/, "");
      canonical.setAttribute("href", `https://praes.vercel.app${clean}`);
    }
  }, [path, lang]);

  const setLang = (next: Lang) => {
    setLangState(next);
    try {
      window.localStorage.setItem(LANG_KEY, next);
    } catch {
      // ignore storage errors
    }
  };

  if (path === "/workspace" || path.startsWith("/workspace/")) {
    return <App path={path} />;
  }
  if (path.startsWith("/report/")) {
    const token = decodeURIComponent(path.slice("/report/".length).split("/")[0] || "");
    return <ReportPage key={token} token={token} lang={lang} setLang={setLang} />;
  }
  if (path.startsWith("/legal/")) {
    const kind = path.includes("terms") ? "terms" : "privacy";
    return <LegalPage kind={kind} lang={lang} setLang={setLang} />;
  }
  if (path === "/radar" || path === "/radar/") {
    return <RadarPage key={loc} lang={lang} setLang={setLang} />;
  }
  if (path === "/werkwijze" || path === "/werkwijze/" || path === "/how-it-works") {
    return <HowItWorksPage lang={lang} setLang={setLang} />;
  }
  if (path === "/waarom-gratis" || path === "/waarom-gratis/" || path === "/why-free") {
    return <WhyFreePage lang={lang} setLang={setLang} />;
  }
  if (path === "/toegang" || path === "/toegang/" || path === "/access") {
    return <AccessPage lang={lang} setLang={setLang} />;
  }
  return <PublicSite lang={lang} setLang={setLang} />;
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <Root />
  </React.StrictMode>,
);

try {
  window.sessionStorage.removeItem("praes_boot_retry");
} catch {
  // storage unavailable — nothing to clear
}
