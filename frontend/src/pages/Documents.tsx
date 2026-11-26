import { useEffect, useState, useMemo } from 'react';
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

export function Documents() {
  const { isAdmin } = useAuth();
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Search & Filter
  const [searchQuery, setSearchQuery] = useState('');
  const [departmentFilter, setDepartmentFilter] = useState('All');

  // Modals
  const [isUploadOpen, setIsUploadOpen] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<DocumentItem | null>(null);
  const [isDeleting, setIsDeleting] = useState(false);

  const loadDocuments = async () => {
    try {
      const data = await fetchDocuments();
      setError(null);
      setDocuments(data.items);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Failed to load documents');
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    let active = true;
    fetchDocuments()
      .then((data) => {
        if (active) {
          setError(null);
          setDocuments(data.items);
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setError(
            err instanceof Error ? err.message : 'Failed to load documents'
          );
        }
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  // Auto-refresh when any document is still processing
  useEffect(() => {
    const hasPending = documents.some(
      (d) => d.status === 'pending' || d.status === 'processing'
    );
    if (!hasPending) return;

    const interval = setInterval(() => {
      loadDocuments();
    }, 3000);

    return () => clearInterval(interval);
  }, [documents]);

  const handleDelete = async () => {
    if (!deleteTarget) return;
    setIsDeleting(true);
    try {
      await deleteDocument(deleteTarget.id);
      setDeleteTarget(null);
      await loadDocuments();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : 'Delete failed');
    } finally {
      setIsDeleting(false);
    }
  };

  const filteredDocs = useMemo(() => {
    return documents.filter((doc) => {
      const matchesSearch = doc.filename
        .toLowerCase()
        .includes(searchQuery.toLowerCase());
      const docDept = doc.tags.department || 'General';
      const matchesDept =
        departmentFilter === 'All' || docDept === departmentFilter;
      return matchesSearch && matchesDept;
    });
  }, [documents, searchQuery, departmentFilter]);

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
          <span className="inline-flex items-center rounded-full bg-emerald-500/10 px-2.5 py-0.5 text-xs font-medium text-emerald-400 ring-1 ring-inset ring-emerald-500/20">
            Indexed
          </span>
        );
      case 'processing':
        return (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-blue-500/10 px-2.5 py-0.5 text-xs font-medium text-blue-400 ring-1 ring-inset ring-blue-500/20">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-blue-400" />
            Processing
          </span>
        );
      case 'pending':
        return (
          <span className="inline-flex items-center rounded-full bg-yellow-500/10 px-2.5 py-0.5 text-xs font-medium text-yellow-400 ring-1 ring-inset ring-yellow-500/20">
            Pending
          </span>
        );
      case 'failed':
        return (
          <span
            title={errorMsg || 'Failed'}
            className="inline-flex items-center gap-1 rounded-full bg-red-500/10 px-2.5 py-0.5 text-xs font-medium text-red-400 ring-1 ring-inset ring-red-500/20"
          >
            <AlertCircle className="h-3 w-3" />
            Failed
          </span>
        );
      default:
        return <span className="text-xs text-slate-500">{status}</span>;
    }
  };

  return (
    <div className="p-8">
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
          <button
            onClick={loadDocuments}
            title="Refresh list"
            className="rounded-lg border border-slate-800 bg-slate-900 p-2 text-slate-400 hover:bg-slate-800 hover:text-white"
          >
            <RefreshCw className="h-4 w-4" />
          </button>

          {isAdmin && (
            <button
              onClick={() => setIsUploadOpen(true)}
              className="flex items-center gap-2 rounded-lg bg-emerald-600 px-4 py-2 text-sm font-semibold text-white shadow-lg shadow-emerald-950/50 hover:bg-emerald-500"
            >
              <Upload className="h-4 w-4" />
              <span>Upload Document</span>
            </button>
          )}
        </div>
      </div>

      {/* Error alert */}
      {error && (
        <div className="mt-4 flex items-center gap-2 rounded-lg border border-red-500/20 bg-red-500/10 p-3 text-sm text-red-400">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Search & Filter Bar */}
      <div className="mt-6 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="relative flex-1 max-w-md">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-500" />
          <input
            type="text"
            placeholder="Search documents by name..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full rounded-lg border border-slate-800 bg-slate-900 py-2 pl-9 pr-4 text-sm text-slate-200 placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
          />
        </div>

        <div className="flex items-center gap-2">
          <label className="text-xs text-slate-400">Department:</label>
          <select
            value={departmentFilter}
            onChange={(e) => setDepartmentFilter(e.target.value)}
            className="rounded-lg border border-slate-800 bg-slate-900 px-3 py-1.5 text-sm text-slate-200 focus:border-emerald-500 focus:outline-none"
          >
            <option value="All">All Departments</option>
            <option value="General">General</option>
            <option value="Engineering">Engineering</option>
            <option value="HR">HR</option>
            <option value="Finance">Finance</option>
            <option value="Legal">Legal</option>
            <option value="Operations">Operations</option>
          </select>
        </div>
      </div>

      {/* Table */}
      <div className="mt-4 overflow-hidden rounded-xl border border-slate-800 bg-slate-900/40">
        <table className="min-w-full divide-y divide-slate-800 text-left text-sm text-slate-300">
          <thead className="bg-slate-900/80 text-xs font-semibold uppercase tracking-wider text-slate-400">
            <tr>
              <th className="py-3.5 pl-6 pr-3">Document</th>
              <th className="px-3 py-3.5">Department</th>
              <th className="px-3 py-3.5">Size</th>
              <th className="px-3 py-3.5">Status</th>
              <th className="px-3 py-3.5">Chunks</th>
              <th className="px-3 py-3.5">Uploaded</th>
              {isAdmin && (
                <th className="py-3.5 pl-3 pr-6 text-right">Actions</th>
              )}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/60">
            {isLoading ? (
              <tr>
                <td
                  colSpan={isAdmin ? 7 : 6}
                  className="py-12 text-center text-slate-500"
                >
                  <div className="flex items-center justify-center gap-2">
                    <RefreshCw className="h-4 w-4 animate-spin text-emerald-500" />
                    <span>Loading repository...</span>
                  </div>
                </td>
              </tr>
            ) : filteredDocs.length === 0 ? (
              <tr>
                <td
                  colSpan={isAdmin ? 7 : 6}
                  className="py-12 text-center text-slate-500"
                >
                  No documents found matching your filter criteria.
                </td>
              </tr>
            ) : (
              filteredDocs.map((doc) => {
                const displayName = doc.filename.includes('_')
                  ? doc.filename.substring(doc.filename.indexOf('_') + 1)
                  : doc.filename;

                return (
                  <tr
                    key={doc.id}
                    className="hover:bg-slate-800/30 transition-colors"
                  >
                    <td className="py-4 pl-6 pr-3">
                      <div className="flex items-center gap-3">
                        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-500/10 text-emerald-400">
                          <FileText className="h-4 w-4" />
                        </div>
                        <div className="truncate max-w-xs sm:max-w-md">
                          <p className="truncate font-medium text-slate-200">
                            {displayName}
                          </p>
                          <p className="text-xs text-slate-500">
                            {doc.mime_type}
                          </p>
                        </div>
                      </div>
                    </td>

                    <td className="px-3 py-4">
                      <span className="rounded bg-slate-800 px-2 py-0.5 text-xs text-slate-300">
                        {doc.tags.department || 'General'}
                      </span>
                    </td>

                    <td className="px-3 py-4 text-slate-400">
                      {formatSize(doc.file_size)}
                    </td>

                    <td className="px-3 py-4">
                      {renderStatusBadge(doc.status, doc.error_message)}
                    </td>

                    <td className="px-3 py-4">
                      <div className="flex items-center gap-1.5 text-slate-400">
                        <Layers className="h-3.5 w-3.5" />
                        <span>{doc.chunk_count ?? '—'}</span>
                      </div>
                    </td>

                    <td className="px-3 py-4 text-xs text-slate-500">
                      <div className="flex items-center gap-1">
                        <Clock className="h-3 w-3" />
                        <span>
                          {new Date(doc.upload_ts).toLocaleDateString()}
                        </span>
                      </div>
                    </td>

                    {isAdmin && (
                      <td className="py-4 pl-3 pr-6 text-right">
                        <button
                          onClick={() => setDeleteTarget(doc)}
                          title="Delete document"
                          className="rounded-lg p-1.5 text-slate-500 hover:bg-red-500/10 hover:text-red-400 transition-colors"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </td>
                    )}
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      {/* Modals */}
      <UploadModal
        isOpen={isUploadOpen}
        onClose={() => setIsUploadOpen(false)}
        onSuccess={loadDocuments}
      />

      <DeleteModal
        isOpen={!!deleteTarget}
        filename={deleteTarget?.filename || ''}
        isDeleting={isDeleting}
        onConfirm={handleDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
