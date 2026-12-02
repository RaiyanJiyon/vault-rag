import type { UserRole } from './auth';

export type { UserRole };

export interface AdminUserRecord {
  id: string;
  email: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
  last_login_at: string | null;
}

export interface UserListResponse {
  total: number;
  page?: number;
  page_size?: number;
  items: AdminUserRecord[];
}

export interface UserCreatePayload {
  email: string;
  password: string;
  role: UserRole;
}

export interface UserUpdatePayload {
  role?: UserRole;
  is_active?: boolean;
}

export interface AuditEventItem {
  id: string;
  actor_id: string | null;
  actor_email: string | null;
  action_type: string;
  timestamp: string;
  ip_address: string | null;
  user_agent: string | null;
  request_metadata: Record<string, unknown>;
  response_metadata: Record<string, unknown>;
  source_refs: unknown[];
  success: boolean;
  error_detail: string | null;
}

export interface AuditListResponse {
  total: number;
  page: number;
  page_size: number;
  items: AuditEventItem[];
}

export interface ComplianceSummary {
  total_documents: number;
  documents_fully_indexed: number;
  documents_failed: number;
  total_chunks: number;
  total_pii_redacted: number;
  recent_audit_events: Array<{
    id: string;
    action_type: string;
    timestamp: string;
    actor_email: string | null;
    success: boolean;
  }>;
}

export interface AnalyticsResponse {
  period: string;
  query_volume: {
    total: number;
    period: string;
  };
  top_documents: Array<{
    document_id: string;
    filename: string;
    query_hits: number;
  }>;
  redaction_stats: {
    total_entities_redacted: number;
    by_type: Record<string, number>;
  };
}
