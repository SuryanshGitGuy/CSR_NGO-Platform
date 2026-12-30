import { useEffect, useState } from "react";
import {
  AlertTriangle,
  Camera,
  CheckCircle2,
  ClipboardCheck,
  FileSpreadsheet,
  Loader2,
  Lock,
  MapPin,
  Navigation,
  Plus,
  ScanSearch,
  Send,
} from "lucide-react";
import { api } from "../lib/api";
import type {
  DuplicateCheckResult,
  EngagementItem,
  EngagementStatus,
  MetricSet,
  MilestoneItem,
  ReviewItem,
  StatusReportItem,
  User,
} from "../types/api";

interface EngagementsWorkspaceProps {
  currentUser: User | null;
  metricSet: MetricSet | null;
  engagements: EngagementItem[];
  onRefresh: () => Promise<void>;
  onPromptLogin: () => void;
}

type DetailTab = "milestones" | "reports" | "review";

function formatInr(amount: number): string {
  if (amount >= 10000000) return `₹${(amount / 10000000).toFixed(2)} Cr`;
  if (amount >= 100000) return `₹${(amount / 100000).toFixed(1)} L`;
  return `₹${amount.toLocaleString("en-IN")}`;
}

export function EngagementsWorkspace({
  currentUser,
  metricSet,
  engagements,
  onRefresh,
  onPromptLogin,
}: EngagementsWorkspaceProps) {
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detailTab, setDetailTab] = useState<DetailTab>("milestones");
  const [reports, setReports] = useState<StatusReportItem[]>([]);
  const [reviews, setReviews] = useState<ReviewItem[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Add Milestone form
  const [showAddMilestone, setShowAddMilestone] = useState(false);
  const [msTitle, setMsTitle] = useState("");
  const [msDesc, setMsDesc] = useState("");
  const [msDue, setMsDue] = useState("2027-03-15");

  // Evidence capture state
  const [captureMilestone, setCaptureMilestone] = useState<MilestoneItem | null>(
    null
  );
  const [evidenceFile, setEvidenceFile] = useState<File | null>(null);
  const [captureMethod, setCaptureMethod] = useState<
    "IN_APP_CAMERA" | "UPLOAD_WITH_EXIF"
  >("IN_APP_CAMERA");
  const [latitude, setLatitude] = useState("26.9124");
  const [longitude, setLongitude] = useState("75.7873");
  const [capturedAt, setCapturedAt] = useState(() =>
    new Date().toISOString().slice(0, 19)
  );
  const [consentConfirmed, setConsentConfirmed] = useState(false);
  const [gpsStatus, setGpsStatus] = useState<string | null>(null);
  const [duplicateResults, setDuplicateResults] = useState<
    Record<string, DuplicateCheckResult>
  >({});
  const [checkingDuplicateId, setCheckingDuplicateId] = useState<string | null>(
    null
  );

  // Status report form
  const [periodLabel, setPeriodLabel] = useState("Q4-2026");
  const [completionPct, setCompletionPct] = useState("60");
  const [repDone, setRepDone] = useState("");
  const [repRemaining, setRepRemaining] = useState("");
  const [repBlockers, setRepBlockers] = useState("");
  const [repSpend, setRepSpend] = useState("0");

  // Scorecard Review state
  const [coreScores, setCoreScores] = useState<Record<string, number>>({
    timeliness: 4,
    budget_adherence: 4,
    fund_transparency: 4,
    evidence_quality: 4,
    communication: 4,
    compliance_hygiene: 5,
  });
  const [sectorScores, setSectorScores] = useState<Record<string, number>>({});
  const [strengths, setStrengths] = useState("");
  const [weaknesses, setWeaknesses] = useState("");

  const selected =
    engagements.find((e) => e.id === selectedId) || engagements[0] || null;

  useEffect(() => {
    if (selected && selected.id !== selectedId) {
      setSelectedId(selected.id);
    }
  }, [engagements]);

  useEffect(() => {
    if (!selected || !metricSet) return;
    const secDefs = metricSet.sector_modules[selected.sector] || {};
    const defaults: Record<string, number> = {};
    for (const k of Object.keys(secDefs)) {
      defaults[k] = 4;
    }
    setSectorScores(defaults);
  }, [selected?.id, selected?.sector, metricSet]);

  async function loadEngagementExtras(engId: string) {
    try {
      const [repList, revList] = await Promise.all([
        api.listStatusReports(engId),
        api.listEngagementReviews(engId),
      ]);
      setReports(repList);
      setReviews(revList);
    } catch {
      // ignore if restricted
    }
  }

  useEffect(() => {
    if (selected && currentUser) {
      void loadEngagementExtras(selected.id);
    }
  }, [selected?.id, currentUser?.id]);

  if (!currentUser) {
    return (
      <section className="rounded-xl border border-slate-200 bg-white p-10 text-center">
        <Lock className="mx-auto h-9 w-9 text-slate-400" />
        <h2 className="mt-3 text-base font-semibold text-slate-900">
          Sign in to manage Engagements &amp; Evidence
        </h2>
        <p className="mt-1 text-sm text-slate-500">
          Use Aravalli Engineering (`csr@aravalli.example.com`) or an NGO account
          to confirm engagements, capture geotagged evidence, compare status
          reports, and submit MetricSet v1.0.0 reviews.
        </p>
        <button
          type="button"
          onClick={onPromptLogin}
          className="mt-4 rounded-lg bg-brand-600 px-4 py-2 text-xs font-semibold text-white hover:bg-brand-700"
        >
          Sign In / Switch Demo Account
        </button>
      </section>
    );
  }

  const isCompanyParticipant =
    selected && currentUser.organization_id === selected.company_org_id;
  const isNgoParticipant =
    selected && currentUser.organization_id === selected.ngo_org_id;
  const canSubmitReview =
    isCompanyParticipant &&
    (currentUser.role === "COMPANY_ADMIN" || currentUser.role === "REVIEWER") &&
    selected &&
    (selected.status === "COMPLETED" || selected.status === "FINAL_REVIEW");

  const canCheckDuplicates =
    currentUser.role === "PLATFORM_VERIFIER" ||
    currentUser.role === "MODERATOR" ||
    (isCompanyParticipant &&
      (currentUser.role === "COMPANY_ADMIN" ||
        currentUser.role === "CSR_MANAGER" ||
        currentUser.role === "REVIEWER")) ||
    (isNgoParticipant && currentUser.role === "NGO_ADMIN");

  async function handleCheckDuplicates(evidenceId: string) {
    setCheckingDuplicateId(evidenceId);
    setError(null);
    try {
      const result = await api.checkEvidenceDuplicates(evidenceId);
      setDuplicateResults((prev) => ({ ...prev, [evidenceId]: result }));
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to check duplicates"
      );
    } finally {
      setCheckingDuplicateId(null);
    }
  }

  async function handleTransition(nextStatus: EngagementStatus) {
    if (!selected) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await api.updateEngagementStatus(selected.id, nextStatus);
      setNotice(`Engagement moved to ${nextStatus}`);
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Status transition failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleConfirm() {
    if (!selected) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await api.confirmEngagement(selected.id);
      setNotice("Confirmation recorded on your side.");
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Confirmation failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleAddMilestone(e: React.FormEvent) {
    e.preventDefault();
    if (!selected) return;
    setBusy(true);
    setError(null);
    try {
      await api.addMilestone(selected.id, {
        title: msTitle,
        description: msDesc || undefined,
        due_date: msDue,
      });
      setMsTitle("");
      setMsDesc("");
      setShowAddMilestone(false);
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add milestone");
    } finally {
      setBusy(false);
    }
  }

  function handleAcquireGps() {
    if (!navigator.geolocation) {
      setGpsStatus("Geolocation unavailable in this browser; enter coordinates manually.");
      return;
    }
    setGpsStatus("Acquiring live GPS fix...");
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLatitude(pos.coords.latitude.toFixed(6));
        setLongitude(pos.coords.longitude.toFixed(6));
        setCapturedAt(new Date().toISOString().slice(0, 19));
        setGpsStatus(
          `GPS locked (±${Math.round(pos.coords.accuracy)}m accuracy)`
        );
      },
      (err) => {
        setGpsStatus(`GPS fallback (${err.message}); verify coordinates manually.`);
      },
      { enableHighAccuracy: true, timeout: 8000 }
    );
  }

  async function handleUploadEvidence(e: React.FormEvent) {
    e.preventDefault();
    if (!captureMilestone || !evidenceFile) {
      setError("Please select or capture an image file.");
      return;
    }
    if (!consentConfirmed) {
      setError("Beneficiary consent must be confirmed before uploading evidence.");
      return;
    }
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const fd = new FormData();
      fd.append("capture_method", captureMethod);
      fd.append("beneficiary_consent_confirmed", String(consentConfirmed));
      if (latitude) fd.append("latitude", latitude);
      if (longitude) fd.append("longitude", longitude);
      if (capturedAt) fd.append("captured_at", new Date(capturedAt).toISOString());
      fd.append("file", evidenceFile);

      await api.uploadEvidence(captureMilestone.id, fd);
      setCaptureMilestone(null);
      setEvidenceFile(null);
      setConsentConfirmed(false);
      setNotice("Geotagged evidence uploaded with SHA-256 hash.");
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Evidence upload failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleMilestoneStatus(
    milestoneId: string,
    status: "APPROVED" | "FLAGGED"
  ) {
    setBusy(true);
    setError(null);
    try {
      await api.updateMilestoneStatus(milestoneId, status);
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Milestone update failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleCreateReport(e: React.FormEvent) {
    e.preventDefault();
    if (!selected) return;
    setBusy(true);
    setError(null);
    try {
      await api.createStatusReport(selected.id, {
        period_label: periodLabel,
        completion_pct: Number(completionPct),
        structured_data: {
          done: repDone,
          remaining: repRemaining,
          blockers: repBlockers,
          spend_inr: Number(repSpend) || 0,
        },
      });
      setRepDone("");
      setRepRemaining("");
      setRepBlockers("");
      await loadEngagementExtras(selected.id);
      setNotice("Periodic status report submitted.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit report");
    } finally {
      setBusy(false);
    }
  }

  async function handleSubmitReview(e: React.FormEvent) {
    e.preventDefault();
    if (!selected) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await api.submitReview(selected.id, {
        metric_version: "1.0.0",
        core_scores: coreScores,
        sector_scores: sectorScores,
        narrative_strengths: strengths || undefined,
        narrative_weaknesses: weaknesses || undefined,
      });
      setNotice(
        `Review v${res.review.version_number} published (Score: ${res.review.computed_score.toFixed(1)}/100). NGO Performance Score updated to ${res.latest_score.performance_score.toFixed(1)}.`
      );
      await loadEngagementExtras(selected.id);
      await onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit review");
    } finally {
      setBusy(false);
    }
  }

  const companyReports = reports.filter((r) => r.author_side === "COMPANY");
  const ngoReports = reports.filter((r) => r.author_side === "NGO");

  return (
    <section className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">
            Engagements, Evidence &amp; Reviews
          </h2>
          <p className="text-sm text-slate-500">
            Mutual confirmation state machine, geotagged milestone evidence,
            dual status reports, and MetricSet v1.0.0 scorecards.
          </p>
        </div>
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

      {engagements.length === 0 ? (
        <div className="rounded-xl border border-slate-200 bg-white p-8 text-center text-sm text-slate-500">
          No engagements found for your organization yet. Use NGO Search to
          request an engagement.
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          <aside className="space-y-2.5 lg:col-span-4">
            {engagements.map((eng) => (
              <button
                key={eng.id}
                type="button"
                onClick={() => {
                  setSelectedId(eng.id);
                  setError(null);
                  setNotice(null);
                }}
                className={`w-full rounded-xl border p-4 text-left transition ${
                  selected?.id === eng.id
                    ? "border-brand-600 bg-brand-50/50 shadow-sm"
                    : "border-slate-200 bg-white hover:border-slate-300"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-700">
                    {eng.status}
                  </span>
                  <span className="text-xs font-medium text-slate-500">
                    {eng.sector}
                  </span>
                </div>
                <div className="mt-2 font-semibold text-slate-900">
                  {eng.title}
                </div>
                <div className="mt-1 text-xs text-slate-500">
                  {eng.company_name} → {eng.ngo_name}
                </div>
                <div className="mt-2 flex items-center justify-between text-xs text-slate-500">
                  <span>
                    {eng.district}, {eng.state}
                  </span>
                  <span className="font-semibold text-slate-800">
                    {formatInr(eng.budget_inr)}
                  </span>
                </div>
              </button>
            ))}
          </aside>

          {selected && (
            <div className="space-y-5 rounded-xl border border-slate-200 bg-white p-6 shadow-sm lg:col-span-8">
              <div className="flex flex-wrap items-start justify-between gap-4 border-b border-slate-100 pb-4">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="rounded-full bg-brand-50 px-2.5 py-0.5 text-xs font-semibold text-brand-700">
                      {selected.status}
                    </span>
                    <span className="text-xs text-slate-500">
                      {selected.sector} · {selected.district}, {selected.state}
                    </span>
                  </div>
                  <h3 className="mt-2 text-lg font-bold text-slate-900">
                    {selected.title}
                  </h3>
                  <p className="text-xs text-slate-500">
                    {selected.company_name} → {selected.ngo_name} · Budget:{" "}
                    <strong>{formatInr(selected.budget_inr)}</strong>
                  </p>
                </div>

                {/* State Machine Action Controls */}
                <div className="flex flex-wrap gap-2">
                  {selected.status === "REQUESTED" && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleTransition("UNDER_DISCUSSION")}
                      className="rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
                    >
                      Move to Under Discussion
                    </button>
                  )}

                  {selected.status === "UNDER_DISCUSSION" && (
                    <>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => void handleConfirm()}
                        className="rounded-lg border border-brand-600 px-3 py-1.5 text-xs font-semibold text-brand-700 hover:bg-brand-50 disabled:opacity-50"
                      >
                        {isCompanyParticipant
                          ? selected.confirmed_by_company_at
                            ? "Company Confirmed ✓"
                            : "Confirm (Company)"
                          : isNgoParticipant
                            ? selected.confirmed_by_ngo_at
                              ? "NGO Confirmed ✓"
                              : "Confirm (NGO)"
                            : "Confirm"}
                      </button>
                      <button
                        type="button"
                        disabled={
                          busy ||
                          !selected.confirmed_by_company_at ||
                          !selected.confirmed_by_ngo_at
                        }
                        onClick={() => void handleTransition("CONFIRMED")}
                        className="rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-700 disabled:opacity-40"
                      >
                        Mark Confirmed
                      </button>
                    </>
                  )}

                  {selected.status === "CONFIRMED" && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleTransition("ACTIVE")}
                      className="rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
                    >
                      Activate Project
                    </button>
                  )}

                  {selected.status === "ACTIVE" && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleTransition("COMPLETED")}
                      className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
                    >
                      Mark Completed
                    </button>
                  )}

                  {selected.status === "COMPLETED" && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleTransition("FINAL_REVIEW")}
                      className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                    >
                      Move to Final Review
                    </button>
                  )}
                </div>
              </div>

              {/* Mutual confirmation status bar */}
              <div className="flex flex-wrap gap-4 rounded-lg bg-slate-50 px-3.5 py-2 text-xs text-slate-600">
                <span>
                  Company Confirmed:{" "}
                  <strong>
                    {selected.confirmed_by_company_at ? "Yes" : "Pending"}
                  </strong>
                </span>
                <span>
                  NGO Confirmed:{" "}
                  <strong>
                    {selected.confirmed_by_ngo_at ? "Yes" : "Pending"}
                  </strong>
                </span>
              </div>

              {/* Sub-navigation */}
              <div className="flex gap-4 border-b border-slate-200 text-xs font-semibold">
                {(
                  [
                    ["milestones", `Milestones & Evidence (${selected.milestones.length})`],
                    ["reports", `Status Reports (${reports.length})`],
                    ["review", `Scorecard Review (${reviews.length})`],
                  ] as Array<[DetailTab, string]>
                ).map(([tid, label]) => (
                  <button
                    key={tid}
                    type="button"
                    onClick={() => setDetailTab(tid)}
                    className={`border-b-2 pb-2.5 ${
                      detailTab === tid
                        ? "border-brand-600 text-brand-700"
                        : "border-transparent text-slate-500 hover:text-slate-800"
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>

              {/* TAB 1: MILESTONES & MOBILE GEOTAGGED EVIDENCE */}
              {detailTab === "milestones" && (
                <div className="space-y-4">
                  <div className="flex items-center justify-between">
                    <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                      Project Milestones
                    </h4>
                    {(isCompanyParticipant || isNgoParticipant) && (
                      <button
                        type="button"
                        onClick={() => setShowAddMilestone((v) => !v)}
                        className="inline-flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline"
                      >
                        <Plus className="h-3.5 w-3.5" />
                        Add Milestone
                      </button>
                    )}
                  </div>

                  {showAddMilestone && (
                    <form
                      onSubmit={handleAddMilestone}
                      className="space-y-2.5 rounded-lg border border-slate-200 bg-slate-50 p-3.5"
                    >
                      <div className="grid gap-2 sm:grid-cols-3">
                        <input
                          type="text"
                          required
                          value={msTitle}
                          onChange={(e) => setMsTitle(e.target.value)}
                          placeholder="Milestone title"
                          className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs sm:col-span-2"
                        />
                        <input
                          type="date"
                          required
                          value={msDue}
                          onChange={(e) => setMsDue(e.target.value)}
                          className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                        />
                      </div>
                      <input
                        type="text"
                        value={msDesc}
                        onChange={(e) => setMsDesc(e.target.value)}
                        placeholder="Deliverable description"
                        className="w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                      />
                      <div className="flex justify-end gap-2">
                        <button
                          type="button"
                          onClick={() => setShowAddMilestone(false)}
                          className="rounded border border-slate-300 px-3 py-1 text-xs"
                        >
                          Cancel
                        </button>
                        <button
                          type="submit"
                          disabled={busy}
                          className="rounded bg-brand-600 px-3 py-1 text-xs font-semibold text-white"
                        >
                          Save Milestone
                        </button>
                      </div>
                    </form>
                  )}

                  {selected.milestones.map((ms) => (
                    <div
                      key={ms.id}
                      className="rounded-xl border border-slate-200 bg-slate-50 p-4"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div>
                          <div className="font-semibold text-slate-900">
                            {ms.title}
                          </div>
                          {ms.description && (
                            <p className="mt-0.5 text-xs text-slate-600">
                              {ms.description}
                            </p>
                          )}
                          <div className="mt-1 text-xs text-slate-500">
                            Due: {ms.due_date}
                          </div>
                        </div>

                        <div className="flex flex-wrap items-center gap-2">
                          <span
                            className={`rounded px-2 py-0.5 text-xs font-semibold ${
                              ms.status === "APPROVED"
                                ? "bg-emerald-100 text-emerald-800"
                                : ms.status === "SUBMITTED"
                                  ? "bg-blue-100 text-blue-800"
                                  : ms.status === "FLAGGED"
                                    ? "bg-red-100 text-red-800"
                                    : "bg-slate-200 text-slate-700"
                            }`}
                          >
                            {ms.status}
                          </span>
                          {isNgoParticipant && (
                            <button
                              type="button"
                              onClick={() => {
                                setCaptureMilestone(ms);
                                setCapturedAt(
                                  new Date().toISOString().slice(0, 19)
                                );
                              }}
                              className="inline-flex items-center gap-1 rounded-lg bg-brand-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-brand-700"
                            >
                              <Camera className="h-3.5 w-3.5" />
                              Capture Evidence
                            </button>
                          )}
                          {isCompanyParticipant && ms.status === "SUBMITTED" && (
                            <>
                              <button
                                type="button"
                                disabled={busy}
                                onClick={() =>
                                  void handleMilestoneStatus(ms.id, "APPROVED")
                                }
                                className="rounded-lg bg-emerald-600 px-2.5 py-1 text-xs font-semibold text-white hover:bg-emerald-700"
                              >
                                Approve
                              </button>
                              <button
                                type="button"
                                disabled={busy}
                                onClick={() =>
                                  void handleMilestoneStatus(ms.id, "FLAGGED")
                                }
                                className="rounded-lg border border-red-300 px-2.5 py-1 text-xs font-semibold text-red-700 hover:bg-red-50"
                              >
                                Flag
                              </button>
                            </>
                          )}
                        </div>
                      </div>

                      {ms.evidence_items.map((ev) => {
                        const isFlagged = ev.verification_status === "FLAGGED";
                        const dupResult =
                          duplicateResults[ev.id] || ev.duplicate_check || null;
                        const isChecking = checkingDuplicateId === ev.id;

                        return (
                          <div
                            key={ev.id}
                            className={`mt-3 rounded-lg border bg-white p-3 text-xs ${
                              isFlagged
                                ? "border-amber-300 bg-amber-50/30"
                                : "border-emerald-200"
                            }`}
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <div className="flex flex-wrap items-center gap-2">
                                <span
                                  className={`inline-flex items-center gap-1 font-medium ${
                                    isFlagged
                                      ? "text-amber-800"
                                      : "text-emerald-700"
                                  }`}
                                >
                                  {isFlagged ? (
                                    <AlertTriangle className="h-3.5 w-3.5 text-amber-600" />
                                  ) : (
                                    <CheckCircle2 className="h-3.5 w-3.5" />
                                  )}
                                  {ev.capture_method} · {ev.verification_status}
                                </span>
                                {isFlagged && (
                                  <span className="inline-flex items-center gap-1 rounded-full border border-red-200 bg-red-50 px-2 py-0.5 text-[10px] font-semibold text-red-700">
                                    Possible Duplicate
                                  </span>
                                )}
                              </div>
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="inline-flex items-center gap-1 font-mono text-slate-600">
                                  <MapPin className="h-3 w-3" />
                                  {ev.latitude ?? "—"}, {ev.longitude ?? "—"}
                                </span>
                                {canCheckDuplicates && (
                                  <button
                                    type="button"
                                    disabled={isChecking}
                                    onClick={() =>
                                      void handleCheckDuplicates(ev.id)
                                    }
                                    className="inline-flex items-center gap-1 rounded border border-slate-300 bg-white px-2 py-0.5 text-[11px] font-semibold text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                                  >
                                    {isChecking ? (
                                      <Loader2 className="h-3 w-3 animate-spin" />
                                    ) : (
                                      <ScanSearch className="h-3 w-3" />
                                    )}
                                    {isChecking
                                      ? "Checking…"
                                      : "Check Duplicates"}
                                  </button>
                                )}
                              </div>
                            </div>
                            <div className="mt-1 truncate font-mono text-[11px] text-slate-400">
                              SHA-256: {ev.file_sha256}
                            </div>
                            {dupResult && (
                              <div className="mt-2 rounded-md border border-slate-200 bg-slate-50 p-2.5 text-[11px]">
                                <div className="flex items-center justify-between gap-2">
                                  <span className="font-semibold text-slate-800">
                                    Duplicate Scan:{" "}
                                    {dupResult.match_count === 0
                                      ? "No visual or SHA-256 matches found"
                                      : `${dupResult.match_count} match(es) detected`}
                                  </span>
                                  <span className="text-[10px] text-slate-500">
                                    Human review required
                                  </span>
                                </div>
                                {dupResult.matches.length > 0 && (
                                  <div className="mt-2 space-y-1.5">
                                    {dupResult.matches.map((m) => (
                                      <div
                                        key={m.matched_evidence_id}
                                        className="flex flex-wrap items-center justify-between gap-2 rounded border border-amber-200 bg-white px-2.5 py-1.5"
                                      >
                                        <div className="flex flex-wrap items-center gap-1.5">
                                          <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-semibold text-amber-800">
                                            {m.match_type}
                                          </span>
                                          <span className="font-mono text-[10px] text-slate-600">
                                            d={m.hamming_distance}
                                          </span>
                                          <span className="font-medium text-slate-800">
                                            {m.engagement_title}
                                          </span>
                                          <span
                                            className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                                              m.same_engagement
                                                ? "bg-slate-100 text-slate-700"
                                                : "bg-red-100 text-red-700"
                                            }`}
                                          >
                                            {m.same_engagement
                                              ? "Same Engagement"
                                              : "Cross-Engagement"}
                                          </span>
                                        </div>
                                        <span className="text-[10px] text-slate-500">
                                          {new Date(
                                            m.captured_at
                                          ).toLocaleDateString("en-IN")}
                                        </span>
                                      </div>
                                    ))}
                                  </div>
                                )}
                              </div>
                            )}
                          </div>
                        );
                      })}

                      {/* Mobile Geotagged Evidence Capture Panel */}
                      {captureMilestone?.id === ms.id && (
                        <form
                          onSubmit={handleUploadEvidence}
                          className="mt-3 space-y-3 rounded-xl border border-brand-200 bg-white p-4"
                        >
                          <div className="flex items-center justify-between">
                            <span className="text-xs font-semibold text-brand-800">
                              Mobile Geotagged Evidence Capture
                            </span>
                            <button
                              type="button"
                              onClick={() => setCaptureMilestone(null)}
                              className="text-xs text-slate-500 hover:underline"
                            >
                              Close
                            </button>
                          </div>

                          <div className="grid gap-2 sm:grid-cols-2">
                            <div>
                              <label className="block text-[11px] font-medium text-slate-600">
                                Capture Method
                              </label>
                              <select
                                value={captureMethod}
                                onChange={(e) =>
                                  setCaptureMethod(
                                    e.target.value as
                                      | "IN_APP_CAMERA"
                                      | "UPLOAD_WITH_EXIF"
                                  )
                                }
                                className="mt-1 w-full rounded border border-slate-300 px-2.5 py-1.5 text-xs"
                              >
                                <option value="IN_APP_CAMERA">
                                  IN_APP_CAMERA (Live GPS)
                                </option>
                                <option value="UPLOAD_WITH_EXIF">
                                  UPLOAD_WITH_EXIF
                                </option>
                              </select>
                            </div>
                            <div>
                              <label className="block text-[11px] font-medium text-slate-600">
                                Camera / Field Photo
                              </label>
                              <input
                                type="file"
                                accept="image/*"
                                capture="environment"
                                required
                                onChange={(e) =>
                                  setEvidenceFile(e.target.files?.[0] || null)
                                }
                                className="mt-1 w-full text-xs"
                              />
                            </div>
                          </div>

                          <div className="flex flex-wrap items-end gap-2">
                            <button
                              type="button"
                              onClick={handleAcquireGps}
                              className="inline-flex items-center gap-1 rounded-lg border border-brand-600 px-2.5 py-1.5 text-xs font-medium text-brand-700 hover:bg-brand-50"
                            >
                              <Navigation className="h-3.5 w-3.5" />
                              Get Live GPS
                            </button>
                            <div className="grid flex-1 grid-cols-3 gap-2">
                              <input
                                type="text"
                                value={latitude}
                                onChange={(e) => setLatitude(e.target.value)}
                                placeholder="Latitude"
                                className="rounded border border-slate-300 px-2 py-1 text-xs font-mono"
                              />
                              <input
                                type="text"
                                value={longitude}
                                onChange={(e) => setLongitude(e.target.value)}
                                placeholder="Longitude"
                                className="rounded border border-slate-300 px-2 py-1 text-xs font-mono"
                              />
                              <input
                                type="text"
                                value={capturedAt}
                                onChange={(e) => setCapturedAt(e.target.value)}
                                placeholder="Timestamp"
                                className="rounded border border-slate-300 px-2 py-1 text-xs font-mono"
                              />
                            </div>
                          </div>
                          {gpsStatus && (
                            <p className="text-[11px] text-slate-500">
                              {gpsStatus}
                            </p>
                          )}

                          <label className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 p-2.5 text-xs text-amber-900">
                            <input
                              type="checkbox"
                              checked={consentConfirmed}
                              onChange={(e) =>
                                setConsentConfirmed(e.target.checked)
                              }
                              className="mt-0.5 rounded border-amber-400"
                            />
                            <span>
                              <strong>Mandatory:</strong> I confirm{" "}
                              <code>beneficiary_consent_confirmed</code>{" "}
                              (informed consent obtained and privacy/blurring
                              guidelines followed).
                            </span>
                          </label>

                          <button
                            type="submit"
                            disabled={busy || !consentConfirmed}
                            className="w-full rounded-lg bg-brand-600 py-2 text-xs font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
                          >
                            {busy ? "Uploading..." : "Upload Geotagged Evidence"}
                          </button>
                        </form>
                      )}
                    </div>
                  ))}
                </div>
              )}

              {/* TAB 2: SIDE-BY-SIDE COMPANY VS NGO STATUS REPORTS */}
              {detailTab === "reports" && (
                <div className="space-y-5">
                  {(isCompanyParticipant || isNgoParticipant) && (
                    <form
                      onSubmit={handleCreateReport}
                      className="space-y-3 rounded-xl border border-slate-200 bg-slate-50 p-4"
                    >
                      <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-800">
                        <FileSpreadsheet className="h-4 w-4 text-brand-600" />
                        Submit Periodic Status Report (
                        {isCompanyParticipant ? "COMPANY" : "NGO"} side)
                      </div>
                      <div className="grid gap-2 sm:grid-cols-3">
                        <input
                          type="text"
                          required
                          value={periodLabel}
                          onChange={(e) => setPeriodLabel(e.target.value)}
                          placeholder="Period (e.g. Q4-2026)"
                          className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                        />
                        <input
                          type="number"
                          required
                          min={0}
                          max={100}
                          value={completionPct}
                          onChange={(e) => setCompletionPct(e.target.value)}
                          placeholder="Completion %"
                          className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                        />
                        <input
                          type="number"
                          required
                          min={0}
                          value={repSpend}
                          onChange={(e) => setRepSpend(e.target.value)}
                          placeholder="Spend INR"
                          className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                        />
                      </div>
                      <div className="grid gap-2 sm:grid-cols-3">
                        <input
                          type="text"
                          required
                          value={repDone}
                          onChange={(e) => setRepDone(e.target.value)}
                          placeholder="Work completed (done)"
                          className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                        />
                        <input
                          type="text"
                          required
                          value={repRemaining}
                          onChange={(e) => setRepRemaining(e.target.value)}
                          placeholder="Remaining work"
                          className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                        />
                        <input
                          type="text"
                          value={repBlockers}
                          onChange={(e) => setRepBlockers(e.target.value)}
                          placeholder="Blockers (if any)"
                          className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                        />
                      </div>
                      <button
                        type="submit"
                        disabled={busy}
                        className="inline-flex items-center gap-1 rounded-lg bg-brand-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-700"
                      >
                        <Send className="h-3.5 w-3.5" />
                        Submit Report
                      </button>
                    </form>
                  )}

                  <div className="grid gap-4 md:grid-cols-2">
                    <div className="space-y-2.5">
                      <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                        Company Status Reports ({companyReports.length})
                      </h4>
                      {companyReports.map((r) => (
                        <div
                          key={r.id}
                          className="rounded-lg border border-slate-200 p-3 text-xs"
                        >
                          <div className="flex justify-between font-semibold text-slate-900">
                            <span>{r.period_label}</span>
                            <span>
                              {r.completion_pct}% ·{" "}
                              {formatInr(r.structured_data.spend_inr)}
                            </span>
                          </div>
                          <p className="mt-1 text-slate-700">
                            <strong>Done:</strong> {r.structured_data.done}
                          </p>
                          <p className="text-slate-600">
                            <strong>Remaining:</strong>{" "}
                            {r.structured_data.remaining}
                          </p>
                          {r.structured_data.blockers && (
                            <p className="text-amber-700">
                              <strong>Blockers:</strong>{" "}
                              {r.structured_data.blockers}
                            </p>
                          )}
                        </div>
                      ))}
                      {companyReports.length === 0 && (
                        <p className="text-xs text-slate-400">
                          No company status reports submitted.
                        </p>
                      )}
                    </div>

                    <div className="space-y-2.5">
                      <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                        NGO Status Reports ({ngoReports.length})
                      </h4>
                      {ngoReports.map((r) => (
                        <div
                          key={r.id}
                          className="rounded-lg border border-slate-200 p-3 text-xs"
                        >
                          <div className="flex justify-between font-semibold text-slate-900">
                            <span>{r.period_label}</span>
                            <span>
                              {r.completion_pct}% ·{" "}
                              {formatInr(r.structured_data.spend_inr)}
                            </span>
                          </div>
                          <p className="mt-1 text-slate-700">
                            <strong>Done:</strong> {r.structured_data.done}
                          </p>
                          <p className="text-slate-600">
                            <strong>Remaining:</strong>{" "}
                            {r.structured_data.remaining}
                          </p>
                          {r.structured_data.blockers && (
                            <p className="text-amber-700">
                              <strong>Blockers:</strong>{" "}
                              {r.structured_data.blockers}
                            </p>
                          )}
                        </div>
                      ))}
                      {ngoReports.length === 0 && (
                        <p className="text-xs text-slate-400">
                          No NGO status reports submitted.
                        </p>
                      )}
                    </div>
                  </div>
                </div>
              )}

              {/* TAB 3: METRICSET v1.0.0 SCORECARD REVIEW FORM */}
              {detailTab === "review" && (
                <div className="space-y-5">
                  {canSubmitReview && metricSet ? (
                    <form
                      onSubmit={handleSubmitReview}
                      className="space-y-4 rounded-xl border border-brand-200 bg-brand-50/30 p-4"
                    >
                      <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
                        <ClipboardCheck className="h-4 w-4 text-brand-600" />
                        Submit MetricSet v{metricSet.version} Scorecard Review
                      </div>

                      <div className="space-y-2.5">
                        <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                          Core Metrics (60%)
                        </div>
                        <div className="grid gap-3 sm:grid-cols-2">
                          {Object.entries(metricSet.core_metrics).map(
                            ([key, cfg]) => (
                              <div
                                key={key}
                                className="rounded-lg border border-slate-200 bg-white p-3 text-xs"
                              >
                                <div className="flex justify-between font-medium text-slate-800">
                                  <span>
                                    {cfg.label} ({(cfg.weight * 100).toFixed(0)}%)
                                  </span>
                                  <span className="font-mono font-bold text-brand-700">
                                    {coreScores[key] ?? 4} / 5
                                  </span>
                                </div>
                                <input
                                  type="range"
                                  min={1}
                                  max={5}
                                  step={1}
                                  value={coreScores[key] ?? 4}
                                  onChange={(e) =>
                                    setCoreScores((prev) => ({
                                      ...prev,
                                      [key]: Number(e.target.value),
                                    }))
                                  }
                                  className="mt-2 w-full accent-brand-600"
                                />
                              </div>
                            )
                          )}
                        </div>
                      </div>

                      <div className="space-y-2.5">
                        <div className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                          {selected.sector} Sector Module (40%)
                        </div>
                        <div className="grid gap-3 sm:grid-cols-2">
                          {Object.entries(
                            metricSet.sector_modules[selected.sector] || {}
                          ).map(([key, cfg]) => (
                            <div
                              key={key}
                              className="rounded-lg border border-slate-200 bg-white p-3 text-xs"
                            >
                              <div className="flex justify-between font-medium text-slate-800">
                                <span>
                                  {cfg.label} ({(cfg.weight * 100).toFixed(0)}%)
                                </span>
                                <span className="font-mono font-bold text-brand-700">
                                  {sectorScores[key] ?? 4} / 5
                                </span>
                              </div>
                              <input
                                type="range"
                                min={1}
                                max={5}
                                step={1}
                                value={sectorScores[key] ?? 4}
                                onChange={(e) =>
                                  setSectorScores((prev) => ({
                                    ...prev,
                                    [key]: Number(e.target.value),
                                  }))
                                }
                                className="mt-2 w-full accent-brand-600"
                              />
                            </div>
                          ))}
                        </div>
                      </div>

                      <div className="grid gap-3 sm:grid-cols-2">
                        <textarea
                          rows={2}
                          value={strengths}
                          onChange={(e) => setStrengths(e.target.value)}
                          placeholder="Narrative strengths..."
                          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
                        />
                        <textarea
                          rows={2}
                          value={weaknesses}
                          onChange={(e) => setWeaknesses(e.target.value)}
                          placeholder="Narrative areas for improvement..."
                          className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs"
                        />
                      </div>

                      <button
                        type="submit"
                        disabled={busy}
                        className="rounded-lg bg-brand-600 px-4 py-2 text-xs font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
                      >
                        {busy
                          ? "Submitting Scorecard..."
                          : "Publish Versioned Review & Recompute Score"}
                      </button>
                    </form>
                  ) : (
                    <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 text-xs text-slate-600">
                      Scorecard reviews are enabled for{" "}
                      <strong>COMPANY_ADMIN</strong> or{" "}
                      <strong>REVIEWER</strong> once an engagement reaches{" "}
                      <strong>COMPLETED</strong> status.
                    </div>
                  )}

                  <div className="space-y-2.5">
                    <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                      Published Review Versions ({reviews.length})
                    </h4>
                    {reviews.map((rev) => (
                      <div
                        key={rev.id}
                        className="rounded-lg border border-slate-200 p-3.5 text-xs"
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-slate-900">
                            Version {rev.version_number} · Score:{" "}
                            {rev.computed_score.toFixed(1)} / 100
                          </span>
                          <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-700">
                            {rev.state}
                          </span>
                        </div>
                        {rev.narrative_strengths && (
                          <p className="mt-1.5 text-slate-700">
                            <strong>Strengths:</strong>{" "}
                            {rev.narrative_strengths}
                          </p>
                        )}
                        {rev.narrative_weaknesses && (
                          <p className="mt-0.5 text-slate-600">
                            <strong>Weaknesses:</strong>{" "}
                            {rev.narrative_weaknesses}
                          </p>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
