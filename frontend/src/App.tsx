import { useEffect, useState } from "react";
import { LogIn, Scale, ShieldCheck, Sparkles, UserPlus } from "lucide-react";
import { AdminConsole } from "./components/AdminConsole";
import { AuthModal, DEMO_ACCOUNTS } from "./components/AuthModal";
import { EngagementsWorkspace } from "./components/EngagementsWorkspace";
import { NgoComplianceWorkspace } from "./components/NgoComplianceWorkspace";
import { NgoPublicProfileModal } from "./components/NgoPublicProfileModal";
import { NgoSearchView } from "./components/NgoSearchView";
import { RequestEngagementModal } from "./components/RequestEngagementModal";
import { api, getStoredToken, setStoredToken } from "./lib/api";
import type {
  AuthResponse,
  EngagementItem,
  MetricSet,
  NGOSearchItem,
  Organization,
  User,
} from "./types/api";

type TabId = "search" | "engagements" | "vault" | "admin" | "metrics";

export function App() {
  const [activeTab, setActiveTab] = useState<TabId>("search");
  const [user, setUser] = useState<User | null>(null);
  const [org, setOrg] = useState<Organization | null>(null);
  const [engagements, setEngagements] = useState<EngagementItem[]>([]);
  const [metricSet, setMetricSet] = useState<MetricSet | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [quickLoginBusy, setQuickLoginBusy] = useState(false);

  const [authModalMode, setAuthModalMode] = useState<
    "login" | "register" | null
  >(null);
  const [selectedProfileOrgId, setSelectedProfileOrgId] = useState<
    string | null
  >(null);
  const [engageTargetNgo, setEngageTargetNgo] = useState<NGOSearchItem | null>(
    null
  );

  const isVerifierOrMod =
    user?.role === "PLATFORM_VERIFIER" || user?.role === "MODERATOR";
  const showVault =
    user !== null &&
    (user.role === "NGO_ADMIN" ||
      user.role === "NGO_USER" ||
      user.role === "COMPANY_ADMIN" ||
      user.role === "CSR_MANAGER");

  async function refreshUserContext() {
    if (!getStoredToken()) return;
    try {
      const engList = await api.listEngagements();
      setEngagements(engList);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load engagements");
    }
  }

  useEffect(() => {
    api
      .getMetricSet("1.0.0")
      .then(setMetricSet)
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Failed to load metrics")
      );

    if (getStoredToken()) {
      api
        .me()
        .then((res) => {
          setUser(res.user);
          setOrg(res.organization);
          return refreshUserContext();
        })
        .catch(() => {
          setStoredToken(null);
        });
    }
  }, []);

  async function handleAuthenticated(res: AuthResponse) {
    setStoredToken(res.access_token);
    setUser(res.user);
    setOrg(res.organization);
    setError(null);
    await refreshUserContext();
  }

  async function handleQuickDemoLogin(email: string) {
    setQuickLoginBusy(true);
    setError(null);
    try {
      const res = await api.login(email, "Demo@1234");
      await handleAuthenticated(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Demo login failed");
    } finally {
      setQuickLoginBusy(false);
    }
  }

  function handleLogout() {
    setStoredToken(null);
    setUser(null);
    setOrg(null);
    setEngagements([]);
    setActiveTab("search");
  }

  const navTabs: Array<[TabId, string]> = [
    ["search", "NGO Discovery & Search"],
    ["engagements", "Engagements & Evidence"],
    ...(showVault ? ([["vault", "Profile & Compliance Vault"]] as Array<[TabId, string]>) : []),
    ...(isVerifierOrMod
      ? ([["admin", "Verifier & Moderator Console"]] as Array<[TabId, string]>)
      : []),
    ["metrics", "MetricSet v1.0.0"],
  ];

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-600 text-white">
              <ShieldCheck className="h-6 w-6" />
            </div>
            <div>
              <h1 className="text-lg font-bold tracking-tight text-slate-900">
                CSRseVikaas
              </h1>
              <p className="text-xs text-slate-500">
                Verified CSR–NGO Track Record &amp; Evidence Platform
              </p>
            </div>
          </div>

          {user ? (
            <div className="flex flex-wrap items-center gap-3">
              <div className="text-right">
                <div className="text-sm font-medium text-slate-900">
                  {user.full_name}
                </div>
                <div className="text-xs text-slate-500">
                  {org?.name} ({org?.verification_status}) ·{" "}
                  <span className="rounded bg-brand-50 px-1.5 py-0.5 font-mono text-brand-700">
                    {user.role}
                  </span>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setAuthModalMode("login")}
                className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
              >
                Switch Account
              </button>
              <button
                type="button"
                onClick={handleLogout}
                className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
              >
                Sign out
              </button>
            </div>
          ) : (
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setAuthModalMode("login")}
                className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-brand-700"
              >
                <LogIn className="h-3.5 w-3.5" />
                Sign In
              </button>
              <button
                type="button"
                onClick={() => setAuthModalMode("register")}
                className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100"
              >
                <UserPlus className="h-3.5 w-3.5" />
                Register Org
              </button>
            </div>
          )}
        </div>

        {!user && (
          <div className="border-t border-slate-100 bg-slate-50/80">
            <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-2 px-6 py-2 text-xs">
              <span className="font-semibold text-slate-500">
                1-Click Demo Login:
              </span>
              {DEMO_ACCOUNTS.map((acct) => (
                <button
                  key={acct.email}
                  type="button"
                  disabled={quickLoginBusy}
                  onClick={() => void handleQuickDemoLogin(acct.email)}
                  className="rounded-md border border-slate-200 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:border-brand-500 hover:text-brand-700 disabled:opacity-50"
                >
                  {acct.label}
                </button>
              ))}
            </div>
          </div>
        )}

        <nav className="mx-auto flex max-w-6xl gap-6 overflow-x-auto px-6 text-sm font-medium">
          {navTabs.map(([id, label]) => (
            <button
              key={id}
              type="button"
              onClick={() => setActiveTab(id)}
              className={`whitespace-nowrap border-b-2 py-3 transition ${
                activeTab === id
                  ? "border-brand-600 text-brand-700"
                  : "border-transparent text-slate-500 hover:text-slate-800"
              }`}
            >
              {label}
            </button>
          ))}
        </nav>
      </header>

      <main className="mx-auto max-w-6xl px-6 py-8">
        {error && (
          <div className="mb-6 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
            {error}
          </div>
        )}

        {activeTab === "search" && (
          <NgoSearchView
            currentUser={user}
            onSelectProfile={(ngoId) => setSelectedProfileOrgId(ngoId)}
            onRequestEngagement={(ngo) => setEngageTargetNgo(ngo)}
            onPromptLogin={() => setAuthModalMode("login")}
          />
        )}

        {activeTab === "engagements" && (
          <EngagementsWorkspace
            currentUser={user}
            metricSet={metricSet}
            engagements={engagements}
            onRefresh={refreshUserContext}
            onPromptLogin={() => setAuthModalMode("login")}
          />
        )}

        {activeTab === "vault" && user && (
          <NgoComplianceWorkspace
            currentUser={user}
            currentOrg={org}
            onUpdated={refreshUserContext}
          />
        )}

        {activeTab === "admin" && isVerifierOrMod && (
          <AdminConsole onDataChanged={refreshUserContext} />
        )}

        {activeTab === "metrics" && metricSet && (
          <section className="space-y-6">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-xl font-semibold text-slate-900">
                  MetricSet v{metricSet.version}
                </h2>
                <p className="text-sm text-slate-500">{metricSet.change_log}</p>
              </div>
              <span className="inline-flex items-center gap-1 rounded-full bg-slate-200 px-3 py-1 text-xs font-medium text-slate-700">
                <Scale className="h-3.5 w-3.5" />
                Effective {metricSet.effective_date}
              </span>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5">
              <h3 className="text-sm font-semibold text-slate-900">
                A. Core Metrics (60% Weight — All Projects)
              </h3>
              <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {Object.entries(metricSet.core_metrics).map(([key, m]) => (
                  <div
                    key={key}
                    className="rounded-lg border border-slate-200 bg-slate-50 p-3"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-mono text-xs text-brand-700">
                        {key}
                      </span>
                      <span className="rounded bg-brand-100 px-2 py-0.5 text-xs font-semibold text-brand-700">
                        {(m.weight * 100).toFixed(0)}%
                      </span>
                    </div>
                    <div className="mt-1 text-sm font-medium text-slate-900">
                      {m.label}
                    </div>
                    {m.anchor_5 && (
                      <div className="mt-1 text-xs text-slate-500">
                        5 = {m.anchor_5}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>

            <div className="grid gap-5 md:grid-cols-2">
              {Object.entries(metricSet.sector_modules).map(([sector, items]) => (
                <div
                  key={sector}
                  className="rounded-xl border border-slate-200 bg-white p-5"
                >
                  <h3 className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                    <Sparkles className="h-4 w-4 text-brand-600" />
                    B. Sector Module: {sector} (40% Weight)
                  </h3>
                  <div className="mt-4 space-y-2.5">
                    {Object.entries(items).map(([key, m]) => (
                      <div
                        key={key}
                        className="rounded-lg border border-slate-200 bg-slate-50 p-3"
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-mono text-xs text-brand-700">
                            {key}
                          </span>
                          <span className="rounded bg-slate-200 px-2 py-0.5 text-xs font-semibold text-slate-700">
                            {(m.weight * 100).toFixed(0)}%
                          </span>
                        </div>
                        <div className="mt-1 text-sm font-medium text-slate-900">
                          {m.label}
                        </div>
                        {m.description && (
                          <p className="mt-0.5 text-xs text-slate-500">
                            {m.description}
                          </p>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </section>
        )}
      </main>

      {authModalMode && (
        <AuthModal
          initialMode={authModalMode}
          onClose={() => setAuthModalMode(null)}
          onAuthenticated={(res) => void handleAuthenticated(res)}
        />
      )}

      {selectedProfileOrgId && (
        <NgoPublicProfileModal
          ngoOrgId={selectedProfileOrgId}
          currentUser={user}
          onClose={() => setSelectedProfileOrgId(null)}
        />
      )}

      {engageTargetNgo && (
        <RequestEngagementModal
          ngo={engageTargetNgo}
          onClose={() => setEngageTargetNgo(null)}
          onCreated={async () => {
            await refreshUserContext();
            setActiveTab("engagements");
          }}
        />
      )}
    </div>
  );
}

export default App;
