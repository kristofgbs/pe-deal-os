import { useState, useEffect, useCallback, type ElementType } from "react";
import { LayoutDashboard, Mail, ShieldCheck, Activity, X, Lock } from "lucide-react";
import DashboardTab from "./components/DashboardTab";
import ChatTab from "./components/ChatTab";
import ApprovalTab from "./components/ApprovalTab";
import OpsAuditTab from "./components/OpsAuditTab";
import LoginScreen from "./components/LoginScreen";
import BrandMark from "./Brand";
import { api } from "./api";
import { navigate, spaClick } from "./publicApi";
import type { Deal } from "./types";

type TabId = "dashboard" | "chat" | "approvals" | "ops";

const TAB_PATHS: Record<TabId, string> = {
  dashboard: "/workspace",
  chat: "/workspace/chat",
  approvals: "/workspace/approvals",
  ops: "/workspace/ops",
};

function tabFromPath(path: string): TabId {
  if (path.startsWith("/workspace/chat")) return "chat";
  if (path.startsWith("/workspace/approvals")) return "approvals";
  if (path.startsWith("/workspace/ops")) return "ops";
  return "dashboard";
}

const TABS: { id: TabId; label: string; icon: ElementType }[] = [
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { id: "chat", label: "Chat", icon: Activity },
  { id: "approvals", label: "Approvals", icon: Mail },
  { id: "ops", label: "Ops & Audit", icon: ShieldCheck },
];

export default function App({ path = "/workspace" }: { path?: string }) {
  // Start locked-off until /api/auth/status answers, so no API call fires before login.
  const [auth, setAuth] = useState({ loading: true, required: false, authed: false });
  const tab = tabFromPath(path);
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

  // Who am I? (access code may or may not be enabled)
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

  // Any 401 from the API sends the app back to the access screen.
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

  // keep header counters fresh when switching tabs
  useEffect(() => {
    if (auth.authed) refreshHeader();
  }, [tab, auth.authed, refreshHeader]);

  // Load the full deal (documents, contacts, audit trail) before opening the drawer.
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
    setDashVersion((v) => v + 1); // refresh the dashboard behind the drawer
    refreshHeader();
  }, [refreshHeader]);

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

  if (auth.loading) {
    return (
      <div className="login-splash">
        <BrandMark size={44} inverted />
        <span>Praes</span>
      </div>
    );
  }

  if (auth.required && !auth.authed) {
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
    <div className="app">
      <header className="app-header">
        <a className="brand" href="/" onClick={spaClick("/")} title="Back to Praes">
          <BrandMark className="brand-mark" size={36} inverted />
          <div>
            <div className="brand-text">Praes</div>
            <div className="brand-sub">Deal workspace</div>
          </div>
        </a>
        <div className="header-right">
          <div className={`mock-badge ${mockMode ? "" : "live"}`}>
            <span className="dot"></span>
            {mockMode ? "Demo mode" : "Live"}
          </div>
          {pendingCount > 0 && (
            <button
              className="pending-pill"
              onClick={() => navigate(TAB_PATHS.approvals)}
              title="Open approval inbox"
            >
              <span className="dot"></span>
              {pendingCount} pending approval{pendingCount === 1 ? "" : "s"}
            </button>
          )}
          {auth.required && (
            <button className="lock-btn" onClick={lockSession} title="Lock this workspace">
              <Lock size={12} /> Lock
            </button>
          )}
        </div>
      </header>

      <div className="app-main">
        <nav className="tabs" aria-label="Workspace navigation">
          {TABS.map((t) => {
            const Icon = t.icon;
            const active = tab === t.id;
            return (
              <a
                key={t.id}
                href={TAB_PATHS[t.id]}
                aria-current={active ? "page" : undefined}
                className={`tab ${active ? "active" : ""}`}
                onClick={spaClick(TAB_PATHS[t.id])}
              >
                <Icon size={14} /> {t.label}
              </a>
            );
          })}
          <a className="tab tab-home" href="/" onClick={spaClick("/")}>
            ← Praes
          </a>
        </nav>

        <main className="app-body">
          {tab === "dashboard" && (
            <DashboardTab
              key={dashVersion}
              openDrawer={openDrawer}
              onChanged={refreshHeader}
            />
          )}
          {tab === "chat" && <ChatTab />}
          {tab === "approvals" && <ApprovalTab onChanged={refreshHeader} />}
          {tab === "ops" && <OpsAuditTab onChanged={refreshHeader} />}
        </main>
      </div>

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
              <button className="drawer-close" onClick={closeDrawer} aria-label="Close deal detail">
                <X size={20} />
              </button>
            </div>
            <div className="drawer-body">
              <DashboardTab
                deal={drawerDeal}
                inDrawer={true}
                onRefresh={refreshDrawer}
                onChanged={refreshHeader}
              />
            </div>
          </aside>
        </>
      )}
    </div>
  );
}
