import { apiFetch } from './api';
import type { DocumentListResponse } from '../types/document';

export async function fetchDocuments(
  page = 1,
  pageSize = 50
): Promise<DocumentListResponse> {
  return apiFetch<DocumentListResponse>(
    `/api/v1/documents?page=${page}&page_size=${pageSize}`
  );
}

export async function uploadDocument(
  file: File,
  department: string
): Promise<void> {
  const formData = new FormData();
  formData.append('file', file);
  if (department) {
    formData.append('tags', JSON.stringify({ department }));
  }

  await apiFetch('/api/v1/documents', {
    method: 'POST',
    body: formData,
  });
}

export async function deleteDocument(documentId: string): Promise<void> {
  await apiFetch(`/api/v1/documents/${documentId}`, {
    method: 'DELETE',
  });
}
