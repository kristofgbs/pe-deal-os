import { useEffect, type ReactNode } from "react";
import { navigate, spaClick } from "./publicApi";
import BrandMark from "./Brand";
import type { TFunc } from "./i18n";
import type { Lang, PublicConfig } from "./publicTypes";

interface LangProps {
  lang: Lang;
  setLang: (lang: Lang) => void;
  t: TFunc;
}

export function LangToggle({ lang, setLang, t }: LangProps) {
  return (
    <div className="lang-toggle" role="group" aria-label={t("nav.langLabel")}>
      <button
        type="button"
        className={lang === "nl" ? "active" : ""}
        aria-pressed={lang === "nl"}
        onClick={() => setLang("nl")}
      >
        NL
      </button>
      <span className="lang-sep" aria-hidden="true">/</span>
      <button
        type="button"
        className={lang === "en" ? "active" : ""}
        aria-pressed={lang === "en"}
        onClick={() => setLang("en")}
      >
        EN
      </button>
    </div>
  );
}

function goSection(id: string) {
  const scroll = () => document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });
  if (window.location.pathname !== "/") {
    navigate("/");
    window.setTimeout(scroll, 80);
  } else {
    window.history.replaceState({}, "", `/#${id}`);
    scroll();
  }
}

export function Brand({ t, onClick, inverted = false }: { t: TFunc; onClick?: () => void; inverted?: boolean }) {
  return (
    <a className="site-brand" href="/" onClick={(e) => { e.preventDefault(); if (onClick) onClick(); else navigate("/"); }}>
      <BrandMark className="site-brand-mark" size={36} inverted={inverted} />
      <span className="site-brand-copy">
        <span className="site-brand-name serif">Praes</span>
        <span className="site-brand-sub">{t("footer.tagline")}</span>
      </span>
    </a>
  );
}

interface HeaderProps extends LangProps {
  config: PublicConfig | null;
}

export function SiteHeader({ lang, setLang, t, config }: HeaderProps) {
  useEffect(() => {
    // honour /#section deep links from other pages
    if (window.location.pathname === "/" && window.location.hash) {
      const id = window.location.hash.slice(1);
      window.setTimeout(() => document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" }), 60);
    }
  }, []);

  return (
    <header className="site-header">
      <div className="site-container site-header-inner">
        <Brand t={t} />
        <nav className="site-nav" aria-label="Hoofdnavigatie">
          <a href="/#hoe" onClick={(e) => { e.preventDefault(); goSection("hoe"); }}>{t("nav.how")}</a>
          <a href="/#gratis" onClick={(e) => { e.preventDefault(); goSection("gratis"); }}>{t("nav.why")}</a>
          <a href="/#prijzen" onClick={(e) => { e.preventDefault(); goSection("prijzen"); }}>{t("nav.pricing")}</a>
          <a href="/radar" onClick={spaClick("/radar")}>{t("nav.radar")}</a>
        </nav>
        <div className="site-header-actions">
          <LangToggle lang={lang} setLang={setLang} t={t} />
          <a className="site-header-workspace" href="/workspace" onClick={spaClick("/workspace")}>
            {t("nav.workspace")}
          </a>
        </div>
      </div>
      {config?.mock_public_data && (
        <div className="mock-ribbon">{t("footer.mock")}</div>
      )}
    </header>
  );
}

interface FooterProps {
  t: TFunc;
  config: PublicConfig | null;
}

export function SiteFooter({ t, config }: FooterProps) {
  const legal = config?.legal;
  const support = legal?.support_email || "";
  const operator = legal?.company_legal_name || "Praes";
  const year = new Date().getFullYear();
  return (
    <footer className="site-footer">
      <div className="site-container">
        <div className="footer-grid">
          <div className="footer-brand">
            <Brand t={t} inverted />
            <p className="footer-disclaimer">{t("footer.disclaimer")}</p>
          </div>
          <div className="footer-col">
            <h4>{t("footer.product")}</h4>
            <a href="/#hoe" onClick={(e) => { e.preventDefault(); navigate("/"); window.setTimeout(() => document.getElementById("hoe")?.scrollIntoView({ behavior: "smooth" }), 80); }}>
              {t("nav.how")}
            </a>
            <a href="/#gratis" onClick={(e) => { e.preventDefault(); navigate("/"); window.setTimeout(() => document.getElementById("gratis")?.scrollIntoView({ behavior: "smooth" }), 80); }}>
              {t("footer.why")}
            </a>
            <a href="/#prijzen" onClick={(e) => { e.preventDefault(); navigate("/"); window.setTimeout(() => document.getElementById("prijzen")?.scrollIntoView({ behavior: "smooth" }), 80); }}>
              {t("nav.pricing")}
            </a>
            <a href="/radar" onClick={spaClick("/radar")}>{t("nav.radar")}</a>
            {config?.pro_kit_url && (
              <a href={config.pro_kit_url} target="_blank" rel="noopener noreferrer">
                {t("footer.prokit")} ↗
              </a>
            )}
            <a href="/workspace" onClick={spaClick("/workspace")}>{t("footer.workspace")}</a>
          </div>
          <div className="footer-col">
            <h4>{t("footer.legal")}</h4>
            <a href="/legal/privacy" onClick={spaClick("/legal/privacy")}>{t("footer.privacy")}</a>
            <a href="/legal/terms" onClick={spaClick("/legal/terms")}>{t("footer.terms")}</a>
          </div>
          <div className="footer-col">
            <h4>{t("footer.contact")}</h4>
            {support ? (
              <a href={`mailto:${support}`}>{support}</a>
            ) : (
              <span className="footer-muted">{operator}</span>
            )}
            {legal?.company_address && <span className="footer-muted">{legal.company_address}</span>}
            {legal?.company_vat && <span className="footer-muted">BE {legal.company_vat}</span>}
          </div>
        </div>
        <div className="footer-bottom">
          <span>© {year} {operator}. {t("footer.rights")}</span>
          <span className="footer-credit">
            {t("footer.builtBy")}{" "}
            <a
              href="https://www.linkedin.com/in/kristofgb/"
              target="_blank"
              rel="noopener noreferrer"
            >
              Kristof Gombosuren
            </a>
          </span>
          <span className="footer-lang">Praes · KBO/BCE · NBB</span>
        </div>
      </div>
    </footer>
  );
}

export function PageShell({ children, ...props }: { children: ReactNode } & HeaderProps) {
  return (
    <div className="site">
      <SiteHeader {...props} />
      <main>{children}</main>
      <SiteFooter {...props} />
    </div>
  );
}
