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
import { Alert, AlertDescription } from '../components/ui/alert';
import { Badge } from '../components/ui/badge';
import { Button } from '../components/ui/button';
import { Card, CardContent } from '../components/ui/card';
import { Label } from '../components/ui/label';
import {
  Sheet,
  SheetClose,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
} from '../components/ui/sheet';
import {
  Pagination,
  PaginationContent,
  PaginationItem,
  PaginationNext,
  PaginationPrevious,
} from '../components/ui/pagination';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '../components/ui/select';
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '../components/ui/table';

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
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => void loadData()}
          disabled={isLoading}
          className="flex items-center gap-2 self-start rounded-lg border border-slate-800 bg-slate-900 px-3 py-2 text-sm font-medium text-slate-300 transition hover:bg-slate-800 sm:self-auto"
        >
          <RefreshCw className={`h-4 w-4 ${isLoading ? 'animate-spin' : ''}`} />
          Refresh
        </Button>
      </div>

      {error && (
        <Alert variant="destructive" className="flex items-center gap-3 p-4">
          <AlertCircle className="h-5 w-5 shrink-0" />
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      {/* Compliance Overview Stat Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card className="border-0 shadow-sm">
          <CardContent className="p-4">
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
          </CardContent>
        </Card>

        <Card className="border-0 shadow-sm">
          <CardContent className="p-4">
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
          </CardContent>
        </Card>

        <Card className="border-0 shadow-sm">
          <CardContent className="p-4">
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
          </CardContent>
        </Card>

        <Card className="border-0 shadow-sm">
          <CardContent className="p-4">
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
          </CardContent>
        </Card>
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
                  <Badge
                    key={type}
                    variant="outline"
                    className="h-auto rounded-lg bg-background px-3 py-1 text-xs font-medium text-slate-200"
                  >
                    <span className="font-mono text-amber-400">
                      &lt;{type}&gt;
                    </span>
                    <span className="text-slate-500">|</span>
                    <span className="font-bold text-emerald-400">{count}</span>
                  </Badge>
                )
              )}
            </div>
          </div>
        )}

      {/* Filter Bar */}
      <div className="flex items-center gap-3">
        <Label
          htmlFor="audit-action-filter"
          className="text-xs font-medium text-slate-400"
        >
          Filter Action:
        </Label>
        <Select
          value={actionFilter || 'all'}
          onValueChange={(value) => {
            setPage(1);
            setActionFilter(value === 'all' || value === null ? '' : value);
          }}
        >
          <SelectTrigger id="audit-action-filter" className="h-9 w-48 text-xs">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All Actions</SelectItem>
            <SelectItem value="USER_LOGIN">User Login</SelectItem>
            <SelectItem value="USER_LOGOUT">User Logout</SelectItem>
            <SelectItem value="USER_CREATED">User Created</SelectItem>
            <SelectItem value="USER_UPDATED">User Updated</SelectItem>
            <SelectItem value="USER_DEACTIVATED">User Deactivated</SelectItem>
            <SelectItem value="DOCUMENT_UPLOAD">Document Upload</SelectItem>
            <SelectItem value="DOCUMENT_DELETE">Document Delete</SelectItem>
            <SelectItem value="QUERY_SUBMITTED">Query Submitted</SelectItem>
            <SelectItem value="RESPONSE_GENERATED">
              Response Generated
            </SelectItem>
          </SelectContent>
        </Select>
      </div>

      {/* Audit Log Table */}
      <div className="overflow-hidden rounded-xl border border-slate-800/80 bg-slate-900/60 backdrop-blur-sm">
        <Table className="text-left text-slate-300">
          <TableHeader className="bg-slate-950/60 text-xs uppercase tracking-wider text-slate-400">
            <TableRow>
              <TableHead className="px-6 py-4">Status</TableHead>
              <TableHead className="px-6 py-4">Action Type</TableHead>
              <TableHead className="px-6 py-4">Actor</TableHead>
              <TableHead className="px-6 py-4">IP Address</TableHead>
              <TableHead className="px-6 py-4">Timestamp</TableHead>
              <TableHead className="px-6 py-4 text-right">Details</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody className="font-medium">
            {isLoading && logs.length === 0 ? (
              <TableRow>
                <TableCell
                  colSpan={6}
                  className="py-12 text-center text-slate-500"
                >
                  <RefreshCw className="mx-auto mb-2 h-6 w-6 animate-spin text-emerald-500" />
                  Fetching audit events...
                </TableCell>
              </TableRow>
            ) : logs.length === 0 ? (
              <TableRow>
                <TableCell
                  colSpan={6}
                  className="py-12 text-center text-slate-500"
                >
                  No audit records match the current filter.
                </TableCell>
              </TableRow>
            ) : (
              logs.map((event) => (
                <TableRow key={event.id}>
                  <TableCell className="px-6 py-4">
                    {event.success ? (
                      <Badge variant="secondary" className="text-emerald-700">
                        <CheckCircle2 className="h-3.5 w-3.5" />
                        Success
                      </Badge>
                    ) : (
                      <Badge variant="destructive">
                        <XCircle className="h-3.5 w-3.5" />
                        Failure
                      </Badge>
                    )}
                  </TableCell>
                  <TableCell className="px-6 py-4">
                    <Badge
                      variant="outline"
                      className={actionColor(event.action_type)}
                    >
                      {event.action_type}
                    </Badge>
                  </TableCell>
                  <TableCell className="px-6 py-4">
                    <div className="font-semibold text-slate-200">
                      {event.actor_email || 'System'}
                    </div>
                  </TableCell>
                  <TableCell className="px-6 py-4 font-mono text-xs text-slate-400">
                    {event.ip_address || '—'}
                  </TableCell>
                  <TableCell className="px-6 py-4 text-xs text-slate-400">
                    {new Date(event.timestamp).toLocaleString()}
                  </TableCell>
                  <TableCell className="px-6 py-4 text-right">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setSelectedEvent(event)}
                    >
                      <Eye className="h-3.5 w-3.5" /> Inspect
                    </Button>
                  </TableCell>
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </div>

      {/* Pagination Bar */}
      {totalLogs > AUDIT_PAGE_SIZE && (
        <div className="flex items-center justify-between text-xs text-slate-400">
          <span>
            Page {page} of {totalPages} ({totalLogs} total events)
          </span>
          <Pagination className="mx-0 w-auto">
            <PaginationContent>
              <PaginationItem>
                <PaginationPrevious
                  href="#"
                  aria-disabled={page <= 1}
                  className={page <= 1 ? 'pointer-events-none opacity-50' : ''}
                  onClick={(event) => {
                    event.preventDefault();
                    if (page > 1) setPage((current) => current - 1);
                  }}
                />
              </PaginationItem>
              <PaginationItem>
                <PaginationNext
                  href="#"
                  aria-disabled={page >= totalPages}
                  className={
                    page >= totalPages ? 'pointer-events-none opacity-50' : ''
                  }
                  onClick={(event) => {
                    event.preventDefault();
                    if (page < totalPages) setPage((current) => current + 1);
                  }}
                />
              </PaginationItem>
            </PaginationContent>
          </Pagination>
        </div>
      )}

      {/* Audit event inspector drawer */}
      <Sheet
        open={!!selectedEvent}
        onOpenChange={(open) => {
          if (!open) setSelectedEvent(null);
        }}
      >
        {selectedEvent && (
          <SheetContent
            side="right"
            className="gap-0 overflow-hidden p-0"
            style={{ width: 'min(46rem, 100vw)', maxWidth: '100vw' }}
          >
            <SheetHeader className="border-b border-border p-5 pr-14 sm:p-6">
              <SheetTitle className="flex items-center gap-2 text-base font-bold">
                <ShieldCheck className="h-5 w-5 text-emerald-400" /> Audit Event
                Inspector
              </SheetTitle>
              <SheetDescription>
                Event metadata and recorded request details.
              </SheetDescription>
            </SheetHeader>

            <div className="min-h-0 flex-1 space-y-5 overflow-y-auto p-5 sm:p-6">
              <div className="grid grid-cols-1 gap-x-6 gap-y-4 text-xs sm:grid-cols-2">
                <div className="min-w-0">
                  <span className="mb-1 block text-muted-foreground">
                    Event ID
                  </span>
                  <span className="block break-all font-mono text-foreground">
                    {selectedEvent.id}
                  </span>
                </div>
                <div className="min-w-0">
                  <span className="mb-1 block text-muted-foreground">
                    Action type
                  </span>
                  <span className="block break-words font-semibold text-secondary-foreground">
                    {selectedEvent.action_type}
                  </span>
                </div>
                <div className="min-w-0">
                  <span className="mb-1 block text-muted-foreground">
                    Actor
                  </span>
                  <span className="block break-words text-foreground">
                    {selectedEvent.actor_email || 'System'}
                  </span>
                </div>
                <div className="min-w-0">
                  <span className="mb-1 block text-muted-foreground">
                    Timestamp
                  </span>
                  <span className="block break-all text-foreground">
                    {formatIsoSafe(selectedEvent.timestamp)}
                  </span>
                </div>
                <div className="col-span-full min-w-0">
                  <span className="mb-1 block text-muted-foreground">
                    User agent
                  </span>
                  <span className="block break-all font-mono text-[11px] leading-relaxed text-muted-foreground">
                    {selectedEvent.user_agent || '—'}
                  </span>
                </div>
              </div>

              {selectedEvent.error_detail && (
                <section className="space-y-2">
                  <h3 className="text-xs font-semibold text-destructive">
                    Error detail
                  </h3>
                  <Alert variant="destructive" className="font-mono text-xs">
                    <AlertDescription className="break-words">
                      {selectedEvent.error_detail}
                    </AlertDescription>
                  </Alert>
                </section>
              )}

              <section className="min-w-0 space-y-2">
                <h3 className="text-xs font-semibold text-muted-foreground">
                  Request metadata
                </h3>
                <pre className="max-h-64 overflow-auto whitespace-pre-wrap break-words rounded-lg border border-border bg-muted p-4 font-mono text-xs leading-relaxed text-foreground [overflow-wrap:anywhere]">
                  {JSON.stringify(selectedEvent.request_metadata, null, 2)}
                </pre>
              </section>

              <section className="min-w-0 space-y-2">
                <h3 className="text-xs font-semibold text-muted-foreground">
                  Response metadata
                </h3>
                <pre className="max-h-64 overflow-auto whitespace-pre-wrap break-words rounded-lg border border-border bg-muted p-4 font-mono text-xs leading-relaxed text-foreground [overflow-wrap:anywhere]">
                  {JSON.stringify(selectedEvent.response_metadata, null, 2)}
                </pre>
              </section>

              {selectedEvent.source_refs &&
                selectedEvent.source_refs.length > 0 && (
                  <section className="min-w-0 space-y-2">
                    <h3 className="text-xs font-semibold text-muted-foreground">
                      Source references
                    </h3>
                    <pre className="max-h-64 overflow-auto whitespace-pre-wrap break-words rounded-lg border border-border bg-muted p-4 font-mono text-xs leading-relaxed text-foreground [overflow-wrap:anywhere]">
                      {JSON.stringify(selectedEvent.source_refs, null, 2)}
                    </pre>
                  </section>
                )}
            </div>

            <SheetFooter className="mt-0 border-t border-border p-4 sm:flex-row sm:justify-end">
              <SheetClose
                render={
                  <Button type="button" variant="outline">
                    Close
                  </Button>
                }
              />
            </SheetFooter>
          </SheetContent>
        )}
      </Sheet>
    </div>
  );
}
