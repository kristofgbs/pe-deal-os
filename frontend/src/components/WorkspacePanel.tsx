import { useState, useEffect, useCallback, type ElementType } from "react";
import { LayoutDashboard, Mail, ShieldCheck, Activity, X, Lock, Loader2 } from "lucide-react";
import DashboardTab from "./DashboardTab";
import ChatTab from "./ChatTab";
import ApprovalTab from "./ApprovalTab";
import OpsAuditTab from "./OpsAuditTab";
import LoginScreen from "./LoginScreen";
import BrandMark from "../Brand";
import { api } from "../api";
import { navigate, spaClick } from "../publicApi";
import type { Deal } from "../types";

export type WorkspaceTab = "dashboard" | "chat" | "approvals" | "ops";

export const WORKSPACE_TAB_PATHS: Record<WorkspaceTab, string> = {
  dashboard: "/workspace",
  chat: "/workspace/chat",
  approvals: "/workspace/approvals",
  ops: "/workspace/ops",
};

export function workspaceTabFromPath(path: string): WorkspaceTab {
  if (path.startsWith("/workspace/chat")) return "chat";
  if (path.startsWith("/workspace/approvals")) return "approvals";
  if (path.startsWith("/workspace/ops")) return "ops";
  return "dashboard";
}

const TABS: { id: WorkspaceTab; label: string; icon: ElementType }[] = [
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { id: "chat", label: "Chat", icon: Activity },
  { id: "approvals", label: "Approvals", icon: Mail },
  { id: "ops", label: "Ops & Audit", icon: ShieldCheck },
];

interface Props {
  /** Embedded renders in-page tabs on the home screen; route keeps URL-based tabs. */
  mode?: "embedded" | "route";
  tab?: WorkspaceTab;
  onChanged?: () => void;
}

export default function WorkspacePanel({ mode = "route", tab: routeTab, onChanged }: Props) {
  // Start locked-off until /api/auth/status answers, so no API call fires before login.
  const [auth, setAuth] = useState({ loading: true, required: false, authed: false });
  const [embeddedTab, setEmbeddedTab] = useState<WorkspaceTab>("dashboard");
  const tab = mode === "embedded" ? embeddedTab : routeTab || "dashboard";
  const [mockMode, setMockMode] = useState<boolean>(true);
  const [pendingCount, setPendingCount] = useState<number>(0);
  const [drawerDeal, setDrawerDeal] = useState<Deal | null>(null);
  const [dashVersion, setDashVersion] = useState(0);

  const refreshHeader = useCallback(async () => {
    try {
      const health = await api.health();
      setMockMode(!!health.mock_mode);
      const stats = await api.stats();
      setPendingCount(stats?.pending_approvals ?? 0);
    } catch {
      // offline — keep the current values
    }
  }, []);

  useEffect(() => {
    api
      .authStatus()
      .then((st) =>
        setAuth({
          loading: false,
          required: st.auth_required,
          authed: !st.auth_required || st.authenticated,
        })
      )
      .catch(() => setAuth({ loading: false, required: false, authed: true }));
  }, []);

  useEffect(() => {
    const onUnauthorized = () => setAuth((a) => ({ ...a, authed: false }));
    window.addEventListener("pe:unauthorized", onUnauthorized);
    return () => window.removeEventListener("pe:unauthorized", onUnauthorized);
  }, []);

  useEffect(() => {
    if (!auth.authed) return;
    refreshHeader();
    const iv = setInterval(refreshHeader, 15000);
    return () => clearInterval(iv);
  }, [auth.authed, refreshHeader]);

  useEffect(() => {
    if (auth.authed) refreshHeader();
  }, [tab, auth.authed, refreshHeader]);

  const openDrawer = useCallback(async (deal: Deal) => {
    try {
      setDrawerDeal(await api.getDeal(deal.id));
    } catch {
      setDrawerDeal(deal);
    }
  }, []);

  const refreshDrawer = useCallback(async () => {
    if (!drawerDeal) return;
    try {
      setDrawerDeal(await api.getDeal(drawerDeal.id));
    } catch {
      // keep showing the current version
    }
  }, [drawerDeal]);

  const closeDrawer = useCallback(() => {
    setDrawerDeal(null);
    setDashVersion((v) => v + 1);
    refreshHeader();
    onChanged?.();
  }, [refreshHeader, onChanged]);

  const lockSession = useCallback(async () => {
    try {
      await api.logout();
    } catch {
      // ignore — the session is locked client-side either way
    }
    setDrawerDeal(null);
    setAuth((a) => ({ ...a, authed: false }));
  }, []);

  useEffect(() => {
    if (!drawerDeal) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") closeDrawer();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [drawerDeal, closeDrawer]);

  const goToTab = (id: WorkspaceTab) => {
    if (mode === "embedded") setEmbeddedTab(id);
    else navigate(WORKSPACE_TAB_PATHS[id]);
  };

  if (auth.loading) {
    return (
      <div className="workspace-panel workspace-loading">
        <Loader2 size={18} className="spin" />
        <span>Workspace</span>
      </div>
    );
  }

  if (auth.required && !auth.authed) {
    if (mode === "route") {
      return (
        <LoginScreen
          onSuccess={() => {
            setAuth((a) => ({ ...a, authed: true }));
            refreshHeader();
          }}
        />
      );
    }
    return (
      <div className="workspace-panel workspace-locked">
        <BrandMark size={34} inverted />
        <div>
          <strong>Werkruimte beveiligd</strong>
          <span>Meld je aan om de werkruimte te openen.</span>
        </div>
        <a className="btn primary" href="/workspace">Aanmelden</a>
      </div>
    );
  }

  return (
    <div className={`workspace-panel ${mode === "embedded" ? "workspace-embedded" : "workspace-routed"}`}>
      <div className="workspace-bar">
        <nav className="tabs" aria-label="Workspace navigation">
          {TABS.map((t) => {
            const Icon = t.icon;
            const active = tab === t.id;
            if (mode === "embedded") {
              return (
                <button
                  key={t.id}
                  type="button"
                  className={`tab ${active ? "active" : ""}`}
                  aria-pressed={active}
                  onClick={() => setEmbeddedTab(t.id)}
                >
                  <Icon size={14} /> {t.label}
                </button>
              );
            }
            return (
              <a
                key={t.id}
                href={WORKSPACE_TAB_PATHS[t.id]}
                aria-current={active ? "page" : undefined}
                className={`tab ${active ? "active" : ""}`}
                onClick={spaClick(WORKSPACE_TAB_PATHS[t.id])}
              >
                <Icon size={14} /> {t.label}
              </a>
            );
          })}
        </nav>
        <div className="workspace-status">
          <div className={`mock-badge ${mockMode ? "" : "live"}`}>
            <span className="dot"></span>
            {mockMode ? "Demo mode" : "Live"}
          </div>
          {pendingCount > 0 && (
            <button
              type="button"
              className="pending-pill"
              onClick={() => goToTab("approvals")}
              title="Open approval inbox"
            >
              <span className="dot"></span>
              {pendingCount} pending approval{pendingCount === 1 ? "" : "s"}
            </button>
          )}
          {auth.required && (
            <button type="button" className="lock-btn" onClick={lockSession} title="Lock this workspace">
              <Lock size={12} /> Lock
            </button>
          )}
        </div>
      </div>

      <main className="app-body">
        {tab === "dashboard" && (
          <DashboardTab
            key={dashVersion}
            openDrawer={openDrawer}
            onChanged={() => {
              refreshHeader();
              onChanged?.();
            }}
          />
        )}
        {tab === "chat" && <ChatTab />}
        {tab === "approvals" && (
          <ApprovalTab
            onChanged={() => {
              refreshHeader();
              onChanged?.();
            }}
          />
        )}
        {tab === "ops" && (
          <OpsAuditTab
            onChanged={() => {
              refreshHeader();
              onChanged?.();
            }}
          />
        )}
      </main>

      {drawerDeal && (
        <>
          <div className="drawer-backdrop" onClick={closeDrawer} />
          <aside
            className="drawer open"
            role="dialog"
            aria-label={`Deal detail — ${drawerDeal.company_name}`}
          >
            <div className="drawer-header">
              <div>
                <div className="drawer-eyebrow">Deal #{drawerDeal.id}</div>
                <div className="drawer-title">{drawerDeal.company_name}</div>
              </div>
              <button type="button" className="drawer-close" onClick={closeDrawer} aria-label="Close deal detail">
                <X size={20} />
              </button>
            </div>
            <div className="drawer-body">
              <DashboardTab
                deal={drawerDeal}
                inDrawer={true}
                onRefresh={refreshDrawer}
                onChanged={() => {
                  refreshHeader();
                  onChanged?.();
                }}
              />
            </div>
          </aside>
        </>
      )}
    </div>
  );
}
