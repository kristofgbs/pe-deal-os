import { useEffect, useState, type ReactNode, type MouseEvent as ReactMouseEvent } from "react";
import { Menu, X } from "lucide-react";
import { navigate, spaClick } from "./publicApi";
import BrandMark from "./Brand";
import type { TFunc } from "./i18n";
import type { Lang, PublicConfig } from "./publicTypes";

interface LangProps {
  lang: Lang;
  setLang: (lang: Lang) => void;
  t: TFunc;
}

const NAV_LINKS = [
  { href: "/", key: "nav.screen" },
  { href: "/workspace", key: "nav.workspace" },
  { href: "/radar", key: "nav.radar" },
  { href: "/werkwijze", key: "nav.how" },
  { href: "/waarom-gratis", key: "nav.why" },
  { href: "/toegang", key: "nav.pricing" },
] as const;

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

export function Brand({ t, onClick, inverted = false }: { t: TFunc; onClick?: () => void; inverted?: boolean }) {
  const goHome = (e: ReactMouseEvent) => {
    e.preventDefault();
    if (onClick) onClick();
    if (window.location.pathname === "/" && !window.location.search) {
      if (window.location.hash) window.history.replaceState({}, "", "/");
      window.scrollTo({ top: 0, behavior: "smooth" });
    } else {
      navigate("/");
    }
  };
  return (
    <a className="site-brand" href="/" onClick={goHome}>
      <BrandMark className="site-brand-mark" size={36} inverted={inverted} />
      <span className="site-brand-copy">
        <span className="site-brand-name serif">Praes</span>
        <span className="site-brand-sub">{t("footer.tagline")}</span>
      </span>
    </a>
  );
}

function isActivePath(href: string): boolean {
  const p = window.location.pathname;
  if (href === "/") return p === "/";
  if (href === "/radar") return p === "/radar" || p.startsWith("/radar/");
  if (href === "/workspace") return p === "/workspace" || p.startsWith("/workspace/");
  return p === href || p.startsWith(`${href}/`);
}

interface HeaderProps extends LangProps {
  config: PublicConfig | null;
}

export function SiteHeader({ lang, setLang, t, config }: HeaderProps) {
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  const closeAnd = (to: string) => (e: ReactMouseEvent) => {
    setOpen(false);
    spaClick(to)(e);
  };

  const heroScroll = () => {
    document.getElementById("search")?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  const startScreening = (e: ReactMouseEvent) => {
    if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0) return;
    e.preventDefault();
    setOpen(false);
    const go = () => {
      heroScroll();
      window.dispatchEvent(new Event("praes:focus-search"));
    };
    if (window.location.pathname === "/") {
      go();
    } else {
      navigate("/");
      window.setTimeout(go, 80);
    }
  };

  return (
    <header className="site-header">
      <div className="site-container site-header-inner">
        <Brand t={t} onClick={() => setOpen(false)} />
        <nav className="site-nav" aria-label="Hoofdnavigatie">
          {NAV_LINKS.map((l) => (
            <a
              key={l.href}
              href={l.href}
              className={isActivePath(l.href) ? "active" : ""}
              aria-current={isActivePath(l.href) ? "page" : undefined}
              onClick={closeAnd(l.href)}
            >
              {t(l.key)}
            </a>
          ))}
        </nav>
        <div className="site-header-actions">
          <LangToggle lang={lang} setLang={setLang} t={t} />
          <a className="site-header-workspace" href="/" onClick={startScreening}>
            {t("nav.start")}
          </a>
          <button
            type="button"
            className="site-menu-btn"
            aria-expanded={open}
            aria-controls="mobile-nav"
            aria-label={open ? t("nav.close") : t("nav.menu")}
            onClick={() => setOpen((v) => !v)}
          >
            {open ? <X size={19} /> : <Menu size={19} />}
          </button>
        </div>
      </div>
      {open && (
        <>
          <div className="mobile-nav-backdrop" onClick={() => setOpen(false)} />
          <nav id="mobile-nav" className="mobile-nav" aria-label="Mobiele navigatie">
            {NAV_LINKS.map((l) => (
              <a
                key={l.href}
                href={l.href}
                className={isActivePath(l.href) ? "active" : ""}
                onClick={closeAnd(l.href)}
              >
                {t(l.key)}
              </a>
            ))}
            <a className="mobile-nav-workspace" href="/" onClick={startScreening}>
              {t("nav.start")} <span aria-hidden="true">→</span>
            </a>
          </nav>
        </>
      )}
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
            {NAV_LINKS.map((l) => (
              <a key={l.href} href={l.href} onClick={spaClick(l.href)}>
                {t(l.key)}
              </a>
            ))}
            {config?.pro_kit_url && (
              <a href={config.pro_kit_url} target="_blank" rel="noopener noreferrer">
                {t("footer.prokit")} ↗
              </a>
            )}
          </div>
          <div className="footer-col">
            <h4>{t("footer.more")}</h4>
            <a href="https://www.linkedin.com/in/kristofgb/" target="_blank" rel="noopener noreferrer">
              {t("footer.linkedin")} ↗
            </a>
            <a href="https://keltes.com/" target="_blank" rel="noopener noreferrer">
              {t("footer.keltes")} ↗
            </a>
            <a href="https://mailyen.com/" target="_blank" rel="noopener noreferrer">
              {t("footer.mailyen")} ↗
            </a>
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
