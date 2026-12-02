import { apiFetch } from './api';
import type { DocumentListResponse } from '../types/document';

export async function fetchDocuments(
  page = 1,
  pageSize = 20,
  signal?: AbortSignal
): Promise<DocumentListResponse> {
  const params = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  });
  return apiFetch<DocumentListResponse>(
    `/api/v1/documents?${params.toString()}`,
    { signal }
  );
}

export async function uploadDocument(
  file: File,
  department: string,
  signal?: AbortSignal
): Promise<void> {
  const formData = new FormData();
  formData.append('file', file);
  if (department) {
    formData.append('tags', JSON.stringify({ department }));
  }

  await apiFetch('/api/v1/documents', {
    method: 'POST',
    body: formData,
    signal,
  });
}

export async function deleteDocument(documentId: string): Promise<void> {
  await apiFetch(`/api/v1/documents/${encodeURIComponent(documentId)}`, {
    method: 'DELETE',
  });
}
