import { useEffect, useState } from "react";
import {
  CheckCircle2,
  Clock,
  FileCheck2,
  Lock,
  MapPin,
  Scale,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { api, getStoredToken, setStoredToken } from "./lib/api";
import type {
  AuditChainVerify,
  AuditLogEntry,
  EngagementItem,
  MetricSet,
  NGOListItem,
  Organization,
  User,
} from "./types/api";

type TabId = "directory" | "engagements" | "metrics" | "audit";

function formatInr(amount: number): string {
  if (amount >= 10000000) return `₹${(amount / 10000000).toFixed(2)} Cr`;
  if (amount >= 100000) return `₹${(amount / 100000).toFixed(1)} L`;
  return `₹${amount.toLocaleString("en-IN")}`;
}

export function App() {
  const [activeTab, setActiveTab] = useState<TabId>("directory");
  const [user, setUser] = useState<User | null>(null);
  const [org, setOrg] = useState<Organization | null>(null);
  const [ngos, setNgos] = useState<NGOListItem[]>([]);
  const [engagements, setEngagements] = useState<EngagementItem[]>([]);
  const [metricSet, setMetricSet] = useState<MetricSet | null>(null);
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);
  const [chainStatus, setChainStatus] = useState<AuditChainVerify | null>(null);
  const [sectorFilter, setSectorFilter] = useState<string>("");
  const [email, setEmail] = useState("csr@aravalli.example.com");
  const [password, setPassword] = useState("Demo@1234");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const isVerifier =
    user?.role === "PLATFORM_VERIFIER" || user?.role === "MODERATOR";

  async function loadPublicData(sector = sectorFilter) {
    try {
      const [ngoList, metrics] = await Promise.all([
        api.listNgos(sector ? { sector } : undefined),
        api.getMetricSet("1.0.0"),
      ]);
      setNgos(ngoList);
      setMetricSet(metrics);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load platform data");
    }
  }

  async function loadProtectedData(currentUser: User) {
    try {
      const engList = await api.listEngagements();
      setEngagements(engList);
      if (
        currentUser.role === "PLATFORM_VERIFIER" ||
        currentUser.role === "MODERATOR"
      ) {
        const [logs, verify] = await Promise.all([
          api.listAuditLogs(),
          api.verifyAuditChain(),
        ]);
        setAuditLogs(logs);
        setChainStatus(verify);
      } else {
        setAuditLogs([]);
        setChainStatus(null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load protected data");
    }
  }

  useEffect(() => {
    void loadPublicData("");
    if (getStoredToken()) {
      api
        .me()
        .then((res) => {
          setUser(res.user);
          setOrg(res.organization);
          return loadProtectedData(res.user);
        })
        .catch(() => {
          setStoredToken(null);
        });
    }
  }, []);

  async function handleLogin(loginEmail: string, loginPass: string) {
    setError(null);
    setLoading(true);
    try {
      const res = await api.login(loginEmail, loginPass);
      setStoredToken(res.access_token);
      setUser(res.user);
      setOrg(res.organization);
      await loadProtectedData(res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setLoading(false);
    }
  }

  function handleLogout() {
    setStoredToken(null);
    setUser(null);
    setOrg(null);
    setEngagements([]);
    setAuditLogs([]);
    setChainStatus(null);
    if (activeTab === "audit") setActiveTab("directory");
  }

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
            <div className="flex items-center gap-3">
              <div className="text-right">
                <div className="text-sm font-medium text-slate-900">
                  {user.full_name}
                </div>
                <div className="text-xs text-slate-500">
                  {org?.name} ·{" "}
                  <span className="rounded bg-brand-50 px-1.5 py-0.5 font-mono text-brand-700">
                    {user.role}
                  </span>
                </div>
              </div>
              <button
                onClick={handleLogout}
                className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100"
              >
                Sign out
              </button>
            </div>
          ) : (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void handleLogin(email, password);
              }}
              className="flex flex-wrap items-center gap-2"
            >
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="Email"
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Password"
                className="w-28 rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
              <button
                type="submit"
                disabled={loading}
                className="rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
              >
                {loading ? "Signing in..." : "Sign in"}
              </button>
              <button
                type="button"
                onClick={() => {
                  setEmail("admin@csrsevikaas.in");
                  setPassword("Demo@1234");
                  void handleLogin("admin@csrsevikaas.in", "Demo@1234");
                }}
                className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs text-slate-700 hover:bg-slate-100"
              >
                Demo Verifier
              </button>
            </form>
          )}
        </div>

        <nav className="mx-auto flex max-w-6xl gap-6 px-6 text-sm font-medium">
          {(
            [
              ["directory", "NGO Directory"],
              ["engagements", "Engagements & Milestones"],
              ["metrics", "MetricSet v1.0.0"],
              ...(isVerifier ? [["audit", "Audit Hash Chain"]] : []),
            ] as Array<[TabId, string]>
          ).map(([id, label]) => (
            <button
              key={id}
              onClick={() => setActiveTab(id)}
              className={`border-b-2 py-3 transition ${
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

        {activeTab === "directory" && (
          <section className="space-y-6">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <h2 className="text-xl font-semibold text-slate-900">
                  Registered Implementing Partners
                </h2>
                <p className="text-sm text-slate-500">
                  Deterministic Trust Score (0–100) separated from Bayesian-smoothed Performance Score.
                </p>
              </div>
              <div className="flex items-center gap-2">
                {["", "WATER", "EDUCATION"].map((sec) => (
                  <button
                    key={sec || "ALL"}
                    onClick={() => {
                      setSectorFilter(sec);
                      void loadPublicData(sec);
                    }}
                    className={`rounded-lg px-3 py-1.5 text-xs font-medium ${
                      sectorFilter === sec
                        ? "bg-brand-600 text-white"
                        : "border border-slate-300 bg-white text-slate-700 hover:bg-slate-100"
                    }`}
                  >
                    {sec || "All Sectors"}
                  </button>
                ))}
              </div>
            </div>

            <div className="grid gap-5 md:grid-cols-3">
              {ngos.map((item) => {
                const { organization: o, profile: p, latest_score: s } = item;
                const verified = o.verification_status === "VERIFIED";
                return (
                  <article
                    key={o.id}
                    className="flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
                  >
                    <div>
                      <div className="flex items-start justify-between gap-2">
                        <h3 className="text-base font-semibold text-slate-900">
                          {o.name}
                        </h3>
                        <span
                          className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium ${
                            verified
                              ? "bg-emerald-50 text-emerald-700"
                              : "bg-amber-50 text-amber-700"
                          }`}
                        >
                          {verified ? (
                            <CheckCircle2 className="h-3.5 w-3.5" />
                          ) : (
                            <Clock className="h-3.5 w-3.5" />
                          )}
                          {o.verification_status}
                        </span>
                      </div>
                      <p className="mt-1 font-mono text-xs text-slate-500">
                        DARPAN: {o.registration_cin_or_darpan}
                      </p>
                      {p && (
                        <>
                          <p className="mt-3 text-sm text-slate-600">
                            {p.summary}
                          </p>
                          <div className="mt-3 flex flex-wrap gap-1.5">
                            {p.sectors.map((sec) => (
                              <span
                                key={sec}
                                className="rounded-md bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700"
                              >
                                {sec}
                              </span>
                            ))}
                            {p.states_districts.map((loc, idx) => (
                              <span
                                key={idx}
                                className="inline-flex items-center gap-1 rounded-md bg-slate-100 px-2 py-0.5 text-xs text-slate-600"
                              >
                                <MapPin className="h-3 w-3" />
                                {loc.district}, {loc.state}
                              </span>
                            ))}
                          </div>
                        </>
                      )}
                    </div>

                    <div className="mt-5 border-t border-slate-100 pt-4">
                      {s ? (
                        <div className="grid grid-cols-2 gap-3 text-center">
                          <div className="rounded-lg bg-slate-50 p-2.5">
                            <div className="text-xs text-slate-500">
                              Trust Score
                            </div>
                            <div className="text-lg font-bold text-slate-900">
                              {s.trust_score.toFixed(0)}
                              <span className="text-xs font-normal text-slate-400">
                                /100
                              </span>
                            </div>
                          </div>
                          <div className="rounded-lg bg-slate-50 p-2.5">
                            <div className="text-xs text-slate-500">
                              Performance ({s.confidence_level})
                            </div>
                            <div className="text-lg font-bold text-brand-700">
                              {s.performance_score.toFixed(1)}
                              <span className="text-xs font-normal text-slate-400">
                                /100
                              </span>
                            </div>
                          </div>
                        </div>
                      ) : null}
                      <div className="mt-3 flex items-center justify-between text-xs text-slate-500">
                        <span className="inline-flex items-center gap-1">
                          <FileCheck2 className="h-3.5 w-3.5" />
                          {item.approved_document_count} verified docs
                        </span>
                        <span>
                          {s?.review_count ?? 0} engagement review
                          {(s?.review_count ?? 0) === 1 ? "" : "s"}
                        </span>
                      </div>
                    </div>
                  </article>
                );
              })}
            </div>
          </section>
        )}

        {activeTab === "engagements" && (
          <section className="space-y-5">
            <h2 className="text-xl font-semibold text-slate-900">
              Engagements &amp; Geotagged Milestones
            </h2>
            {!user ? (
              <div className="rounded-xl border border-slate-200 bg-white p-8 text-center">
                <Lock className="mx-auto h-8 w-8 text-slate-400" />
                <p className="mt-2 text-sm text-slate-600">
                  Sign in as Aravalli Engineering (`csr@aravalli.example.com`) or the Platform Verifier to inspect engagement milestones and geotagged evidence.
                </p>
              </div>
            ) : engagements.length === 0 ? (
              <p className="text-sm text-slate-500">No engagements visible for your organization.</p>
            ) : (
              engagements.map((eng) => (
                <div
                  key={eng.id}
                  className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
                >
                  <div className="flex flex-wrap items-start justify-between gap-4">
                    <div>
                      <span className="rounded-full bg-brand-50 px-2.5 py-0.5 text-xs font-semibold text-brand-700">
                        {eng.status}
                      </span>
                      <h3 className="mt-2 text-lg font-semibold text-slate-900">
                        {eng.title}
                      </h3>
                      <p className="text-sm text-slate-600">
                        {eng.company_name} → {eng.ngo_name} · {eng.district},{" "}
                        {eng.state} · {eng.sector}
                      </p>
                    </div>
                    <div className="text-right">
                      <div className="text-xs text-slate-500">Approved Budget</div>
                      <div className="text-lg font-bold text-slate-900">
                        {formatInr(eng.budget_inr)}
                      </div>
                    </div>
                  </div>

                  {eng.milestones.length > 0 && (
                    <div className="mt-5 space-y-3 border-t border-slate-100 pt-4">
                      <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                        Milestones ({eng.milestones.length})
                      </h4>
                      {eng.milestones.map((ms) => (
                        <div
                          key={ms.id}
                          className="rounded-lg border border-slate-200 bg-slate-50 p-4"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <div className="font-medium text-slate-900">
                              {ms.title}
                            </div>
                            <span
                              className={`rounded px-2 py-0.5 text-xs font-medium ${
                                ms.status === "APPROVED"
                                  ? "bg-emerald-100 text-emerald-800"
                                  : "bg-slate-200 text-slate-700"
                              }`}
                            >
                              {ms.status}
                            </span>
                          </div>
                          {ms.description && (
                            <p className="mt-1 text-xs text-slate-600">
                              {ms.description}
                            </p>
                          )}
                          <div className="mt-2 text-xs text-slate-500">
                            Due: {ms.due_date}
                          </div>
                          {ms.evidence_items.map((ev) => (
                            <div
                              key={ev.id}
                              className="mt-3 rounded border border-emerald-200 bg-white p-3 text-xs"
                            >
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <span className="font-medium text-emerald-700">
                                  Geotagged Evidence ({ev.capture_method}) ·{" "}
                                  {ev.verification_status}
                                </span>
                                <span className="font-mono text-slate-500">
                                  Lat {ev.latitude}, Lng {ev.longitude}
                                </span>
                              </div>
                              <div className="mt-1 truncate font-mono text-[11px] text-slate-400">
                                SHA-256: {ev.file_sha256}
                              </div>
                            </div>
                          ))}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ))
            )}
          </section>
        )}

        {activeTab === "metrics" && metricSet && (
          <section className="space-y-6">
            <div className="flex items-center justify-between">
              <div>
                <h2 className="text-xl font-semibold text-slate-900">
                  MetricSet v{metricSet.version}
                </h2>
                <p className="text-sm text-slate-500">
                  {metricSet.change_log}
                </p>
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

        {activeTab === "audit" && isVerifier && (
          <section className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <h2 className="text-xl font-semibold text-slate-900">
                  Append-Only Audit Hash Chain
                </h2>
                <p className="text-sm text-slate-500">
                  SHA-256 tamper-evident log of governance, verification, and engagement events.
                </p>
              </div>
              {chainStatus && (
                <div
                  className={`rounded-lg px-3.5 py-2 text-xs font-semibold ${
                    chainStatus.valid
                      ? "bg-emerald-50 text-emerald-700"
                      : "bg-red-50 text-red-700"
                  }`}
                >
                  {chainStatus.valid
                    ? `Chain Verified (${chainStatus.total_entries} entries)`
                    : `Chain Broken at #${chainStatus.broken_at_id}`}
                </div>
              )}
            </div>

            <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
              <table className="w-full text-left text-xs">
                <thead className="bg-slate-50 text-slate-500">
                  <tr>
                    <th className="px-4 py-3">ID</th>
                    <th className="px-4 py-3">Action</th>
                    <th className="px-4 py-3">Target</th>
                    <th className="px-4 py-3">Prev Hash</th>
                    <th className="px-4 py-3">Entry Hash</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {auditLogs.map((row) => (
                    <tr key={row.id}>
                      <td className="px-4 py-2.5 font-mono">{row.id}</td>
                      <td className="px-4 py-2.5 font-semibold text-slate-800">
                        {row.action}
                      </td>
                      <td className="px-4 py-2.5 font-mono text-slate-600">
                        {row.target_type}:{row.target_id.slice(0, 8)}
                      </td>
                      <td className="px-4 py-2.5 font-mono text-slate-400">
                        {row.prev_hash.slice(0, 14)}…
                      </td>
                      <td className="px-4 py-2.5 font-mono text-brand-700">
                        {row.entry_hash.slice(0, 14)}…
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        )}
      </main>
    </div>
  );
}

export default App;
