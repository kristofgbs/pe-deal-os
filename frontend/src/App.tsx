import { useEffect, useMemo, useState } from "react";
import { publicApi } from "./publicApi";
import { makeT } from "./i18n";
import type { Lang, PublicConfig } from "./publicTypes";
import { PageShell } from "./SiteChrome";
import WorkspacePanel, { workspaceTabFromPath, type WorkspaceTab } from "./components/WorkspacePanel";

interface Props {
  path?: string;
  lang: Lang;
  setLang: (lang: Lang) => void;
}

const TITLES: Record<WorkspaceTab, { nl: string; en: string }> = {
  dashboard: { nl: "Werkruimte", en: "Workspace" },
  chat: { nl: "Chat", en: "Chat" },
  approvals: { nl: "Approvals", en: "Approvals" },
  ops: { nl: "Ops & Audit", en: "Ops & Audit" },
};

const LEADS: Record<WorkspaceTab, { nl: string; en: string }> = {
  dashboard: {
    nl: "Pipeline, dossiers en activiteit in één overzicht.",
    en: "Pipeline, dossiers and activity in one view.",
  },
  chat: {
    nl: "Vraag naar deals, documenten en de audit trail.",
    en: "Ask about deals, documents and the audit trail.",
  },
  approvals: {
    nl: "Keur voorgestelde acties goed of wijs ze af.",
    en: "Approve or reject proposed actions.",
  },
  ops: {
    nl: "Portfolio-alerts, geplande taken en het volledige auditspoor.",
    en: "Portfolio alerts, scheduled jobs and the full audit trail.",
  },
};

export default function App({ path = "/workspace", lang, setLang }: Props) {
  const t = useMemo(() => makeT(lang), [lang]);
  const [config, setConfig] = useState<PublicConfig | null>(null);
  const tab = workspaceTabFromPath(path);

  useEffect(() => {
    publicApi.config().then(setConfig).catch(() => undefined);
  }, []);

  return (
    <PageShell lang={lang} setLang={setLang} t={t} config={config}>
      <section className="app-page">
        <div className="site-container">
          <div className="app-page-head">
            <div className="overline"><span className="rule-dot" /> {t("nav.workspace")}</div>
            <h1 className="serif app-page-title">{TITLES[tab][lang]}</h1>
            <p className="app-page-lead">{LEADS[tab][lang]}</p>
          </div>
          <WorkspacePanel mode="route" tab={tab} />
        </div>
      </section>
    </PageShell>
  );
}
