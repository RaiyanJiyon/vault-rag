import { useEffect, useState } from 'react';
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

export function AuditTrail() {
  const [logs, setLogs] = useState<AuditEventItem[]>([]);
  const [compliance, setCompliance] = useState<ComplianceSummary | null>(null);
  const [analytics, setAnalytics] = useState<AnalyticsResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Filters
  const [actionFilter, setActionFilter] = useState<string>('');
  const [selectedEvent, setSelectedEvent] = useState<AuditEventItem | null>(
    null
  );

  const loadData = async () => {
    setIsLoading(true);
    setError(null);
    try {
      const [auditRes, compRes, analRes] = await Promise.all([
        fetchAuditLogs({
          action_type: actionFilter || undefined,
          page_size: 50,
        }),
        fetchComplianceSummary(),
        fetchAnalytics('week'),
      ]);
      setLogs(auditRes.items);
      setCompliance(compRes);
      setAnalytics(analRes);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Failed to load audit data'
      );
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    let active = true;
    Promise.all([
      fetchAuditLogs({ action_type: actionFilter || undefined, page_size: 50 }),
      fetchComplianceSummary(),
      fetchAnalytics('week'),
    ])
      .then(([auditRes, compRes, analRes]) => {
        if (active) {
          setLogs(auditRes.items);
          setCompliance(compRes);
          setAnalytics(analRes);
          setError(null);
        }
      })
      .catch((err) => {
        if (active) {
          setError(
            err instanceof Error ? err.message : 'Failed to load audit data'
          );
        }
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });
    return () => {
      active = false;
    };
  }, [actionFilter]);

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
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-slate-800/80 pb-5">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white flex items-center gap-2.5">
            <ShieldCheck className="w-6 h-6 text-emerald-400" /> Compliance &
            Audit Trail
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Immutable log of all user actions, ingestion events, queries, and
            zero-PII security enforcement.
          </p>
        </div>
        <button
          onClick={loadData}
          disabled={isLoading}
          className="flex items-center gap-2 px-3 py-2 text-sm font-medium text-slate-300 bg-slate-900 border border-slate-800 rounded-lg hover:bg-slate-800 transition self-start sm:self-auto"
        >
          <RefreshCw className={`w-4 h-4 ${isLoading ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      {error && (
        <div className="flex items-center gap-3 p-4 bg-rose-500/10 border border-rose-500/30 rounded-xl text-rose-400 text-sm">
          <AlertCircle className="w-5 h-5 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Compliance Overview Stat Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-slate-900/60 border border-slate-800/80 rounded-xl p-4 backdrop-blur-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
              Indexed Documents
            </span>
            <FileCheck2 className="w-5 h-5 text-emerald-400" />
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

        <div className="bg-slate-900/60 border border-slate-800/80 rounded-xl p-4 backdrop-blur-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
              Indexed Chunks
            </span>
            <Database className="w-5 h-5 text-cyan-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-white">
            {compliance?.total_chunks ?? '—'}
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Dual-indexed across Qdrant & ES
          </p>
        </div>

        <div className="bg-slate-900/60 border border-slate-800/80 rounded-xl p-4 backdrop-blur-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
              PII Entities Redacted
            </span>
            <Lock className="w-5 h-5 text-amber-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-amber-400">
            {compliance?.total_pii_redacted ?? '—'}
          </div>
          <p className="mt-1 text-xs text-slate-500">
            Strict zero-leakage guarantee
          </p>
        </div>

        <div className="bg-slate-900/60 border border-slate-800/80 rounded-xl p-4 backdrop-blur-sm">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-slate-400">
              Weekly Queries
            </span>
            <MessageSquare className="w-5 h-5 text-purple-400" />
          </div>
          <div className="mt-2 text-2xl font-bold text-white">
            {analytics?.query_volume.total ?? '—'}
          </div>
          <p className="mt-1 text-xs text-slate-500">Grounded RAG queries</p>
        </div>
      </div>

      {/* Redaction Breakdown Badges */}
      {analytics &&
        Object.keys(analytics.redaction_stats.by_type).length > 0 && (
          <div className="bg-slate-900/40 border border-slate-800/60 rounded-xl p-4">
            <div className="text-xs font-medium uppercase tracking-wider text-slate-400 mb-3">
              Redaction Entities Summary:
            </div>
            <div className="flex flex-wrap gap-2">
              {Object.entries(analytics.redaction_stats.by_type).map(
                ([type, count]) => (
                  <span
                    key={type}
                    className="inline-flex items-center gap-1.5 px-3 py-1 rounded-lg text-xs font-medium bg-slate-950 border border-slate-800 text-slate-200"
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
        <label className="text-xs font-medium text-slate-400">
          Filter Action:
        </label>
        <select
          value={actionFilter}
          onChange={(e) => setActionFilter(e.target.value)}
          className="bg-slate-900 border border-slate-800 text-xs rounded-lg px-3 py-1.5 text-slate-200 focus:ring-1 focus:ring-emerald-500 focus:outline-none"
        >
          <option value="">All Actions</option>
          <option value="USER_LOGIN">User Login</option>
          <option value="DOCUMENT_UPLOAD">Document Upload</option>
          <option value="DOCUMENT_DELETE">Document Delete</option>
          <option value="QUERY_SUBMITTED">Query Submitted</option>
          <option value="RESPONSE_GENERATED">Response Generated</option>
        </select>
      </div>

      {/* Audit Log Table */}
      <div className="bg-slate-900/60 border border-slate-800/80 rounded-xl overflow-hidden backdrop-blur-sm">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm text-slate-300">
            <thead className="bg-slate-950/60 text-xs uppercase tracking-wider text-slate-400 border-b border-slate-800">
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
                  <td colSpan={6} className="text-center py-12 text-slate-500">
                    <RefreshCw className="w-6 h-6 animate-spin mx-auto mb-2 text-emerald-500" />
                    Fetching audit events...
                  </td>
                </tr>
              ) : logs.length === 0 ? (
                <tr>
                  <td colSpan={6} className="text-center py-12 text-slate-500">
                    No audit records match the current filter.
                  </td>
                </tr>
              ) : (
                logs.map((event) => (
                  <tr
                    key={event.id}
                    className="hover:bg-slate-800/30 transition"
                  >
                    <td className="px-6 py-4">
                      {event.success ? (
                        <span className="inline-flex items-center gap-1 text-xs text-emerald-400">
                          <CheckCircle2 className="w-3.5 h-3.5" /> Success
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-xs text-rose-400">
                          <XCircle className="w-3.5 h-3.5" /> Failure
                        </span>
                      )}
                    </td>
                    <td className="px-6 py-4">
                      <span
                        className={`inline-block px-2.5 py-0.5 rounded-full text-xs font-semibold border ${actionColor(event.action_type)}`}
                      >
                        {event.action_type}
                      </span>
                    </td>
                    <td className="px-6 py-4">
                      <div className="font-semibold text-slate-200">
                        {event.actor_email || 'System'}
                      </div>
                    </td>
                    <td className="px-6 py-4 text-xs font-mono text-slate-400">
                      {event.ip_address || '—'}
                    </td>
                    <td className="px-6 py-4 text-xs text-slate-400">
                      {new Date(event.timestamp).toLocaleString()}
                    </td>
                    <td className="px-6 py-4 text-right">
                      <button
                        onClick={() => setSelectedEvent(event)}
                        className="inline-flex items-center gap-1 text-xs px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 transition"
                      >
                        <Eye className="w-3.5 h-3.5" /> Inspect
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Inspector Modal */}
      {selectedEvent && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-950/80 backdrop-blur-sm">
          <div className="w-full max-w-2xl bg-slate-900 border border-slate-800 rounded-xl p-6 shadow-2xl space-y-4 max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <h2 className="text-base font-bold text-white flex items-center gap-2">
                <ShieldCheck className="w-5 h-5 text-emerald-400" /> Audit Event
                Inspector
              </h2>
              <button
                onClick={() => setSelectedEvent(null)}
                className="text-slate-400 hover:text-white"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="grid grid-cols-2 gap-4 text-xs">
              <div>
                <span className="text-slate-500 block">Event ID:</span>
                <span className="font-mono text-slate-300">
                  {selectedEvent.id}
                </span>
              </div>
              <div>
                <span className="text-slate-500 block">Action Type:</span>
                <span className="font-semibold text-emerald-400">
                  {selectedEvent.action_type}
                </span>
              </div>
              <div>
                <span className="text-slate-500 block">Actor:</span>
                <span className="text-slate-300">
                  {selectedEvent.actor_email}
                </span>
              </div>
              <div>
                <span className="text-slate-500 block">Timestamp:</span>
                <span className="text-slate-300">
                  {new Date(selectedEvent.timestamp).toISOString()}
                </span>
              </div>
              <div className="col-span-2">
                <span className="text-slate-500 block">User Agent:</span>
                <span className="text-slate-400 font-mono text-[11px] break-all">
                  {selectedEvent.user_agent || '—'}
                </span>
              </div>
            </div>

            {selectedEvent.error_detail && (
              <div>
                <span className="text-xs text-rose-400 font-semibold block mb-1">
                  Error Detail:
                </span>
                <div className="p-2.5 bg-rose-950/40 border border-rose-900/60 rounded text-xs text-rose-300 font-mono">
                  {selectedEvent.error_detail}
                </div>
              </div>
            )}

            <div>
              <span className="text-xs text-slate-400 font-semibold block mb-1">
                Request Metadata:
              </span>
              <pre className="p-3 bg-slate-950 border border-slate-800 rounded-lg text-xs font-mono text-slate-300 overflow-x-auto">
                {JSON.stringify(selectedEvent.request_metadata, null, 2)}
              </pre>
            </div>

            <div>
              <span className="text-xs text-slate-400 font-semibold block mb-1">
                Response Metadata:
              </span>
              <pre className="p-3 bg-slate-950 border border-slate-800 rounded-lg text-xs font-mono text-slate-300 overflow-x-auto">
                {JSON.stringify(selectedEvent.response_metadata, null, 2)}
              </pre>
            </div>

            {selectedEvent.source_refs &&
              selectedEvent.source_refs.length > 0 && (
                <div>
                  <span className="text-xs text-slate-400 font-semibold block mb-1">
                    Source References:
                  </span>
                  <pre className="p-3 bg-slate-950 border border-slate-800 rounded-lg text-xs font-mono text-slate-300 overflow-x-auto">
                    {JSON.stringify(selectedEvent.source_refs, null, 2)}
                  </pre>
                </div>
              )}

            <div className="flex justify-end pt-3 border-t border-slate-800">
              <button
                onClick={() => setSelectedEvent(null)}
                className="px-4 py-2 text-xs font-medium bg-slate-800 hover:bg-slate-700 text-white rounded-lg transition"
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
