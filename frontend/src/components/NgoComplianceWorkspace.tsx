import { useEffect, useState } from "react";
import { FileCheck2, Save, Upload } from "lucide-react";
import { api } from "../lib/api";
import type {
  DocumentDetail,
  DocumentType,
  Organization,
  SectorType,
  User,
  VisibilityLevel,
} from "../types/api";

interface NgoComplianceWorkspaceProps {
  currentUser: User;
  currentOrg: Organization | null;
  onUpdated: () => Promise<void>;
}

const DOC_TYPES: DocumentType[] = [
  "CSR_1",
  "REG_12A",
  "REG_80G",
  "AUTH_LETTER",
  "UTILIZATION_CERT",
];

export function NgoComplianceWorkspace({
  currentUser,
  currentOrg,
  onUpdated,
}: NgoComplianceWorkspaceProps) {
  const isNgo = currentOrg?.org_type === "NGO";
  const isNgoAdmin = currentUser.role === "NGO_ADMIN";

  // NGO Profile state
  const [summary, setSummary] = useState("");
  const [sectors, setSectors] = useState<SectorType[]>(["WATER"]);
  const [stateName, setStateName] = useState("Rajasthan");
  const [districtName, setDistrictName] = useState("Jaipur");
  const [minBudget, setMinBudget] = useState("1000000");
  const [maxBudget, setMaxBudget] = useState("5000000");
  const [visibility, setVisibility] =
    useState<VisibilityLevel>("VERIFIED_COMPANIES");

  // Compliance Vault state
  const [docs, setDocs] = useState<DocumentDetail[]>([]);
  const [docType, setDocType] = useState<DocumentType>("CSR_1");
  const [docNumber, setDocNumber] = useState("");
  const [validUntil, setValidUntil] = useState("2028-03-31");
  const [docFile, setDocFile] = useState<File | null>(null);

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  async function loadVault() {
    try {
      const docList = await api.listDocuments();
      setDocs(docList);
      if (isNgo && currentOrg) {
        const detail = await api.getNgoDetail(currentOrg.id);
        if (detail.profile) {
          setSummary(detail.profile.summary || "");
          setSectors(
            (detail.profile.sectors.filter(
              (s) => s === "WATER" || s === "EDUCATION"
            ) as SectorType[]) || ["WATER"]
          );
          if (detail.profile.states_districts[0]) {
            setStateName(detail.profile.states_districts[0].state);
            setDistrictName(detail.profile.states_districts[0].district);
          }
          setMinBudget(String(detail.profile.min_budget_inr));
          setMaxBudget(String(detail.profile.max_budget_inr));
          setVisibility(detail.profile.active_engagement_visibility);
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load compliance vault");
    }
  }

  useEffect(() => {
    void loadVault();
  }, [currentUser.id, currentOrg?.id]);

  function toggleSector(sec: SectorType) {
    setSectors((prev) =>
      prev.includes(sec)
        ? prev.length > 1
          ? prev.filter((s) => s !== sec)
          : prev
        : [...prev, sec]
    );
  }

  async function handleSaveProfile(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await api.upsertNgoProfile({
        summary: summary || undefined,
        sectors,
        schedule_vii_clauses: sectors.map((s) =>
          s === "WATER"
            ? "(i) Making available safe drinking water & sanitation"
            : "(ii) Promoting education"
        ),
        states_districts: [
          { state: stateName.trim(), district: districtName.trim() },
        ],
        min_budget_inr: Number(minBudget),
        max_budget_inr: Number(maxBudget),
        active_engagement_visibility: visibility,
      });
      setNotice("NGO profile updated.");
      await onUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update NGO profile");
    } finally {
      setBusy(false);
    }
  }

  async function handleUploadDoc(e: React.FormEvent) {
    e.preventDefault();
    if (!docFile) {
      setError("Please select a document file.");
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const fd = new FormData();
      fd.append("doc_type", docType);
      fd.append("doc_number", docNumber);
      if (validUntil) fd.append("valid_until", validUntil);
      fd.append("file", docFile);
      await api.uploadDocument(fd);
      setDocNumber("");
      setDocFile(null);
      setNotice(`Uploaded ${docType} for verification.`);
      await loadVault();
      await onUpdated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Document upload failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-slate-900">
          {isNgo ? "NGO Profile & Compliance Vault" : "Organization Compliance Vault"}
        </h2>
        <p className="text-sm text-slate-500">
          Manage your public NGO profile, upload statutory certificates with
          SHA-256 hashing, and track Platform Verifier approval status.
        </p>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-2.5 text-xs text-red-700">
          {error}
        </div>
      )}
      {notice && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-700">
          {notice}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        {isNgo && isNgoAdmin && (
          <form
            onSubmit={handleSaveProfile}
            className="space-y-3.5 rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
          >
            <h3 className="text-sm font-semibold text-slate-900">
              Edit NGO Profile
            </h3>
            <div>
              <label className="block text-xs font-medium text-slate-700">
                Summary
              </label>
              <textarea
                rows={3}
                value={summary}
                onChange={(e) => setSummary(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-xs"
              />
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs font-medium text-slate-700">
                Sectors:
              </span>
              {(["WATER", "EDUCATION"] as const).map((sec) => (
                <button
                  key={sec}
                  type="button"
                  onClick={() => toggleSector(sec)}
                  className={`rounded-md px-2.5 py-1 text-xs font-medium ${
                    sectors.includes(sec)
                      ? "bg-brand-600 text-white"
                      : "border border-slate-300 text-slate-600"
                  }`}
                >
                  {sec}
                </button>
              ))}
            </div>

            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-medium text-slate-700">
                  State
                </label>
                <input
                  type="text"
                  required
                  value={stateName}
                  onChange={(e) => setStateName(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">
                  District
                </label>
                <input
                  type="text"
                  required
                  value={districtName}
                  onChange={(e) => setDistrictName(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                />
              </div>
            </div>

            <div className="grid gap-3 sm:grid-cols-3">
              <div>
                <label className="block text-xs font-medium text-slate-700">
                  Min Budget (INR)
                </label>
                <input
                  type="number"
                  required
                  min={0}
                  value={minBudget}
                  onChange={(e) => setMinBudget(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">
                  Max Budget (INR)
                </label>
                <input
                  type="number"
                  required
                  min={0}
                  value={maxBudget}
                  onChange={(e) => setMaxBudget(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-700">
                  Active Visibility
                </label>
                <select
                  value={visibility}
                  onChange={(e) =>
                    setVisibility(e.target.value as VisibilityLevel)
                  }
                  className="mt-1 w-full rounded-lg border border-slate-300 px-2 py-1.5 text-xs"
                >
                  <option value="VERIFIED_COMPANIES">VERIFIED_COMPANIES</option>
                  <option value="PUBLIC">PUBLIC</option>
                  <option value="PRIVATE">PRIVATE</option>
                </select>
              </div>
            </div>

            <button
              type="submit"
              disabled={busy}
              className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-4 py-2 text-xs font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
            >
              <Save className="h-3.5 w-3.5" />
              Save Profile
            </button>
          </form>
        )}

        <form
          onSubmit={handleUploadDoc}
          className="space-y-3.5 rounded-xl border border-slate-200 bg-white p-5 shadow-sm"
        >
          <h3 className="text-sm font-semibold text-slate-900">
            Upload Compliance Document
          </h3>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="block text-xs font-medium text-slate-700">
                Document Type
              </label>
              <select
                value={docType}
                onChange={(e) => setDocType(e.target.value as DocumentType)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              >
                {DOC_TYPES.map((dt) => (
                  <option key={dt} value={dt}>
                    {dt}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700">
                Registration / Certificate Number
              </label>
              <input
                type="text"
                required
                value={docNumber}
                onChange={(e) => setDocNumber(e.target.value)}
                placeholder="e.g. CSR00061204"
                className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="block text-xs font-medium text-slate-700">
                Valid Until
              </label>
              <input
                type="date"
                value={validUntil}
                onChange={(e) => setValidUntil(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-xs"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700">
                Certificate File (PDF / Image)
              </label>
              <input
                type="file"
                required
                onChange={(e) => setDocFile(e.target.files?.[0] || null)}
                className="mt-1 w-full text-xs"
              />
            </div>
          </div>

          <button
            type="submit"
            disabled={busy}
            className="inline-flex items-center gap-1.5 rounded-lg bg-brand-600 px-4 py-2 text-xs font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
          >
            <Upload className="h-3.5 w-3.5" />
            Upload &amp; Compute SHA-256
          </button>
        </form>
      </div>

      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="border-b border-slate-100 px-5 py-3 text-sm font-semibold text-slate-900">
          Uploaded Documents ({docs.length})
        </div>
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 text-slate-500">
            <tr>
              <th className="px-4 py-2.5">Type</th>
              <th className="px-4 py-2.5">Number</th>
              <th className="px-4 py-2.5">Valid Until</th>
              <th className="px-4 py-2.5">Status</th>
              <th className="px-4 py-2.5">SHA-256</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {docs.map((d) => (
              <tr key={d.id}>
                <td className="px-4 py-2.5 font-medium text-slate-900">
                  <span className="inline-flex items-center gap-1">
                    <FileCheck2 className="h-3.5 w-3.5 text-slate-400" />
                    {d.doc_type}
                  </span>
                </td>
                <td className="px-4 py-2.5 font-mono text-slate-600">
                  {d.doc_number}
                </td>
                <td className="px-4 py-2.5 text-slate-600">
                  {d.valid_until || "—"}
                </td>
                <td className="px-4 py-2.5">
                  <span
                    className={`rounded px-2 py-0.5 text-[11px] font-semibold ${
                      d.review_status === "APPROVED"
                        ? "bg-emerald-50 text-emerald-700"
                        : d.review_status === "REJECTED"
                          ? "bg-red-50 text-red-700"
                          : "bg-amber-50 text-amber-700"
                    }`}
                  >
                    {d.review_status}
                  </span>
                </td>
                <td className="px-4 py-2.5 font-mono text-[11px] text-slate-400">
                  {d.file_sha256.slice(0, 16)}…
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
