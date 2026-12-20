import type { SourceCitation } from '../types/chat';
import {
  attemptSessionRefresh,
  buildAuthHeaders,
  extractErrorMessage,
} from './api';

interface StreamCallbacks {
  onMetadata?: (data: {
    query_id: string;
    sources: SourceCitation[];
    confidence_score: number | null;
  }) => void;
  onToken?: (token: string) => void;
  onReplace?: (data: { query_id: string; answer: string }) => void;
  onRefusal?: (data: {
    query_id: string;
    answer: string;
    refusal_reason: string;
  }) => void;
  onDone?: (data: { finish_reason: string; latency_ms: number }) => void;
  onError?: (error: Error) => void;
}

function processSseBlock(block: string, callbacks: StreamCallbacks): void {
  if (!block.trim()) return;

  let eventType = 'message';
  const dataLines: string[] = [];

  for (const line of block.split('\n')) {
    if (line.startsWith('event:')) {
      eventType = line.slice(6).trim();
    } else if (line.startsWith('data:')) {
      dataLines.push(line.slice(5).trimStart());
    }
  }

  if (dataLines.length === 0) return;
  const dataStr = dataLines.join('\n');

  let parsed: Record<string, unknown>;
  try {
    parsed = JSON.parse(dataStr) as Record<string, unknown>;
  } catch {
    return;
  }

  if (eventType === 'metadata' && Array.isArray(parsed.sources)) {
    callbacks.onMetadata?.(
      parsed as unknown as {
        query_id: string;
        sources: SourceCitation[];
        confidence_score: number | null;
      }
    );
  } else if (eventType === 'token' && typeof parsed.token === 'string') {
    callbacks.onToken?.(parsed.token);
  } else if (eventType === 'replace' && typeof parsed.answer === 'string') {
    callbacks.onReplace?.(
      parsed as unknown as { query_id: string; answer: string }
    );
  } else if (eventType === 'refusal' && typeof parsed.answer === 'string') {
    callbacks.onRefusal?.(
      parsed as unknown as {
        query_id: string;
        answer: string;
        refusal_reason: string;
      }
    );
  } else if (eventType === 'done') {
    callbacks.onDone?.(
      parsed as unknown as { finish_reason: string; latency_ms: number }
    );
  } else if (eventType === 'error') {
    const detail =
      typeof parsed.detail === 'string'
        ? parsed.detail
        : 'Streaming generation failed';
    callbacks.onError?.(new Error(detail));
  }
}

export async function streamQuery(
  query: string,
  callbacks: StreamCallbacks,
  signal?: AbortSignal,
  topK = 5,
  allowRefresh = true,
  conversationId?: string,
  replaceMessageId?: string
): Promise<void> {
  const response = await fetch('/api/v1/query/stream', {
    method: 'POST',
    headers: buildAuthHeaders('POST'),
    credentials: 'include',
    body: JSON.stringify({
      query,
      options: {
        top_k: topK,
        retrieval_strategy: 'hybrid',
        rerank: true,
      },
      ...(conversationId ? { conversation_id: conversationId } : {}),
      ...(replaceMessageId ? { replace_message_id: replaceMessageId } : {}),
    }),
    signal,
  });

  if (response.status === 401 && allowRefresh) {
    const refreshed = await attemptSessionRefresh();
    if (refreshed) {
      return streamQuery(
        query,
        callbacks,
        signal,
        topK,
        false,
        conversationId,
        replaceMessageId
      );
    }
  }

  if (!response.ok) {
    const detail = await extractErrorMessage(response);
    throw new Error(detail);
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

      buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n');
      const blocks = buffer.split('\n\n');
      buffer = blocks.pop() ?? '';

      for (const block of blocks) {
        processSseBlock(block, callbacks);
      }
    }

    buffer += decoder.decode().replace(/\r\n/g, '\n');
    if (buffer.trim()) {
      processSseBlock(buffer, callbacks);
    }
  } catch (err: unknown) {
    if (err instanceof DOMException && err.name === 'AbortError') {
      return;
    }
    const error = err instanceof Error ? err : new Error(String(err));
    if (callbacks.onError) {
      callbacks.onError(error);
    } else {
      throw error;
    }
  } finally {
    reader.releaseLock();
  }
}
