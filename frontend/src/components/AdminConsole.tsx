import { useEffect, useState } from "react";
import {
  CheckCircle2,
  Gavel,
  RefreshCw,
  ShieldAlert,
  XCircle,
} from "lucide-react";
import { api } from "../lib/api";
import type {
  AuditChainVerify,
  AuditLogEntry,
  DocumentDetail,
  DocumentReviewStatus,
  TicketItem,
  TicketState,
} from "../types/api";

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
            {sortedDocs.map((d) => (
              <tr key={d.id}>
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
                  <div className="inline-flex gap-1.5">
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
            ))}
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
