export interface SourceCitation {
  document_id: string;
  document_filename: string;
  chunk_index: number;
  page_number: number | null;
  section: string | null;
  relevance_score: number;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  timestamp: string;
  sources?: SourceCitation[];
  confidenceScore?: number | null;
  isRefusal?: boolean;
  refusalReason?: string | null;
  latencyMs?: number;
  isStreaming?: boolean;
}
