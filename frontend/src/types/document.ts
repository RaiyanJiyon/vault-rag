export interface DocumentItem {
  id: string;
  filename: string;
  original_name?: string;
  file_size: number;
  mime_type: string;
  tags: {
    department?: string;
    [key: string]: unknown;
  };
  upload_ts: string;
  uploader_id: string;
  status: 'pending' | 'processing' | 'indexed' | 'failed' | 'deleted';
  chunk_count: number | null;
  error_message: string | null;
}

export interface DocumentListResponse {
  total: number;
  page: number;
  page_size: number;
  items: DocumentItem[];
}
