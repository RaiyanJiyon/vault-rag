import { apiFetch } from './api';
import type {
  AdminUserRecord,
  UserListResponse,
  UserCreatePayload,
  UserUpdatePayload,
  AuditListResponse,
  ComplianceSummary,
  AnalyticsResponse,
} from '../types/admin';

export async function fetchUsers(
  page = 1,
  pageSize = 50,
  signal?: AbortSignal
): Promise<UserListResponse> {
  const params = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  });
  return apiFetch<UserListResponse>(
    `/api/v1/admin/users?${params.toString()}`,
    { signal }
  );
}

export async function createUser(
  payload: UserCreatePayload
): Promise<AdminUserRecord> {
  return apiFetch<AdminUserRecord>('/api/v1/admin/users', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function updateUser(
  id: string,
  payload: UserUpdatePayload
): Promise<AdminUserRecord> {
  return apiFetch<AdminUserRecord>(
    `/api/v1/admin/users/${encodeURIComponent(id)}`,
    {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }
  );
}

export async function deactivateUser(id: string): Promise<void> {
  await apiFetch<void>(`/api/v1/admin/users/${encodeURIComponent(id)}`, {
    method: 'DELETE',
  });
}

export interface AuditQueryParams {
  action_type?: string;
  actor_id?: string;
  from_ts?: string;
  to_ts?: string;
  page?: number;
  page_size?: number;
}

export async function fetchAuditLogs(
  params: AuditQueryParams = {},
  signal?: AbortSignal
): Promise<AuditListResponse> {
  const searchParams = new URLSearchParams();
  if (params.action_type) searchParams.set('action_type', params.action_type);
  if (params.actor_id) searchParams.set('actor_id', params.actor_id);
  if (params.from_ts) searchParams.set('from_ts', params.from_ts);
  if (params.to_ts) searchParams.set('to_ts', params.to_ts);
  if (params.page) searchParams.set('page', params.page.toString());
  if (params.page_size)
    searchParams.set('page_size', params.page_size.toString());

  const queryStr = searchParams.toString();
  const endpoint = `/api/v1/admin/audit${queryStr ? `?${queryStr}` : ''}`;
  return apiFetch<AuditListResponse>(endpoint, { signal });
}

export async function fetchComplianceSummary(
  signal?: AbortSignal
): Promise<ComplianceSummary> {
  return apiFetch<ComplianceSummary>('/api/v1/admin/compliance', { signal });
}

export async function fetchAnalytics(
  period: 'day' | 'week' | 'month' = 'week',
  signal?: AbortSignal
): Promise<AnalyticsResponse> {
  const params = new URLSearchParams({ period });
  return apiFetch<AnalyticsResponse>(
    `/api/v1/admin/analytics?${params.toString()}`,
    { signal }
  );
}
