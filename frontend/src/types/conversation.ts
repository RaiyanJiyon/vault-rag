import type { SourceCitation } from './chat';

export interface ConversationSummary {
  id: string;
  title: string;
  is_pinned: boolean;
  created_at: string;
  updated_at: string;
}

export interface ConversationMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  sources: SourceCitation[];
  confidence_score: number | null;
  is_refusal: boolean;
  refusal_reason: string | null;
  latency_ms: number | null;
  created_at: string;
}

export interface ConversationDetail extends ConversationSummary {
  messages: ConversationMessage[];
}

export interface ConversationPage {
  total: number;
  page: number;
  page_size: number;
  items: ConversationSummary[];
}
