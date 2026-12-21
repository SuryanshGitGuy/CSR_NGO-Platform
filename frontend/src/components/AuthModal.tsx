import { useState } from "react";
import { Building2, LogIn, ShieldCheck, UserPlus, X } from "lucide-react";
import { api } from "../lib/api";
import type {
  AuthResponse,
  SectorType,
  VisibilityLevel,
} from "../types/api";

export const DEMO_ACCOUNTS: Array<{
  label: string;
  roleTag: string;
  email: string;
}> = [
  {
    label: "Platform Verifier",
    roleTag: "PLATFORM_VERIFIER",
    email: "admin@csrsevikaas.in",
  },
  {
    label: "Aravalli Engineering",
    roleTag: "COMPANY_ADMIN",
    email: "csr@aravalli.example.com",
  },
  {
    label: "JalDhara Foundation",
    roleTag: "NGO_ADMIN (WATER)",
    email: "ngo@jaldhara.example.org",
  },
  {
    label: "ShikshaSetu Trust",
    roleTag: "NGO_ADMIN (EDU)",
    email: "ngo@shikshasetu.example.org",
  },
  {
    label: "GramVikas Collective",
    roleTag: "NGO_ADMIN (PENDING)",
    email: "ngo@gramvikas.example.org",
  },
];

interface AuthModalProps {
  initialMode?: "login" | "register";
  onClose: () => void;
  onAuthenticated: (res: AuthResponse) => void;
}

export function AuthModal({
  initialMode = "login",
  onClose,
  onAuthenticated,
}: AuthModalProps) {
  const [mode, setMode] = useState<"login" | "register">(initialMode);
  const [email, setEmail] = useState("csr@aravalli.example.com");
  const [password, setPassword] = useState("Demo@1234");
  const [orgType, setOrgType] = useState<"COMPANY" | "NGO">("NGO");
  const [orgName, setOrgName] = useState("");
  const [regId, setRegId] = useState("");
  const [fullName, setFullName] = useState("");
  const [regEmail, setRegEmail] = useState("");
  const [regPassword, setRegPassword] = useState("");
  const [ngoSummary, setNgoSummary] = useState("");
  const [ngoSectors, setNgoSectors] = useState<SectorType[]>(["WATER"]);
  const [ngoState, setNgoState] = useState("Rajasthan");
  const [ngoDistrict, setNgoDistrict] = useState("Jaipur");
  const [minBudget, setMinBudget] = useState("1000000");
  const [maxBudget, setMaxBudget] = useState("5000000");
  const [visibility, setVisibility] =
    useState<VisibilityLevel>("VERIFIED_COMPANIES");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function doLogin(targetEmail: string, targetPass: string) {
    setError(null);
    setSubmitting(true);
    try {
      const res = await api.login(targetEmail, targetPass);
      onAuthenticated(res);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleRegister(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const res = await api.registerOrg({
        organization_name: orgName,
        org_type: orgType,
        registration_cin_or_darpan: regId,
        full_name: fullName,
        email: regEmail,
        password: regPassword,
        ngo_profile:
          orgType === "NGO"
            ? {
                summary: ngoSummary || undefined,
                sectors: ngoSectors.length > 0 ? ngoSectors : ["WATER"],
                schedule_vii_clauses: ngoSectors.map((s) =>
                  s === "WATER"
                    ? "(i) Making available safe drinking water & sanitation"
                    : "(ii) Promoting education"
                ),
                states_districts: [
                  {
                    state: ngoState.trim() || "Rajasthan",
                    district: ngoDistrict.trim() || "Jaipur",
                  },
                ],
                min_budget_inr: Number(minBudget) || 500000,
                max_budget_inr: Number(maxBudget) || 5000000,
                active_engagement_visibility: visibility,
              }
            : undefined,
      });
      onAuthenticated(res);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed");
    } finally {
      setSubmitting(false);
    }
  }

  function toggleSector(sec: SectorType) {
    setNgoSectors((prev) =>
      prev.includes(sec)
        ? prev.length > 1
          ? prev.filter((s) => s !== sec)
          : prev
        : [...prev, sec]
    );
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
      <div className="max-h-[90vh] w-full max-w-xl overflow-y-auto rounded-2xl bg-white p-6 shadow-xl">
        <div className="flex items-center justify-between border-b border-slate-100 pb-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand-600 text-white">
              <ShieldCheck className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-slate-900">
                CSRseVikaas Account Access
              </h2>
              <p className="text-xs text-slate-500">
                Sign in, switch demo roles, or register a new organization
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            aria-label="Close modal"
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="mt-4 flex gap-2 rounded-lg bg-slate-100 p-1 text-xs font-medium">
          <button
            type="button"
            onClick={() => {
              setMode("login");
              setError(null);
            }}
            className={`flex flex-1 items-center justify-center gap-1.5 rounded-md py-2 ${
              mode === "login"
                ? "bg-white text-slate-900 shadow-sm"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            <LogIn className="h-3.5 w-3.5" />
            Sign In &amp; Demo Accounts
          </button>
          <button
            type="button"
            onClick={() => {
              setMode("register");
              setError(null);
            }}
            className={`flex flex-1 items-center justify-center gap-1.5 rounded-md py-2 ${
              mode === "register"
                ? "bg-white text-slate-900 shadow-sm"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            <UserPlus className="h-3.5 w-3.5" />
            Register Organization
          </button>
        </div>

        {error && (
          <div className="mt-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            {error}
          </div>
        )}

        {mode === "login" ? (
          <div className="mt-5 space-y-5">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void doLogin(email, password);
              }}
              className="space-y-3"
            >
              <div>
                <label className="block text-xs font-medium text-slate-700">
                  Work Email
                </label>
                <input
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">
                  Password
                </label>
                <input
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <button
                type="submit"
                disabled={submitting}
                className="w-full rounded-lg bg-brand-600 py-2.5 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
              >
                {submitting ? "Signing in..." : "Sign in"}
              </button>
            </form>

            <div className="border-t border-slate-200 pt-4">
              <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                1-Click Demo Login (Password: Demo@1234)
              </div>
              <div className="mt-2.5 grid gap-2 sm:grid-cols-2">
                {DEMO_ACCOUNTS.map((acct) => (
                  <button
                    key={acct.email}
                    type="button"
                    disabled={submitting}
                    onClick={() => void doLogin(acct.email, "Demo@1234")}
                    className="flex flex-col items-start rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-left hover:border-brand-500 hover:bg-brand-50 disabled:opacity-50"
                  >
                    <span className="text-xs font-semibold text-slate-900">
                      {acct.label}
                    </span>
                    <span className="font-mono text-[11px] text-brand-700">
                      {acct.roleTag}
                    </span>
                    <span className="text-[11px] text-slate-500">
                      {acct.email}
                    </span>
                  </button>
                ))}
              </div>
            </div>
          </div>
        ) : (
          <form onSubmit={handleRegister} className="mt-5 space-y-3.5">
            <div className="grid grid-cols-2 gap-2">
              {(["NGO", "COMPANY"] as const).map((t) => (
                <button
                  key={t}
                  type="button"
                  onClick={() => setOrgType(t)}
                  className={`flex items-center justify-center gap-1.5 rounded-lg border py-2 text-xs font-semibold ${
                    orgType === t
                      ? "border-brand-600 bg-brand-50 text-brand-700"
                      : "border-slate-300 text-slate-600 hover:bg-slate-50"
                  }`}
                >
                  <Building2 className="h-4 w-4" />
                  {t === "NGO" ? "Implementing NGO" : "CSR Company"}
                </button>
              ))}
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-medium text-slate-700">
                  Organization Name
                </label>
                <input
                  type="text"
                  required
                  value={orgName}
                  onChange={(e) => setOrgName(e.target.value)}
                  placeholder="e.g. Sahyadri Water Trust"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">
                  {orgType === "NGO" ? "NGO Darpan / Reg ID" : "MCA CIN"}
                </label>
                <input
                  type="text"
                  required
                  value={regId}
                  onChange={(e) => setRegId(e.target.value)}
                  placeholder={
                    orgType === "NGO"
                      ? "MH/2026/001122"
                      : "L29100MH2020PLC012345"
                  }
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-medium text-slate-700">
                  Admin Full Name
                </label>
                <input
                  type="text"
                  required
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Primary admin name"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">
                  Admin Email
                </label>
                <input
                  type="email"
                  required
                  value={regEmail}
                  onChange={(e) => setRegEmail(e.target.value)}
                  placeholder="admin@org.in"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-700">
                Password (min 8 chars)
              </label>
              <input
                type="password"
                required
                minLength={8}
                value={regPassword}
                onChange={(e) => setRegPassword(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>

            {orgType === "NGO" && (
              <div className="space-y-3 rounded-xl border border-slate-200 bg-slate-50 p-3.5">
                <div className="text-xs font-semibold text-slate-700">
                  Initial NGO Profile
                </div>
                <textarea
                  rows={2}
                  value={ngoSummary}
                  onChange={(e) => setNgoSummary(e.target.value)}
                  placeholder="Brief mission & field implementation summary"
                  className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
                />
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-xs font-medium text-slate-600">
                    Sectors:
                  </span>
                  {(["WATER", "EDUCATION"] as const).map((sec) => (
                    <button
                      key={sec}
                      type="button"
                      onClick={() => toggleSector(sec)}
                      className={`rounded-md px-2.5 py-1 text-xs font-medium ${
                        ngoSectors.includes(sec)
                          ? "bg-brand-600 text-white"
                          : "border border-slate-300 bg-white text-slate-600"
                      }`}
                    >
                      {sec}
                    </button>
                  ))}
                </div>
                <div className="grid gap-2 sm:grid-cols-2">
                  <input
                    type="text"
                    value={ngoState}
                    onChange={(e) => setNgoState(e.target.value)}
                    placeholder="Primary State"
                    className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                  />
                  <input
                    type="text"
                    value={ngoDistrict}
                    onChange={(e) => setNgoDistrict(e.target.value)}
                    placeholder="Primary District"
                    className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                  />
                </div>
                <div className="grid gap-2 sm:grid-cols-3">
                  <input
                    type="number"
                    min={0}
                    value={minBudget}
                    onChange={(e) => setMinBudget(e.target.value)}
                    placeholder="Min Budget (INR)"
                    className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                  />
                  <input
                    type="number"
                    min={0}
                    value={maxBudget}
                    onChange={(e) => setMaxBudget(e.target.value)}
                    placeholder="Max Budget (INR)"
                    className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                  />
                  <select
                    value={visibility}
                    onChange={(e) =>
                      setVisibility(e.target.value as VisibilityLevel)
                    }
                    className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-xs"
                  >
                    <option value="VERIFIED_COMPANIES">
                      Verified Companies
                    </option>
                    <option value="PUBLIC">Public</option>
                    <option value="PRIVATE">Private</option>
                  </select>
                </div>
              </div>
            )}

            <button
              type="submit"
              disabled={submitting}
              className="w-full rounded-lg bg-brand-600 py-2.5 text-sm font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
            >
              {submitting
                ? "Creating organization..."
                : `Create ${orgType} Account (PENDING verification)`}
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
