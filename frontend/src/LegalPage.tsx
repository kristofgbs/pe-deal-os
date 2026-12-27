import { useEffect, useMemo, useState } from "react";
import { ChevronLeft } from "lucide-react";
import { publicApi, spaClick } from "./publicApi";
import { makeT } from "./i18n";
import type { Lang, PublicConfig, PublicLegal } from "./publicTypes";
import { privacyDoc, termsDoc } from "./legalContent";

const EMPTY_LEGAL: PublicLegal = {
  company_legal_name: "",
  company_vat: "",
  company_address: "",
  support_email: "",
};
import { PageShell } from "./SiteChrome";

interface Props {
  kind: "privacy" | "terms";
  lang: Lang;
  setLang: (lang: Lang) => void;
}

export default function LegalPage({ kind, lang, setLang }: Props) {
  const t = useMemo(() => makeT(lang), [lang]);
  const [config, setConfig] = useState<PublicConfig | null>(null);

  useEffect(() => {
    publicApi.config().then(setConfig).catch(() => undefined);
  }, []);

  const legal: PublicLegal = config?.legal || EMPTY_LEGAL;
  const doc = kind === "privacy" ? privacyDoc(lang, legal) : termsDoc(lang, legal);

  return (
    <PageShell lang={lang} setLang={setLang} t={t} config={config}>
      <section className="legal-page">
        <div className="site-container legal-container">
          <a className="back-link" href="/" onClick={spaClick("/")}>
            <ChevronLeft size={15} /> KMO Overname-Radar
          </a>
          <div className="overline"><span className="rule" /> {t(kind === "privacy" ? "footer.privacy" : "footer.terms")}</div>
          <h1 className="serif legal-title">{doc.title}</h1>
          <p className="legal-updated">{doc.updated}</p>
          <p className="legal-intro">{doc.intro}</p>
          {doc.sections.map((s) => (
            <section className="legal-section" key={s.h}>
              <h2 className="serif">{s.h}</h2>
              {s.p.map((p, i) => (
                <p key={i}>{p}</p>
              ))}
            </section>
          ))}
        </div>
      </section>
    </PageShell>
  );
}
