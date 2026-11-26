import type { SourceCitation } from '../types/chat';
import { getStoredToken } from './api';

interface StreamCallbacks {
  onMetadata?: (data: {
    query_id: string;
    sources: SourceCitation[];
    confidence_score: number | null;
  }) => void;
  onToken?: (token: string) => void;
  onRefusal?: (data: {
    query_id: string;
    answer: string;
    refusal_reason: string;
  }) => void;
  onDone?: (data: { finish_reason: string; latency_ms: number }) => void;
  onError?: (error: Error) => void;
}

export async function streamQuery(
  query: string,
  callbacks: StreamCallbacks,
  signal?: AbortSignal,
  topK = 5
): Promise<void> {
  const token = getStoredToken();
  const headers = new Headers({
    'Content-Type': 'application/json',
  });

  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  const response = await fetch('/api/v1/query/stream', {
    method: 'POST',
    headers,
    body: JSON.stringify({
      query,
      options: {
        top_k: topK,
        retrieval_strategy: 'hybrid',
      },
    }),
    signal,
  });

  if (!response.ok) {
    if (response.status === 401) {
      window.location.href = '/login';
    }
    const errText = await response.text();
    throw new Error(errText || 'Streaming query failed');
  }

  if (!response.body) {
    throw new Error('ReadableStream not supported by browser');
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';

  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const blocks = buffer.split('\n\n');
      buffer = blocks.pop() || '';

      for (const block of blocks) {
        if (!block.trim()) continue;

        let eventType = 'message';
        let dataStr = '';

        const lines = block.split('\n');
        for (const line of lines) {
          if (line.startsWith('event: ')) {
            eventType = line.replace('event: ', '').trim();
          } else if (line.startsWith('data: ')) {
            dataStr = line.replace('data: ', '').trim();
          }
        }

        if (!dataStr) continue;

        try {
          const parsed = JSON.parse(dataStr);
          if (eventType === 'metadata' && callbacks.onMetadata) {
            callbacks.onMetadata(parsed);
          } else if (eventType === 'token' && callbacks.onToken) {
            callbacks.onToken(parsed.token);
          } else if (eventType === 'refusal' && callbacks.onRefusal) {
            callbacks.onRefusal(parsed);
          } else if (eventType === 'done' && callbacks.onDone) {
            callbacks.onDone(parsed);
          }
        } catch {
          // ignore incomplete JSON fragments
        }
      }
    }
  } catch (err: unknown) {
    if (callbacks.onError && err instanceof Error) {
      callbacks.onError(err);
    }
  } finally {
    reader.releaseLock();
  }
}
