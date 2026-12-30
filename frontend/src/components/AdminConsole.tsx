import { Fragment, useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Gavel,
  Loader2,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  XCircle,
} from "lucide-react";
import { api } from "../lib/api";
import type {
  AuditChainVerify,
  AuditLogEntry,
  DocumentDetail,
  DocumentReviewStatus,
  DocumentType,
  TicketItem,
  TicketState,
} from "../types/api";

const AI_EXTRACTABLE_TYPES = new Set<DocumentType>([
  "CSR_1",
  "REG_12A",
  "REG_80G",
]);

function getConfidenceBadge(confidence: number | null | undefined) {
  const score = typeof confidence === "number" ? confidence : 0;
  const pct = `${Math.round(score * 100)}%`;
  if (score >= 0.85) {
    return {
      label: `High · ${pct}`,
      className: "bg-emerald-50 text-emerald-700 border-emerald-200",
    };
  }
  if (score >= 0.6) {
    return {
      label: `Medium · ${pct}`,
      className: "bg-amber-50 text-amber-700 border-amber-200",
    };
  }
  return {
    label: `Low · ${pct}`,
    className: "bg-red-50 text-red-700 border-red-200",
  };
}

interface AdminConsoleProps {
  onDataChanged: () => Promise<void>;
}

export function AdminConsole({ onDataChanged }: AdminConsoleProps) {
  const [docs, setDocs] = useState<DocumentDetail[]>([]);
  const [tickets, setTickets] = useState<TicketItem[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);
  const [chainStatus, setChainStatus] = useState<AuditChainVerify | null>(null);
  const [decisionNotes, setDecisionNotes] = useState<Record<string, string>>(
    {}
  );
  const [busy, setBusy] = useState(false);
  const [extractingDocId, setExtractingDocId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  async function loadAll() {
    setError(null);
    try {
      const [dList, tList, logs, verify] = await Promise.all([
        api.listDocuments(),
        api.listTickets(),
        api.listAuditLogs(),
        api.verifyAuditChain(),
      ]);
      setDocs(dList);
      setTickets(tList);
      setAuditLogs(logs);
      setChainStatus(verify);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load admin console"
      );
    }
  }

  useEffect(() => {
    void loadAll();
  }, []);

  async function handleReviewDoc(
    docId: string,
    reviewStatus: DocumentReviewStatus
  ) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await api.reviewDocument(docId, reviewStatus);
      setNotice(
        `Document ${res.document.doc_type} marked ${res.document.review_status}. Org status: ${res.organization_verification_status}.`
      );
      await loadAll();
      await onDataChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Document review failed");
    } finally {
      setBusy(false);
    }
  }

  async function handleExtractDoc(docId: string) {
    setExtractingDocId(docId);
    setError(null);
    setNotice(null);
    try {
      const updated = await api.extractDocument(docId);
      setDocs((prev) => prev.map((d) => (d.id === docId ? updated : d)));
      const src = updated.extracted_fields?.source || "unknown";
      setNotice(
        `AI extraction completed for ${updated.doc_type} (${src}). Review fields manually before Approve/Reject.`
      );
      await loadAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "AI extraction failed");
    } finally {
      setExtractingDocId(null);
    }
  }

  async function handleModerateTicket(ticketId: string, nextState: TicketState) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const notes =
        decisionNotes[ticketId]?.trim() ||
        `Moderator transitioned ticket to ${nextState}`;
      await api.moderateTicket(ticketId, {
        state: nextState,
        decision_notes: notes,
        recalculate_score: true,
      });
      setNotice(`Ticket moderated -> ${nextState}.`);
      await loadAll();
      await onDataChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ticket moderation failed");
    } finally {
      setBusy(false);
    }
  }

  const sortedDocs = [...docs].sort((a, b) => {
    if (a.review_status === "PENDING" && b.review_status !== "PENDING") return -1;
    if (a.review_status !== "PENDING" && b.review_status === "PENDING") return 1;
    return 0;
  });

  return (
    <section className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-slate-900">
            Platform Verifier &amp; Moderator Console
          </h2>
          <p className="text-sm text-slate-500">
            Review NGO/Company statutory documents, moderate disputed review
            tickets, and verify the SHA-256 audit log hash chain.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void loadAll()}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh Console
        </button>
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

      {/* 1. Document Approval/Rejection Queue */}
      <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
        <div className="border-b border-slate-100 px-5 py-3 text-sm font-semibold text-slate-900">
          Document Verification Queue ({docs.length})
        </div>
        <table className="w-full text-left text-xs">
          <thead className="bg-slate-50 text-slate-500">
            <tr>
              <th className="px-4 py-2.5">Doc Type</th>
              <th className="px-4 py-2.5">Doc Number</th>
              <th className="px-4 py-2.5">Valid Until</th>
              <th className="px-4 py-2.5">Status</th>
              <th className="px-4 py-2.5 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {sortedDocs.map((d) => {
              const canExtract =
                d.review_status === "PENDING" &&
                AI_EXTRACTABLE_TYPES.has(d.doc_type);
              const isExtracting = extractingDocId === d.id;
              const extracted = d.extracted_fields;
              const confidence =
                d.extraction_confidence ?? extracted?.confidence ?? null;
              const confBadge = getConfidenceBadge(confidence);
              const mismatches = extracted?.mismatches || [];

              return (
                <Fragment key={d.id}>
                  <tr>
                    <td className="px-4 py-2.5 font-semibold text-slate-800">
                      {d.doc_type}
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
                    <td className="px-4 py-2.5 text-right">
                      <div className="inline-flex flex-wrap justify-end gap-1.5">
                        {canExtract && (
                          <button
                            type="button"
                            disabled={busy || isExtracting}
                            onClick={() => void handleExtractDoc(d.id)}
                            className="inline-flex items-center gap-1 rounded border border-indigo-300 bg-indigo-50 px-2.5 py-1 text-[11px] font-semibold text-indigo-700 hover:bg-indigo-100 disabled:opacity-50"
                          >
                            {isExtracting ? (
                              <Loader2 className="h-3 w-3 animate-spin" />
                            ) : (
                              <Sparkles className="h-3 w-3" />
                            )}
                            {isExtracting ? "Extracting…" : "Run AI Extract"}
                          </button>
                        )}
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void handleReviewDoc(d.id, "APPROVED")}
                          className="inline-flex items-center gap-1 rounded bg-emerald-600 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-emerald-700 disabled:opacity-50"
                        >
                          <CheckCircle2 className="h-3 w-3" />
                          Approve
                        </button>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => void handleReviewDoc(d.id, "REJECTED")}
                          className="inline-flex items-center gap-1 rounded border border-red-300 px-2.5 py-1 text-[11px] font-semibold text-red-700 hover:bg-red-50 disabled:opacity-50"
                        >
                          <XCircle className="h-3 w-3" />
                          Reject
                        </button>
                      </div>
                    </td>
                  </tr>
                  {extracted && (
                    <tr className="bg-slate-50/70">
                      <td colSpan={5} className="px-4 py-3">
                        <div className="rounded-lg border border-slate-200 bg-white p-3.5 text-xs shadow-sm">
                          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-2">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="inline-flex items-center gap-1 font-semibold text-slate-900">
                                <Sparkles className="h-3.5 w-3.5 text-indigo-600" />
                                AI Extraction Card
                              </span>
                              <span
                                className={`rounded border px-2 py-0.5 text-[10px] font-semibold ${confBadge.className}`}
                              >
                                {confBadge.label}
                              </span>
                              {extracted.source === "mock_fallback" && (
                                <span className="rounded border border-slate-300 bg-slate-100 px-2 py-0.5 text-[10px] font-semibold text-slate-600">
                                  mock_fallback
                                </span>
                              )}
                            </div>
                            {extracted.notes && (
                              <span className="text-[11px] text-slate-500">
                                {extracted.notes}
                              </span>
                            )}
                          </div>

                          {mismatches.length > 0 && (
                            <div className="mt-2.5 flex items-start gap-2 rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-[11px] text-amber-900">
                              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" />
                              <div className="space-y-0.5">
                                <div className="font-semibold">
                                  Mismatch Warning
                                </div>
                                {mismatches.map((msg, idx) => (
                                  <div key={idx}>{msg}</div>
                                ))}
                              </div>
                            </div>
                          )}

                          <div className="mt-2.5 grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
                            <div className="rounded border border-slate-100 bg-slate-50 p-2">
                              <div className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
                                Doc Number
                              </div>
                              <div className="mt-1 text-[11px] text-slate-600">
                                <span className="font-medium text-slate-500">
                                  Submitted:
                                </span>{" "}
                                <span className="font-mono">
                                  {d.doc_number}
                                </span>
                              </div>
                              <div className="text-[11px] text-slate-900">
                                <span className="font-medium text-slate-500">
                                  Extracted:
                                </span>{" "}
                                <span className="font-mono font-semibold">
                                  {extracted.doc_number || "—"}
                                </span>
                              </div>
                            </div>

                            <div className="rounded border border-slate-100 bg-slate-50 p-2">
                              <div className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
                                Valid Until
                              </div>
                              <div className="mt-1 text-[11px] text-slate-600">
                                <span className="font-medium text-slate-500">
                                  Submitted:
                                </span>{" "}
                                {d.valid_until || "—"}
                              </div>
                              <div className="text-[11px] text-slate-900">
                                <span className="font-medium text-slate-500">
                                  Extracted:
                                </span>{" "}
                                <span className="font-semibold">
                                  {extracted.valid_until || "—"}
                                </span>
                              </div>
                            </div>

                            <div className="rounded border border-slate-100 bg-slate-50 p-2">
                              <div className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
                                Entity Name
                              </div>
                              <div className="mt-1 text-[11px] text-slate-600">
                                <span className="font-medium text-slate-500">
                                  Submitted:
                                </span>{" "}
                                —
                              </div>
                              <div className="text-[11px] text-slate-900">
                                <span className="font-medium text-slate-500">
                                  Extracted:
                                </span>{" "}
                                <span className="font-semibold">
                                  {extracted.entity_name || "—"}
                                </span>
                              </div>
                            </div>

                            <div className="rounded border border-slate-100 bg-slate-50 p-2">
                              <div className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
                                Issuing Authority
                              </div>
                              <div className="mt-1 text-[11px] text-slate-600">
                                <span className="font-medium text-slate-500">
                                  Submitted:
                                </span>{" "}
                                —
                              </div>
                              <div className="text-[11px] text-slate-900">
                                <span className="font-medium text-slate-500">
                                  Extracted:
                                </span>{" "}
                                <span className="font-semibold">
                                  {extracted.issuing_authority || "—"}
                                </span>
                              </div>
                            </div>
                          </div>
                        </div>
                      </td>
                    </tr>
                  )}
                </Fragment>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* 2. Disputed Review Ticket Moderation Panel */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h3 className="flex items-center gap-1.5 text-sm font-semibold text-slate-900">
          <Gavel className="h-4 w-4 text-brand-600" />
          Review Tickets &amp; Dispute Moderation ({tickets.length})
        </h3>
        <div className="mt-3 space-y-3">
          {tickets.map((t) => {
            const isTerminal =
              t.state === "RESOLVED" || t.state === "REJECTED";
            return (
              <div
                key={t.id}
                className="rounded-lg border border-slate-200 bg-slate-50 p-4 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono text-slate-600">
                    Ticket {t.id.slice(0, 8)} · Review {t.review_id.slice(0, 8)}
                  </span>
                  <span className="rounded bg-white px-2 py-0.5 font-semibold text-slate-800">
                    {t.state}
                  </span>
                </div>
                {t.dispute_reason && (
                  <p className="mt-1.5 text-slate-800">
                    <strong>Dispute:</strong> {t.dispute_reason}
                  </p>
                )}
                {t.ngo_public_reply && (
                  <p className="mt-1 text-slate-600">
                    <strong>NGO Public Reply:</strong> {t.ngo_public_reply}
                  </p>
                )}
                {t.decision_notes && (
                  <p className="mt-1 text-emerald-800">
                    <strong>Decision Notes:</strong> {t.decision_notes}
                  </p>
                )}

                {!isTerminal && (
                  <div className="mt-3 flex flex-wrap items-center gap-2">
                    <input
                      type="text"
                      value={decisionNotes[t.id] || ""}
                      onChange={(e) =>
                        setDecisionNotes((prev) => ({
                          ...prev,
                          [t.id]: e.target.value,
                        }))
                      }
                      placeholder="Moderator decision notes..."
                      className="flex-1 rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                    />
                    {t.state === "OPEN" && (
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() =>
                          void handleModerateTicket(t.id, "UNDER_REVIEW")
                        }
                        className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-[11px] font-semibold text-slate-700 hover:bg-slate-100"
                      >
                        Under Review
                      </button>
                    )}
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleModerateTicket(t.id, "RESOLVED")}
                      className="rounded bg-emerald-600 px-2.5 py-1.5 text-[11px] font-semibold text-white hover:bg-emerald-700"
                    >
                      Resolve
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void handleModerateTicket(t.id, "REJECTED")}
                      className="rounded border border-red-300 bg-white px-2.5 py-1.5 text-[11px] font-semibold text-red-700 hover:bg-red-50"
                    >
                      Reject
                    </button>
                  </div>
                )}
              </div>
            );
          })}
          {tickets.length === 0 && (
            <p className="text-xs text-slate-400">
              No review tickets or disputes raised yet.
            </p>
          )}
        </div>
      </div>

      {/* 3. Audit Log Hash Chain Verifier */}
      <div className="space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="flex items-center gap-2">
            <ShieldAlert className="h-4 w-4 text-brand-600" />
            <h3 className="text-sm font-semibold text-slate-900">
              Append-Only SHA-256 Audit Log Chain
            </h3>
          </div>
          {chainStatus && (
            <span
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${
                chainStatus.valid
                  ? "bg-emerald-50 text-emerald-700"
                  : "bg-red-50 text-red-700"
              }`}
            >
              {chainStatus.valid
                ? `Chain Verified (${chainStatus.total_entries} entries)`
                : `Chain Broken at #${chainStatus.broken_at_id}`}
            </span>
          )}
        </div>

        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50 text-slate-500">
              <tr>
                <th className="px-4 py-2.5">ID</th>
                <th className="px-4 py-2.5">Action</th>
                <th className="px-4 py-2.5">Target</th>
                <th className="px-4 py-2.5">Prev Hash</th>
                <th className="px-4 py-2.5">Entry Hash</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {auditLogs.map((row) => (
                <tr key={row.id}>
                  <td className="px-4 py-2 font-mono">{row.id}</td>
                  <td className="px-4 py-2 font-semibold text-slate-800">
                    {row.action}
                  </td>
                  <td className="px-4 py-2 font-mono text-slate-600">
                    {row.target_type}:{row.target_id.slice(0, 8)}
                  </td>
                  <td className="px-4 py-2 font-mono text-slate-400">
                    {row.prev_hash.slice(0, 14)}…
                  </td>
                  <td className="px-4 py-2 font-mono text-brand-700">
                    {row.entry_hash.slice(0, 14)}…
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
