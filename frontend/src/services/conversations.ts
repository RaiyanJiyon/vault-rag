import { apiFetch } from './api';
import type {
  ConversationDetail,
  ConversationPage,
  ConversationSummary,
} from '../types/conversation';

export async function createConversation(): Promise<
  Pick<ConversationSummary, 'id' | 'title'>
> {
  return apiFetch<Pick<ConversationSummary, 'id' | 'title'>>(
    '/api/v1/conversations',
    {
      method: 'POST',
      body: JSON.stringify({}),
    }
  );
}

export async function fetchConversations(
  page = 1,
  pageSize = 50,
  signal?: AbortSignal
): Promise<ConversationPage> {
  return apiFetch<ConversationPage>(
    `/api/v1/conversations?page=${page}&page_size=${pageSize}`,
    { signal }
  );
}

export async function fetchConversation(
  id: string,
  signal?: AbortSignal
): Promise<ConversationDetail> {
  return apiFetch<ConversationDetail>(`/api/v1/conversations/${id}`, {
    signal,
  });
}

export async function deleteConversation(id: string): Promise<void> {
  await apiFetch<void>(`/api/v1/conversations/${id}`, { method: 'DELETE' });
}

export async function updateConversation(
  id: string,
  updates: { title?: string; is_pinned?: boolean }
): Promise<ConversationSummary> {
  return apiFetch<ConversationSummary>(`/api/v1/conversations/${id}`, {
    method: 'PATCH',
    body: JSON.stringify(updates),
  });
}
