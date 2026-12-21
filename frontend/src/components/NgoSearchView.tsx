import { useEffect, useState } from "react";
import {
  CheckCircle2,
  Clock,
  Eye,
  FileCheck2,
  Handshake,
  Lock,
  MapPin,
  RotateCcw,
  Search,
} from "lucide-react";
import { api } from "../lib/api";
import type {
  NGOSearchItem,
  NGOSearchParams,
  SectorType,
  User,
} from "../types/api";

interface NgoSearchViewProps {
  currentUser: User | null;
  onSelectProfile: (ngoOrgId: string) => void;
  onRequestEngagement: (ngo: NGOSearchItem) => void;
  onPromptLogin: () => void;
}

function formatInr(amount: number): string {
  if (amount >= 10000000) return `₹${(amount / 10000000).toFixed(2)} Cr`;
  if (amount >= 100000) return `₹${(amount / 100000).toFixed(1)} L`;
  return `₹${amount.toLocaleString("en-IN")}`;
}

export function NgoSearchView({
  currentUser,
  onSelectProfile,
  onRequestEngagement,
  onPromptLogin,
}: NgoSearchViewProps) {
  const [sector, setSector] = useState<SectorType | "">("");
  const [stateFilter, setStateFilter] = useState("");
  const [districtFilter, setDistrictFilter] = useState("");
  const [minBudget, setMinBudget] = useState("");
  const [maxBudget, setMaxBudget] = useState("");
  const [verifiedOnly, setVerifiedOnly] = useState(false);

  const [results, setResults] = useState<NGOSearchItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const canRequestEngagement =
    currentUser?.role === "COMPANY_ADMIN" ||
    currentUser?.role === "CSR_MANAGER";

  async function runSearch(override?: NGOSearchParams) {
    setLoading(true);
    setError(null);
    try {
      const params: NGOSearchParams = override ?? {
        sector: sector || undefined,
        state: stateFilter || undefined,
        district: districtFilter || undefined,
        min_budget: minBudget ? Number(minBudget) : undefined,
        max_budget: maxBudget ? Number(maxBudget) : undefined,
        verified_only: verifiedOnly,
      };
      const rows = await api.searchNgos(params);
      setResults(rows);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to search NGOs");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void runSearch({});
  }, [currentUser?.id]);

  function handleReset() {
    setSector("");
    setStateFilter("");
    setDistrictFilter("");
    setMinBudget("");
    setMaxBudget("");
    setVerifiedOnly(false);
    void runSearch({});
  }

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">
            NGO Discovery &amp; Live Fit Ranking
          </h2>
          <p className="text-sm text-slate-500">
            Separates verified compliance <strong>Trust</strong>, Bayesian{" "}
            <strong>Performance</strong>, and query-specific{" "}
            <strong>Fit %</strong> (Sector 40% · Geography 35% · Budget 25%).
          </p>
        </div>
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          void runSearch();
        }}
        className="grid gap-3 rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:grid-cols-2 lg:grid-cols-6"
      >
        <div>
          <label className="block text-[11px] font-medium text-slate-600">
            Sector
          </label>
          <select
            value={sector}
            onChange={(e) => setSector(e.target.value as SectorType | "")}
            className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
          >
            <option value="">All Sectors</option>
            <option value="WATER">WATER</option>
            <option value="EDUCATION">EDUCATION</option>
          </select>
        </div>

        <div>
          <label className="block text-[11px] font-medium text-slate-600">
            State
          </label>
          <input
            type="text"
            value={stateFilter}
            onChange={(e) => setStateFilter(e.target.value)}
            placeholder="e.g. Rajasthan"
            className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
          />
        </div>

        <div>
          <label className="block text-[11px] font-medium text-slate-600">
            District
          </label>
          <input
            type="text"
            value={districtFilter}
            onChange={(e) => setDistrictFilter(e.target.value)}
            placeholder="e.g. Jaipur"
            className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
          />
        </div>

        <div>
          <label className="block text-[11px] font-medium text-slate-600">
            Min Budget (INR)
          </label>
          <input
            type="number"
            min={0}
            value={minBudget}
            onChange={(e) => setMinBudget(e.target.value)}
            placeholder="e.g. 1500000"
            className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
          />
        </div>

        <div>
          <label className="block text-[11px] font-medium text-slate-600">
            Max Budget (INR)
          </label>
          <input
            type="number"
            min={0}
            value={maxBudget}
            onChange={(e) => setMaxBudget(e.target.value)}
            placeholder="e.g. 5000000"
            className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
          />
        </div>

        <div className="flex flex-col justify-between gap-2">
          <label className="flex items-center gap-2 text-xs font-medium text-slate-700">
            <input
              type="checkbox"
              checked={verifiedOnly}
              onChange={(e) => setVerifiedOnly(e.target.checked)}
              className="rounded border-slate-300 text-brand-600"
            />
            Verified NGOs only
          </label>
          <div className="flex gap-1.5">
            <button
              type="submit"
              disabled={loading}
              className="inline-flex flex-1 items-center justify-center gap-1 rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
            >
              <Search className="h-3.5 w-3.5" />
              {loading ? "Searching..." : "Search"}
            </button>
            <button
              type="button"
              onClick={handleReset}
              title="Reset filters"
              className="rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs text-slate-600 hover:bg-slate-100"
            >
              <RotateCcw className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </form>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-2.5 text-xs text-red-700">
          {error}
        </div>
      )}

      {results.length === 0 && !loading ? (
        <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
          No NGOs matched your current filters. Try broadening the geography or
          budget band.
        </div>
      ) : (
        <div className="grid gap-5 md:grid-cols-2 lg:grid-cols-3">
          {results.map((item) => {
            const { organization: o, profile: p } = item;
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
                      <p className="mt-2.5 line-clamp-3 text-sm text-slate-600">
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
                      <div className="mt-2 text-xs text-slate-500">
                        Budget band: {formatInr(p.min_budget_inr)} –{" "}
                        {formatInr(p.max_budget_inr)}
                      </div>
                    </>
                  )}
                </div>

                <div className="mt-4 space-y-3 border-t border-slate-100 pt-4">
                  <div className="grid grid-cols-3 gap-2 text-center">
                    <div className="rounded-lg bg-slate-50 p-2">
                      <div className="text-[11px] text-slate-500">Trust</div>
                      <div className="text-base font-bold text-slate-900">
                        {item.trust_score.toFixed(0)}
                        <span className="text-[10px] font-normal text-slate-400">
                          /100
                        </span>
                      </div>
                    </div>
                    <div className="rounded-lg bg-slate-50 p-2">
                      <div className="text-[11px] text-slate-500">
                        Perf{" "}
                        <span className="rounded bg-slate-200 px-1 text-[10px] font-semibold text-slate-700">
                          {item.confidence_level}
                        </span>
                      </div>
                      <div className="text-base font-bold text-brand-700">
                        {item.performance_score.toFixed(1)}
                      </div>
                    </div>
                    <div className="rounded-lg bg-brand-50 p-2">
                      <div className="text-[11px] text-brand-700">Fit %</div>
                      <div className="text-base font-bold text-brand-700">
                        {item.fit_score.toFixed(0)}%
                      </div>
                    </div>
                  </div>

                  <div className="flex items-center justify-between text-xs text-slate-500">
                    <span className="inline-flex items-center gap-1">
                      <FileCheck2 className="h-3.5 w-3.5" />
                      {item.approved_document_count} verified docs ·{" "}
                      {item.review_count} reviews
                    </span>
                    <span className="inline-flex items-center gap-1">
                      {item.active_engagement_count !== null ? (
                        `${item.active_engagement_count} active`
                      ) : (
                        <>
                          <Lock className="h-3 w-3" />
                          {item.active_engagement_visibility === "PRIVATE"
                            ? "Private"
                            : "Verified CSR"}
                        </>
                      )}
                    </span>
                  </div>

                  <div className="flex gap-2 pt-1">
                    <button
                      type="button"
                      onClick={() => onSelectProfile(o.id)}
                      className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      <Eye className="h-3.5 w-3.5" />
                      Trust Profile
                    </button>
                    {canRequestEngagement ? (
                      <button
                        type="button"
                        onClick={() => onRequestEngagement(item)}
                        className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-700"
                      >
                        <Handshake className="h-3.5 w-3.5" />
                        Engage
                      </button>
                    ) : !currentUser ? (
                      <button
                        type="button"
                        onClick={onPromptLogin}
                        className="inline-flex flex-1 items-center justify-center gap-1 rounded-lg border border-brand-600 px-3 py-1.5 text-xs font-semibold text-brand-700 hover:bg-brand-50"
                      >
                        Sign in to Engage
                      </button>
                    ) : null}
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </section>
  );
}
