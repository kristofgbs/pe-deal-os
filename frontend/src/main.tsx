import React, { useEffect, useState } from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import PublicSite from "./PublicSite";
import ReportPage from "./ReportPage";
import RadarPage from "./RadarPage";
import LegalPage from "./LegalPage";
import type { Lang } from "./publicTypes";
import "./fonts.css";
import "./styles.css";
import "./public.css";

const LANG_KEY = "radar_lang";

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
  if (path.startsWith("/workspace")) return nl ? "Portaal — Praes" : "Workspace — Praes";
  if (path.startsWith("/report/")) return nl ? "IC-dossier — Praes" : "IC dossier — Praes";
  if (path.startsWith("/legal/privacy")) return nl ? "Privacyverklaring — Praes" : "Privacy policy — Praes";
  if (path.startsWith("/legal/terms")) return nl ? "Algemene voorwaarden — Praes" : "Terms of service — Praes";
  if (path.startsWith("/radar")) return "Sector Intelligence — Praes";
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

  useEffect(() => {
    document.documentElement.lang = lang;
    document.title = titleFor(path, lang);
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
    return <App />;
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
  return <PublicSite lang={lang} setLang={setLang} />;
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <Root />
  </React.StrictMode>,
);
