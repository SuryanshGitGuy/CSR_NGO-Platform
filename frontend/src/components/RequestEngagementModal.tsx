import { useState } from "react";
import { Plus, Trash2, X } from "lucide-react";
import { api } from "../lib/api";
import type {
  EngagementItem,
  MilestoneCreatePayload,
  NGOSearchItem,
  SectorType,
  VisibilityLevel,
} from "../types/api";

interface RequestEngagementModalProps {
  ngo: NGOSearchItem;
  onClose: () => void;
  onCreated: (eng: EngagementItem) => void;
}

export function RequestEngagementModal({
  ngo,
  onClose,
  onCreated,
}: RequestEngagementModalProps) {
  const defaultSector =
    (ngo.profile?.sectors[0] as SectorType | undefined) || "WATER";
  const defaultLoc = ngo.profile?.states_districts[0] || {
    state: "Rajasthan",
    district: "Jaipur",
  };
  const defaultBudget = ngo.profile
    ? Math.round((ngo.profile.min_budget_inr + ngo.profile.max_budget_inr) / 2)
    : 2500000;

  const [title, setTitle] = useState(
    `${defaultLoc.district} ${defaultSector === "WATER" ? "Safe Water" : "Education"} CSR Program`
  );
  const [sector, setSector] = useState<SectorType>(defaultSector);
  const [stateName, setStateName] = useState(defaultLoc.state);
  const [districtName, setDistrictName] = useState(defaultLoc.district);
  const [budgetInr, setBudgetInr] = useState(String(defaultBudget));
  const [visibility, setVisibility] =
    useState<VisibilityLevel>("VERIFIED_COMPANIES");
  const [milestones, setMilestones] = useState<MilestoneCreatePayload[]>([
    {
      title: "Baseline Survey & Site Commissioning",
      description: "Initial geotagged baseline verification and community setup",
      due_date: "2027-02-28",
    },
  ]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function addMilestoneRow() {
    setMilestones((prev) => [
      ...prev,
      { title: "", description: "", due_date: "2027-03-31" },
    ]);
  }

  function updateMilestone(
    idx: number,
    field: keyof MilestoneCreatePayload,
    val: string
  ) {
    setMilestones((prev) =>
      prev.map((m, i) => (i === idx ? { ...m, [field]: val } : m))
    );
  }

  function removeMilestone(idx: number) {
    setMilestones((prev) => prev.filter((_, i) => i !== idx));
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const created = await api.createEngagement({
        ngo_org_id: ngo.organization.id,
        title,
        sector,
        state: stateName,
        district: districtName,
        budget_inr: Number(budgetInr),
        visibility,
        milestones: milestones.filter((m) => m.title.trim().length > 0),
      });
      onCreated(created);
      onClose();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to create engagement"
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
      <div className="max-h-[90vh] w-full max-w-xl overflow-y-auto rounded-2xl bg-white p-6 shadow-xl">
        <div className="flex items-center justify-between border-b border-slate-100 pb-3">
          <div>
            <h2 className="text-base font-semibold text-slate-900">
              Request CSR Engagement
            </h2>
            <p className="text-xs text-slate-500">
              Partner NGO: {ngo.organization.name} (
              {ngo.organization.registration_cin_or_darpan})
            </p>
          </div>
          <button
            onClick={onClose}
            aria-label="Close modal"
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {error && (
          <div className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="mt-4 space-y-3.5">
          <div>
            <label className="block text-xs font-medium text-slate-700">
              Project Title
            </label>
            <input
              type="text"
              required
              minLength={3}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          </div>

          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <label className="block text-xs font-medium text-slate-700">
                Sector
              </label>
              <select
                value={sector}
                onChange={(e) => setSector(e.target.value as SectorType)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-2 text-sm"
              >
                <option value="WATER">WATER</option>
                <option value="EDUCATION">EDUCATION</option>
              </select>
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700">
                State
              </label>
              <input
                type="text"
                required
                value={stateName}
                onChange={(e) => setStateName(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-2 text-sm"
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
                className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-2 text-sm"
              />
            </div>
          </div>

          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="block text-xs font-medium text-slate-700">
                Budget (INR)
              </label>
              <input
                type="number"
                required
                min={1}
                value={budgetInr}
                onChange={(e) => setBudgetInr(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700">
                Engagement Visibility
              </label>
              <select
                value={visibility}
                onChange={(e) =>
                  setVisibility(e.target.value as VisibilityLevel)
                }
                className="mt-1 w-full rounded-lg border border-slate-300 px-2.5 py-2 text-sm"
              >
                <option value="VERIFIED_COMPANIES">VERIFIED_COMPANIES</option>
                <option value="PUBLIC">PUBLIC</option>
                <option value="PRIVATE">PRIVATE</option>
              </select>
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-slate-50 p-3.5">
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold text-slate-700">
                Initial Milestones
              </span>
              <button
                type="button"
                onClick={addMilestoneRow}
                className="inline-flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline"
              >
                <Plus className="h-3.5 w-3.5" />
                Add Milestone
              </button>
            </div>
            <div className="mt-2.5 space-y-2.5">
              {milestones.map((ms, idx) => (
                <div
                  key={idx}
                  className="space-y-2 rounded-lg border border-slate-200 bg-white p-2.5"
                >
                  <div className="flex items-center gap-2">
                    <input
                      type="text"
                      required
                      value={ms.title}
                      onChange={(e) =>
                        updateMilestone(idx, "title", e.target.value)
                      }
                      placeholder="Milestone title"
                      className="flex-1 rounded border border-slate-300 px-2.5 py-1 text-xs"
                    />
                    <input
                      type="date"
                      required
                      value={ms.due_date}
                      onChange={(e) =>
                        updateMilestone(idx, "due_date", e.target.value)
                      }
                      className="rounded border border-slate-300 px-2 py-1 text-xs"
                    />
                    {milestones.length > 1 && (
                      <button
                        type="button"
                        onClick={() => removeMilestone(idx)}
                        className="text-slate-400 hover:text-red-600"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    )}
                  </div>
                  <input
                    type="text"
                    value={ms.description || ""}
                    onChange={(e) =>
                      updateMilestone(idx, "description", e.target.value)
                    }
                    placeholder="Deliverable description (optional)"
                    className="w-full rounded border border-slate-300 px-2.5 py-1 text-xs"
                  />
                </div>
              ))}
            </div>
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-slate-300 px-4 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="rounded-lg bg-brand-600 px-4 py-2 text-xs font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
            >
              {submitting ? "Submitting..." : "Send Engagement Request"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
