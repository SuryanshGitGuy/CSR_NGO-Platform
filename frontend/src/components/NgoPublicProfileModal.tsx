import { useEffect, useState } from "react";
import {
  CheckCircle2,
  Clock,
  FileText,
  MapPin,
  MessageSquarePlus,
  ShieldCheck,
  X,
} from "lucide-react";
import { api } from "../lib/api";
import type { NGODetail, TicketItem, User } from "../types/api";

interface NgoPublicProfileModalProps {
  ngoOrgId: string;
  currentUser: User | null;
  onClose: () => void;
}

export function NgoPublicProfileModal({
  ngoOrgId,
  currentUser,
  onClose,
}: NgoPublicProfileModalProps) {
  const [detail, setDetail] = useState<NGODetail | null>(null);
  const [tickets, setTickets] = useState<TicketItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [activeReviewId, setActiveReviewId] = useState<string | null>(null);
  const [publicReply, setPublicReply] = useState("");
  const [disputeReason, setDisputeReason] = useState("");
  const [submittingTicket, setSubmittingTicket] = useState(false);

  const isOwningNgoAdmin =
    currentUser?.role === "NGO_ADMIN" &&
    currentUser?.organization_id === ngoOrgId;

  async function loadProfile() {
    setLoading(true);
    setError(null);
    try {
      const d = await api.getNgoDetail(ngoOrgId);
      setDetail(d);
      if (currentUser) {
        try {
          const t = await api.listTickets();
          setTickets(t);
        } catch {
          setTickets([]);
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load NGO profile");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadProfile();
  }, [ngoOrgId, currentUser?.id]);

  async function handleRaiseTicket(e: React.FormEvent, reviewId: string) {
    e.preventDefault();
    setSubmittingTicket(true);
    setError(null);
    try {
      await api.createTicket({
        review_id: reviewId,
        ngo_public_reply: publicReply.trim() || undefined,
        dispute_reason: disputeReason.trim() || undefined,
      });
      setActiveReviewId(null);
      setPublicReply("");
      setDisputeReason("");
      await loadProfile();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit ticket");
    } finally {
      setSubmittingTicket(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
      <div className="max-h-[90vh] w-full max-w-3xl overflow-y-auto rounded-2xl bg-white p-6 shadow-xl">
        <div className="flex items-start justify-between border-b border-slate-100 pb-4">
          <div>
            <h2 className="text-lg font-bold text-slate-900">
              {detail?.organization.name || "NGO Trust Profile"}
            </h2>
            {detail && (
              <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-500">
                <span className="font-mono">
                  DARPAN: {detail.organization.registration_cin_or_darpan}
                </span>
                <span
                  className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 font-medium ${
                    detail.organization.verification_status === "VERIFIED"
                      ? "bg-emerald-50 text-emerald-700"
                      : "bg-amber-50 text-amber-700"
                  }`}
                >
                  {detail.organization.verification_status === "VERIFIED" ? (
                    <CheckCircle2 className="h-3.5 w-3.5" />
                  ) : (
                    <Clock className="h-3.5 w-3.5" />
                  )}
                  {detail.organization.verification_status}
                </span>
              </div>
            )}
          </div>
          <button
            onClick={onClose}
            aria-label="Close profile"
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {loading && (
          <p className="py-8 text-center text-sm text-slate-500">
            Loading verified trust profile...
          </p>
        )}
        {error && (
          <div className="mt-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700">
            {error}
          </div>
        )}

        {detail && !loading && (
          <div className="mt-5 space-y-6">
            {detail.profile && (
              <div className="space-y-2">
                <p className="text-sm text-slate-700">{detail.profile.summary}</p>
                <div className="flex flex-wrap gap-1.5">
                  {detail.profile.sectors.map((s) => (
                    <span
                      key={s}
                      className="rounded bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700"
                    >
                      {s}
                    </span>
                  ))}
                  {detail.profile.states_districts.map((loc, i) => (
                    <span
                      key={i}
                      className="inline-flex items-center gap-1 rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-600"
                    >
                      <MapPin className="h-3 w-3" />
                      {loc.district}, {loc.state}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {detail.latest_score && (
              <div className="grid gap-4 rounded-xl border border-slate-200 bg-slate-50 p-4 sm:grid-cols-2">
                <div>
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                      Trust Score
                    </span>
                    <span className="text-lg font-bold text-slate-900">
                      {detail.latest_score.trust_score.toFixed(0)} / 100
                    </span>
                  </div>
                  {detail.latest_score.components.trust && (
                    <div className="mt-2 space-y-1 text-xs text-slate-600">
                      <div className="flex justify-between">
                        <span>Docs Verified (max 40)</span>
                        <span className="font-mono">
                          {detail.latest_score.components.trust.docs_verified ?? 0}
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span>Active Validity (max 20)</span>
                        <span className="font-mono">
                          {detail.latest_score.components.trust.active_validity ?? 0}
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span>Verified Engagements (max 25)</span>
                        <span className="font-mono">
                          {detail.latest_score.components.trust.verified_engagements ?? 0}
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span>Clean Moderation (max 15)</span>
                        <span className="font-mono">
                          {detail.latest_score.components.trust.clean_moderation_record ?? 0}
                        </span>
                      </div>
                    </div>
                  )}
                </div>

                <div>
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                      Performance ({detail.latest_score.confidence_level})
                    </span>
                    <span className="text-lg font-bold text-brand-700">
                      {detail.latest_score.performance_score.toFixed(1)} / 100
                    </span>
                  </div>
                  <p className="mt-2 text-xs text-slate-600">
                    Bayesian-smoothed across {detail.latest_score.review_count}{" "}
                    verified review
                    {detail.latest_score.review_count === 1 ? "" : "s"} under
                    MetricSet v{detail.latest_score.metric_version}.
                  </p>
                </div>
              </div>
            )}

            <div>
              <h3 className="flex items-center gap-1.5 text-sm font-semibold text-slate-900">
                <ShieldCheck className="h-4 w-4 text-brand-600" />
                Tiered Compliance Summary (Public Safe Metadata)
              </h3>
              <div className="mt-2 overflow-hidden rounded-xl border border-slate-200">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-50 text-slate-500">
                    <tr>
                      <th className="px-3 py-2">Document Type</th>
                      <th className="px-3 py-2">Number</th>
                      <th className="px-3 py-2">Valid Until</th>
                      <th className="px-3 py-2">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {detail.documents.map((doc) => (
                      <tr key={doc.id}>
                        <td className="px-3 py-2 font-medium text-slate-800">
                          <span className="inline-flex items-center gap-1">
                            <FileText className="h-3.5 w-3.5 text-slate-400" />
                            {doc.doc_type}
                          </span>
                        </td>
                        <td className="px-3 py-2 font-mono text-slate-600">
                          {doc.doc_number}
                        </td>
                        <td className="px-3 py-2 text-slate-600">
                          {doc.valid_until || "—"}
                        </td>
                        <td className="px-3 py-2">
                          <span
                            className={`rounded px-2 py-0.5 text-[11px] font-medium ${
                              doc.review_status === "APPROVED"
                                ? "bg-emerald-50 text-emerald-700"
                                : doc.review_status === "REJECTED"
                                  ? "bg-red-50 text-red-700"
                                  : "bg-amber-50 text-amber-700"
                            }`}
                          >
                            {doc.review_status}
                          </span>
                        </td>
                      </tr>
                    ))}
                    {detail.documents.length === 0 && (
                      <tr>
                        <td
                          colSpan={4}
                          className="px-3 py-4 text-center text-slate-400"
                        >
                          No compliance documents uploaded yet.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </div>

            <div>
              <h3 className="text-sm font-semibold text-slate-900">
                Versioned Engagement Reviews ({detail.reviews.length})
              </h3>
              <div className="mt-2.5 space-y-3">
                {detail.reviews.map((rev) => {
                  const relatedTickets = tickets.filter(
                    (t) => t.review_id === rev.id
                  );
                  return (
                    <div
                      key={rev.id}
                      className="rounded-xl border border-slate-200 p-4 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <span className="font-semibold text-slate-900">
                            Score: {rev.computed_score.toFixed(1)} / 100
                          </span>
                          <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-[11px] text-slate-600">
                            v{rev.version_number} · MetricSet {rev.metric_version}
                          </span>
                          <span className="rounded bg-brand-50 px-2 py-0.5 text-[11px] font-medium text-brand-700">
                            {rev.state}
                          </span>
                        </div>
                        {isOwningNgoAdmin && (
                          <button
                            type="button"
                            onClick={() =>
                              setActiveReviewId(
                                activeReviewId === rev.id ? null : rev.id
                              )
                            }
                            className="inline-flex items-center gap-1 rounded-lg border border-slate-300 px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
                          >
                            <MessageSquarePlus className="h-3.5 w-3.5" />
                            Right of Reply / Dispute
                          </button>
                        )}
                      </div>

                      {rev.narrative_strengths && (
                        <p className="mt-2 text-slate-700">
                          <strong>Strengths:</strong> {rev.narrative_strengths}
                        </p>
                      )}
                      {rev.narrative_weaknesses && (
                        <p className="mt-1 text-slate-600">
                          <strong>Areas for improvement:</strong>{" "}
                          {rev.narrative_weaknesses}
                        </p>
                      )}

                      {relatedTickets.map((t) => (
                        <div
                          key={t.id}
                          className="mt-2.5 rounded-lg border border-amber-200 bg-amber-50/70 p-2.5"
                        >
                          <div className="flex items-center justify-between font-medium text-amber-900">
                            <span>NGO Right-of-Reply / Ticket</span>
                            <span className="rounded bg-white px-2 py-0.5 text-[10px] font-semibold">
                              {t.state}
                            </span>
                          </div>
                          {t.ngo_public_reply && (
                            <p className="mt-1 text-slate-700">
                              <strong>NGO Reply:</strong> {t.ngo_public_reply}
                            </p>
                          )}
                          {t.dispute_reason && (
                            <p className="mt-1 text-slate-600">
                              <strong>Dispute:</strong> {t.dispute_reason}
                            </p>
                          )}
                          {t.decision_notes && (
                            <p className="mt-1 text-emerald-800">
                              <strong>Moderator Decision:</strong>{" "}
                              {t.decision_notes}
                            </p>
                          )}
                        </div>
                      ))}

                      {activeReviewId === rev.id && (
                        <form
                          onSubmit={(e) => void handleRaiseTicket(e, rev.id)}
                          className="mt-3 space-y-2 rounded-lg border border-slate-200 bg-slate-50 p-3"
                        >
                          <textarea
                            rows={2}
                            value={publicReply}
                            onChange={(e) => setPublicReply(e.target.value)}
                            placeholder="NGO public reply (displayed beside the review)"
                            className="w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                          />
                          <textarea
                            rows={2}
                            value={disputeReason}
                            onChange={(e) => setDisputeReason(e.target.value)}
                            placeholder="Dispute reason for Moderator review (optional)"
                            className="w-full rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                          />
                          <div className="flex justify-end gap-2">
                            <button
                              type="button"
                              onClick={() => setActiveReviewId(null)}
                              className="rounded border border-slate-300 px-2.5 py-1 text-xs"
                            >
                              Cancel
                            </button>
                            <button
                              type="submit"
                              disabled={submittingTicket}
                              className="rounded bg-brand-600 px-3 py-1 text-xs font-semibold text-white hover:bg-brand-700 disabled:opacity-50"
                            >
                              {submittingTicket ? "Submitting..." : "Submit Ticket"}
                            </button>
                          </div>
                        </form>
                      )}
                    </div>
                  );
                })}
                {detail.reviews.length === 0 && (
                  <p className="text-xs text-slate-500">
                    No published engagement reviews yet.
                  </p>
                )}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
