import { useCallback, useEffect, useState } from 'react';
import {
  ShieldCheck,
  FileCheck2,
  Database,
  Lock,
  MessageSquare,
  RefreshCw,
  AlertCircle,
  Eye,
  X,
  CheckCircle2,
  XCircle,
  ChevronLeft,
  ChevronRight,
} from 'lucide-react';
import {
  fetchAuditLogs,
  fetchComplianceSummary,
  fetchAnalytics,
} from '../services/admin';
import type {
  AuditEventItem,
  ComplianceSummary,
  AnalyticsResponse,
} from '../types/admin';

const AUDIT_PAGE_SIZE = 50;

function formatIsoSafe(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toISOString();
}

export function AuditTrail() {
  const [logs, setLogs] = useState<AuditEventItem[]>([]);
  const [totalLogs, setTotalLogs] = useState(0);
  const [page, setPage] = useState(1);
  const [compliance, setCompliance] = useState<ComplianceSummary | null>(null);
  const [analytics, setAnalytics] = useState<AnalyticsResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Filters
  const [actionFilter, setActionFilter] = useState<string>('');
  const [selectedEvent, setSelectedEvent] = useState<AuditEventItem | null>(
    null
  );

  useEffect(() => {
    if (!selectedEvent) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setSelectedEvent(null);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [selectedEvent]);

  const loadData = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const [auditRes, compRes, analRes] = await Promise.all([
        fetchAuditLogs({
          action_type: actionFilter || undefined,
          page,
          page_size: AUDIT_PAGE_SIZE,
        }),
        fetchComplianceSummary(),
        fetchAnalytics('week'),
      ]);
      setLogs(auditRes.items);
      setTotalLogs(auditRes.total);
      setCompliance(compRes);
      setAnalytics(analRes);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Failed to load audit data'
      );
    } finally {
      setIsLoading(false);
    }
  }, [actionFilter, page]);

  useEffect(() => {
    const controller = new AbortController();
    Promise.all([
      fetchAuditLogs(
        {
          action_type: actionFilter || undefined,
          page,
          page_size: AUDIT_PAGE_SIZE,
        },
        controller.signal
      ),
      fetchComplianceSummary(controller.signal),
      fetchAnalytics('week', controller.signal),
    ])
      .then(([auditRes, compRes, analRes]) => {
        setLogs(auditRes.items);
        setTotalLogs(auditRes.total);
        setCompliance(compRes);
        setAnalytics(analRes);
        setError(null);
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === 'AbortError') return;
        setError(
          err instanceof Error ? err.message : 'Failed to load audit data'
        );
      })
      .finally(() => {
        setIsLoading(false);
      });
    return () => {
      controller.abort();
    };
  }, [actionFilter, page]);

  const totalPages = Math.max(1, Math.ceil(totalLogs / AUDIT_PAGE_SIZE));

  const actionColor = (action: string) => {
    if (action.includes('LOGIN'))
      return 'bg-blue-500/10 text-blue-400 border-blue-500/20';
    if (action.includes('UPLOAD'))
      return 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20';
    if (action.includes('DELETE'))
      return 'bg-rose-500/10 text-rose-400 border-rose-500/20';
    if (action.includes('QUERY'))
      return 'bg-purple-500/10 text-purple-400 border-purple-500/20';
    return 'bg-slate-800 text-slate-300 border-slate-700';
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-4 border-b border-slate-800/80 pb-5 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="flex items-center gap-2.5 text-2xl font-bold tracking-tight text-white">
            <ShieldCheck className="h-6 w-6 text-emerald-400" /> Compliance
            &amp; Audit Trail
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Immutable log of all user actions, ingestion events, queries, and
            zero-PII security enforcement.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void loadData()}
          disabled={isLoading}
          className="flex items-center gap-2 self-start rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-sm font-medium text-slate-300 transition hover:bg-slate-800 sm:self-auto"
        >
          <RefreshCw className={`h-4 w-4 ${isLoading ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-center gap-3 rounded-xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-400"
        >
          <AlertCircle className="h-5 w-5 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Compliance Overview Stat Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-800/80 bg-slate-900/60 p-4 backdrop-blur-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
              Indexed Documents
            </span>
            <FileCheck2 className="h-5 w-5 text-emerald-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-white">
            {compliance?.documents_fully_indexed ?? '—'}{' '}
            <span className="text-xs font-normal text-slate-500">
              / {compliance?.total_documents ?? '—'} total
            </span>
          </div>
          <p className="mt-1 text-xs text-slate-500">
            {compliance?.documents_failed
              ? `${compliance.documents_failed} failed`
              : 'Zero ingestion failures'}
          </p>
        </div>

        <div className="rounded-xl border border-slate-800/80 bg-slate-900/60 p-4 backdrop-blur-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
              Indexed Chunks
            </span>
            <Database className="h-5 w-5 text-cyan-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-white">
            {compliance?.total_chunks ?? '—'}
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Dual-indexed across Qdrant &amp; ES
          </p>
        </div>

        <div className="rounded-xl border border-slate-800/80 bg-slate-900/60 p-4 backdrop-blur-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
              PII Entities Redacted
            </span>
            <Lock className="h-5 w-5 text-amber-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-amber-400">
            {compliance?.total_pii_redacted ?? '—'}
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Strict zero-leakage guarantee
          </p>
        </div>

        <div className="rounded-xl border border-slate-800/80 bg-slate-900/60 p-4 backdrop-blur-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
              Weekly Queries
            </span>
            <MessageSquare className="h-5 w-5 text-purple-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-white">
            {analytics?.query_volume.total ?? '—'}
          </div>
          <p className="mt-1 text-xs text-slate-500">Grounded RAG queries</p>
        </div>
      </div>

      {/* Redaction Breakdown Badges */}
      {analytics?.redaction_stats?.by_type &&
        Object.keys(analytics.redaction_stats.by_type).length > 0 && (
          <div className="rounded-xl border border-slate-800/60 bg-slate-900/40 p-4">
            <div className="mb-3 text-xs font-medium uppercase tracking-wider text-slate-400">
              Redaction Entities Summary:
            </div>
            <div className="flex flex-wrap gap-2">
              {Object.entries(analytics.redaction_stats.by_type).map(
                ([type, count]) => (
                  <span
                    key={type}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-slate-800 bg-slate-950 px-3 py-1 text-xs font-medium text-slate-200"
                  >
                    <span className="font-mono text-amber-400">
                      &lt;{type}&gt;
                    </span>
                    <span className="text-slate-500">|</span>
                    <span className="font-bold text-emerald-400">{count}</span>
                  </span>
                )
              )}
            </div>
          </div>
        )}

      {/* Filter Bar */}
      <div className="flex items-center gap-3">
        <label
          htmlFor="audit-action-filter"
          className="text-xs font-medium text-slate-400"
        >
          Filter Action:
        </label>
        <select
          id="audit-action-filter"
          value={actionFilter}
          onChange={(e) => {
            setPage(1);
            setActionFilter(e.target.value);
          }}
          className="rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 text-xs text-slate-200 focus:outline-none focus:ring-1 focus:ring-emerald-500"
        >
          <option value="">All Actions</option>
          <option value="USER_LOGIN">User Login</option>
          <option value="USER_LOGOUT">User Logout</option>
          <option value="USER_CREATED">User Created</option>
          <option value="USER_UPDATED">User Updated</option>
          <option value="USER_DEACTIVATED">User Deactivated</option>
          <option value="DOCUMENT_UPLOAD">Document Upload</option>
          <option value="DOCUMENT_DELETE">Document Delete</option>
          <option value="QUERY_SUBMITTED">Query Submitted</option>
          <option value="RESPONSE_GENERATED">Response Generated</option>
        </select>
      </div>

      {/* Audit Log Table */}
      <div className="overflow-hidden rounded-xl border border-slate-800/80 bg-slate-900/60 backdrop-blur-sm">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm text-slate-300">
            <thead className="border-b border-slate-800 bg-slate-950/60 text-xs uppercase tracking-wider text-slate-400">
              <tr>
                <th className="px-6 py-4">Status</th>
                <th className="px-6 py-4">Action Type</th>
                <th className="px-6 py-4">Actor</th>
                <th className="px-6 py-4">IP Address</th>
                <th className="px-6 py-4">Timestamp</th>
                <th className="px-6 py-4 text-right">Details</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 font-medium">
              {isLoading && logs.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-12 text-center text-slate-500">
                    <RefreshCw className="mx-auto mb-2 h-6 w-6 animate-spin text-emerald-500" />
                    Fetching audit events...
                  </td>
                </tr>
              ) : logs.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-12 text-center text-slate-500">
                    No audit records match the current filter.
                  </td>
                </tr>
              ) : (
                logs.map((event) => (
                  <tr
                    key={event.id}
                    className="transition hover:bg-slate-800/30"
                  >
                    <td className="px-6 py-4">
                      {event.success ? (
                        <span className="inline-flex items-center gap-1 text-xs text-emerald-400">
                          <CheckCircle2 className="h-3.5 w-3.5" /> Success
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-xs text-rose-400">
                          <XCircle className="h-3.5 w-3.5" /> Failure
                        </span>
                      )}
                    </td>
                    <td className="px-6 py-4">
                      <span
                        className={`inline-block rounded-full border px-2.5 py-0.5 text-xs font-semibold ${actionColor(event.action_type)}`}
                      >
                        {event.action_type}
                      </span>
                    </td>
                    <td className="px-6 py-4">
                      <div className="font-semibold text-slate-200">
                        {event.actor_email || 'System'}
                      </div>
                    </td>
                    <td className="px-6 py-4 font-mono text-xs text-slate-400">
                      {event.ip_address || '—'}
                    </td>
                    <td className="px-6 py-4 text-xs text-slate-400">
                      {new Date(event.timestamp).toLocaleString()}
                    </td>
                    <td className="px-6 py-4 text-right">
                      <button
                        type="button"
                        onClick={() => setSelectedEvent(event)}
                        className="inline-flex items-center gap-1 rounded bg-slate-800 px-2.5 py-1 text-xs text-slate-300 transition hover:bg-slate-700"
                      >
                        <Eye className="h-3.5 w-3.5" /> Inspect
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Pagination Bar */}
      {totalLogs > AUDIT_PAGE_SIZE && (
        <div className="flex items-center justify-between text-xs text-slate-400">
          <span>
            Page {page} of {totalPages} ({totalLogs} total events)
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 hover:bg-slate-800 disabled:opacity-50"
            >
              <ChevronLeft className="h-3.5 w-3.5" />
              Previous
            </button>
            <button
              type="button"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 hover:bg-slate-800 disabled:opacity-50"
            >
              Next
              <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      )}

      {/* Inspector Modal */}
      {selectedEvent && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-sm">
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="audit-inspector-title"
            className="max-h-[90vh] w-full max-w-2xl space-y-4 overflow-y-auto rounded-xl border border-slate-800 bg-slate-900 p-6 shadow-2xl"
          >
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <h2
                id="audit-inspector-title"
                className="flex items-center gap-2 text-base font-bold text-white"
              >
                <ShieldCheck className="h-5 w-5 text-emerald-400" /> Audit Event
                Inspector
              </h2>
              <button
                type="button"
                aria-label="Close audit event inspector"
                onClick={() => setSelectedEvent(null)}
                className="text-slate-400 hover:text-white"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="grid grid-cols-2 gap-4 text-xs">
              <div>
                <span className="block text-slate-500">Event ID:</span>
                <span className="font-mono text-slate-300">
                  {selectedEvent.id}
                </span>
              </div>
              <div>
                <span className="block text-slate-500">Action Type:</span>
                <span className="font-semibold text-emerald-400">
                  {selectedEvent.action_type}
                </span>
              </div>
              <div>
                <span className="block text-slate-500">Actor:</span>
                <span className="text-slate-300">
                  {selectedEvent.actor_email || 'System'}
                </span>
              </div>
              <div>
                <span className="block text-slate-500">Timestamp:</span>
                <span className="text-slate-300">
                  {formatIsoSafe(selectedEvent.timestamp)}
                </span>
              </div>
              <div className="col-span-2">
                <span className="block text-slate-500">User Agent:</span>
                <span className="break-all font-mono text-[11px] text-slate-400">
                  {selectedEvent.user_agent || '—'}
                </span>
              </div>
            </div>

            {selectedEvent.error_detail && (
              <div>
                <span className="mb-1 block text-xs font-semibold text-rose-400">
                  Error Detail:
                </span>
                <div className="rounded border border-rose-900/60 bg-rose-950/40 p-2.5 font-mono text-xs text-rose-300">
                  {selectedEvent.error_detail}
                </div>
              </div>
            )}

            <div>
              <span className="mb-1 block text-xs font-semibold text-slate-400">
                Request Metadata:
              </span>
              <pre className="overflow-x-auto rounded-lg border border-slate-800 bg-slate-950 p-3 font-mono text-xs text-slate-300">
                {JSON.stringify(selectedEvent.request_metadata, null, 2)}
              </pre>
            </div>

            <div>
              <span className="mb-1 block text-xs font-semibold text-slate-400">
                Response Metadata:
              </span>
              <pre className="overflow-x-auto rounded-lg border border-slate-800 bg-slate-950 p-3 font-mono text-xs text-slate-300">
                {JSON.stringify(selectedEvent.response_metadata, null, 2)}
              </pre>
            </div>

            {selectedEvent.source_refs &&
              selectedEvent.source_refs.length > 0 && (
                <div>
                  <span className="mb-1 block text-xs font-semibold text-slate-400">
                    Source References:
                  </span>
                  <pre className="overflow-x-auto rounded-lg border border-slate-800 bg-slate-950 p-3 font-mono text-xs text-slate-300">
                    {JSON.stringify(selectedEvent.source_refs, null, 2)}
                  </pre>
                </div>
              )}

            <div className="flex justify-end border-t border-slate-800 pt-3">
              <button
                type="button"
                onClick={() => setSelectedEvent(null)}
                className="rounded-lg bg-slate-800 px-4 py-2 text-xs font-medium text-white transition hover:bg-slate-700"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
