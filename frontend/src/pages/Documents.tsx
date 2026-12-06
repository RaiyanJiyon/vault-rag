import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  FileText,
  Upload,
  RefreshCw,
  Search,
  Trash2,
  AlertCircle,
  Clock,
  Layers,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import type { DocumentItem } from '../types/document';
import { fetchDocuments, deleteDocument } from '../services/documents';
import { UploadModal } from '../components/UploadModal';
import { DeleteModal } from '../components/DeleteModal';
import { Alert, AlertDescription } from '../components/ui/alert';
import { Badge } from '../components/ui/badge';
import { Button } from '../components/ui/button';
import { Input } from '../components/ui/input';
import { Label } from '../components/ui/label';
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
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from '../components/ui/tooltip';

const UUID_PREFIX_RE =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}_/i;
const PAGE_SIZE = 20;

function getDisplayName(doc: DocumentItem): string {
  if (doc.original_name) return doc.original_name;
  return doc.filename.replace(UUID_PREFIX_RE, '');
}

export function Documents() {
  const { isAdmin } = useAuth();
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [isLoading, setIsLoading] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Search & Filter
  const [searchQuery, setSearchQuery] = useState('');
  const [departmentFilter, setDepartmentFilter] = useState('All');

  // Modals
  const [isUploadOpen, setIsUploadOpen] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<DocumentItem | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  const loadAbortRef = useRef<AbortController | null>(null);

  const loadDocuments = useCallback(
    async (targetPage = page, manual = false) => {
      loadAbortRef.current?.abort();
      const controller = new AbortController();
      loadAbortRef.current = controller;
      if (manual) setIsRefreshing(true);

      try {
        const data = await fetchDocuments(
          targetPage,
          PAGE_SIZE,
          controller.signal
        );
        setError(null);
        setDocuments(data.items);
        setTotal(data.total);
      } catch (err: unknown) {
        if (err instanceof DOMException && err.name === 'AbortError') return;
        setError(
          err instanceof Error ? err.message : 'Failed to load documents'
        );
      } finally {
        setIsLoading(false);
        setIsRefreshing(false);
      }
    },
    [page]
  );

  useEffect(() => {
    const controller = new AbortController();
    loadAbortRef.current?.abort();
    loadAbortRef.current = controller;

    fetchDocuments(page, PAGE_SIZE, controller.signal)
      .then((data) => {
        setError(null);
        setDocuments(data.items);
        setTotal(data.total);
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === 'AbortError') return;
        setError(
          err instanceof Error ? err.message : 'Failed to load documents'
        );
      })
      .finally(() => {
        setIsLoading(false);
      });

    return () => {
      controller.abort();
    };
  }, [page]);

  const hasPending = documents.some(
    (d) => d.status === 'pending' || d.status === 'processing'
  );

  // Safe polling with recursive timeout, AbortController, and error backoff
  useEffect(() => {
    if (!hasPending) return;
    let active = true;
    let timerId: number | undefined;
    const controller = new AbortController();

    const poll = async () => {
      try {
        const data = await fetchDocuments(page, PAGE_SIZE, controller.signal);
        if (!active) return;
        setError(null);
        setDocuments(data.items);
        setTotal(data.total);
        if (
          data.items.some(
            (d) => d.status === 'pending' || d.status === 'processing'
          )
        ) {
          timerId = window.setTimeout(() => void poll(), 3000);
        }
      } catch (err: unknown) {
        if (
          !active ||
          (err instanceof DOMException && err.name === 'AbortError')
        ) {
          return;
        }
        setError(
          err instanceof Error ? err.message : 'Failed to load documents'
        );
        timerId = window.setTimeout(() => void poll(), 10000);
      }
    };

    timerId = window.setTimeout(() => void poll(), 3000);
    return () => {
      active = false;
      controller.abort();
      if (timerId !== undefined) window.clearTimeout(timerId);
    };
  }, [hasPending, page]);

  const handleDelete = async () => {
    if (!deleteTarget) return;
    setIsDeleting(true);
    setDeleteError(null);
    try {
      await deleteDocument(deleteTarget.id);
      setDeleteTarget(null);
      await loadDocuments(page);
    } catch (err: unknown) {
      setDeleteError(err instanceof Error ? err.message : 'Delete failed');
    } finally {
      setIsDeleting(false);
    }
  };

  const filteredDocs = useMemo(() => {
    return documents.filter((doc) => {
      const displayName = getDisplayName(doc);
      const matchesSearch = displayName
        .toLowerCase()
        .includes(searchQuery.toLowerCase());
      const docDept = doc.tags.department || 'General';
      const matchesDept =
        departmentFilter === 'All' || docDept === departmentFilter;
      return matchesSearch && matchesDept;
    });
  }, [documents, searchQuery, departmentFilter]);

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  const formatSize = (bytes: number) => {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  };

  const renderStatusBadge = (
    status: DocumentItem['status'],
    errorMsg: string | null
  ) => {
    switch (status) {
      case 'indexed':
        return (
          <Badge variant="secondary" className="text-emerald-700">
            Indexed
          </Badge>
        );
      case 'processing':
        return (
          <Badge variant="secondary" className="text-blue-700">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-blue-400" />
            Processing
          </Badge>
        );
      case 'pending':
        return (
          <Badge variant="secondary" className="text-yellow-700">
            Pending
          </Badge>
        );
      case 'failed':
        return (
          <Badge variant="destructive" title={errorMsg || 'Failed'}>
            <AlertCircle className="h-3 w-3" />
            Failed
          </Badge>
        );
      default:
        return <span className="text-xs text-slate-500">{status}</span>;
    }
  };

  return (
    <div>
      {/* Top Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">
            Document Repository
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Secure, redacted enterprise documents indexed for RAG retrieval.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <Tooltip>
            <TooltipTrigger
              render={
                <Button
                  type="button"
                  variant="outline"
                  size="icon"
                  onClick={() => void loadDocuments(page, true)}
                  disabled={isRefreshing}
                  title="Refresh list"
                  aria-label="Refresh document list"
                  className="rounded-lg border border-slate-800 bg-slate-900 p-2 text-slate-400 hover:bg-slate-800 hover:text-white disabled:opacity-50"
                />
              }
            >
              <RefreshCw
                className={`h-4 w-4 ${isRefreshing ? 'animate-spin' : ''}`}
              />
            </TooltipTrigger>
            <TooltipContent>Refresh documents</TooltipContent>
          </Tooltip>

          {isAdmin && (
            <Button
              type="button"
              onClick={() => setIsUploadOpen(true)}
              className="flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground shadow-lg shadow-primary/20 hover:bg-primary/90"
            >
              <Upload className="h-4 w-4" />
              <span>Upload Document</span>
            </Button>
          )}
        </div>
      </div>

      {/* Error alert */}
      {error && (
        <Alert
          variant="destructive"
          className="mt-4 flex items-center gap-2 p-3"
        >
          <AlertCircle className="h-4 w-4 shrink-0" />
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      {/* Search & Filter Bar */}
      <div className="mt-6 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="relative max-w-md flex-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
          <Input
            type="text"
            aria-label="Search documents by name"
            placeholder="Search documents by name..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="h-10 w-full bg-background py-2 pl-9 pr-4 text-sm"
          />
        </div>

        <div className="flex items-center gap-2">
          <Label htmlFor="doc-dept-filter" className="text-xs text-slate-400">
            Department:
          </Label>
          <Select
            value={departmentFilter}
            onValueChange={(value) => {
              if (value) setDepartmentFilter(value);
            }}
          >
            <SelectTrigger
              id="doc-dept-filter"
              className="h-10 w-full sm:w-auto"
            >
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="All">All Departments</SelectItem>
              <SelectItem value="General">General</SelectItem>
              <SelectItem value="Engineering">Engineering</SelectItem>
              <SelectItem value="HR">HR</SelectItem>
              <SelectItem value="Finance">Finance</SelectItem>
              <SelectItem value="Legal">Legal</SelectItem>
              <SelectItem value="Operations">Operations</SelectItem>
            </SelectContent>
          </Select>
        </div>
      </div>

      {/* Table */}
      <div className="mt-4 overflow-hidden rounded-xl border border-slate-800 bg-slate-900/40">
        <Table className="text-left text-slate-300">
          <TableHeader className="bg-slate-900/80 text-xs font-semibold uppercase tracking-wider text-slate-400">
            <TableRow>
              <TableHead className="py-3.5 pl-6 pr-3">Document</TableHead>
              <TableHead className="px-3 py-3.5">Department</TableHead>
              <TableHead className="px-3 py-3.5">Size</TableHead>
              <TableHead className="px-3 py-3.5">Status</TableHead>
              <TableHead className="px-3 py-3.5">Chunks</TableHead>
              <TableHead className="px-3 py-3.5">Uploaded</TableHead>
              {isAdmin && (
                <TableHead className="py-3.5 pl-3 pr-6 text-right">
                  Actions
                </TableHead>
              )}
            </TableRow>
          </TableHeader>
          <TableBody>
            {isLoading ? (
              <TableRow>
                <TableCell
                  colSpan={isAdmin ? 7 : 6}
                  className="py-12 text-center text-slate-500"
                >
                  <div className="flex items-center justify-center gap-2">
                    <RefreshCw className="h-4 w-4 animate-spin text-emerald-500" />
                    <span>Loading repository...</span>
                  </div>
                </TableCell>
              </TableRow>
            ) : filteredDocs.length === 0 ? (
              <TableRow>
                <TableCell
                  colSpan={isAdmin ? 7 : 6}
                  className="py-12 text-center text-slate-500"
                >
                  No documents found matching your filter criteria.
                </TableCell>
              </TableRow>
            ) : (
              filteredDocs.map((doc) => {
                const displayName = getDisplayName(doc);

                return (
                  <TableRow key={doc.id}>
                    <TableCell className="py-4 pl-6 pr-3">
                      <div className="flex items-center gap-3">
                        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-500/10 text-emerald-400">
                          <FileText className="h-4 w-4" />
                        </div>
                        <div className="max-w-xs truncate sm:max-w-md">
                          <p className="truncate font-medium text-slate-200">
                            {displayName}
                          </p>
                          <p className="text-xs text-slate-500">
                            {doc.mime_type}
                          </p>
                        </div>
                      </div>
                    </TableCell>

                    <TableCell className="px-3 py-4">
                      <Badge variant="outline">
                        {doc.tags.department || 'General'}
                      </Badge>
                    </TableCell>

                    <TableCell className="px-3 py-4 text-slate-400">
                      {formatSize(doc.file_size)}
                    </TableCell>

                    <TableCell className="px-3 py-4">
                      {renderStatusBadge(doc.status, doc.error_message)}
                    </TableCell>

                    <TableCell className="px-3 py-4">
                      <div className="flex items-center gap-1.5 text-slate-400">
                        <Layers className="h-3.5 w-3.5" />
                        <span>{doc.chunk_count ?? '—'}</span>
                      </div>
                    </TableCell>

                    <TableCell className="px-3 py-4 text-xs text-slate-500">
                      <div className="flex items-center gap-1">
                        <Clock className="h-3 w-3" />
                        <span>
                          {new Date(doc.upload_ts).toLocaleDateString()}
                        </span>
                      </div>
                    </TableCell>

                    {isAdmin && (
                      <TableCell className="py-4 pl-3 pr-6 text-right">
                        <Tooltip>
                          <TooltipTrigger
                            render={
                              <Button
                                type="button"
                                variant="ghost"
                                size="icon-sm"
                                onClick={() => {
                                  setDeleteError(null);
                                  setDeleteTarget(doc);
                                }}
                                title="Delete document"
                                aria-label={`Delete ${displayName}`}
                                className="text-slate-500 hover:bg-red-500/10 hover:text-red-400"
                              />
                            }
                          >
                            <Trash2 className="h-4 w-4" />
                          </TooltipTrigger>
                          <TooltipContent>Delete document</TooltipContent>
                        </Tooltip>
                      </TableCell>
                    )}
                  </TableRow>
                );
              })
            )}
          </TableBody>
        </Table>
      </div>

      {/* Pagination Bar */}
      {total > PAGE_SIZE && (
        <div className="mt-4 flex items-center justify-between text-xs text-slate-400">
          <span>
            Page {page} of {totalPages} ({total} total documents)
          </span>
          <Pagination className="w-auto mx-0">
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

      {/* Modals */}
      <UploadModal
        isOpen={isUploadOpen}
        onClose={() => setIsUploadOpen(false)}
        onSuccess={() => void loadDocuments(1)}
      />

      <DeleteModal
        isOpen={!!deleteTarget}
        filename={deleteTarget ? getDisplayName(deleteTarget) : ''}
        isDeleting={isDeleting}
        error={deleteError}
        onConfirm={() => void handleDelete()}
        onCancel={() => {
          setDeleteError(null);
          setDeleteTarget(null);
        }}
      />
    </div>
  );
}
