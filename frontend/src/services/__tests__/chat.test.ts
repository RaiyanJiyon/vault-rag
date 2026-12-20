import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { streamQuery } from '../chat';

function makeSseStream(chunks: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  return new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) {
        controller.enqueue(encoder.encode(chunk));
      }
      controller.close();
    },
  });
}

describe('streamQuery SSE client', () => {
  const fetchMock = vi.fn();

  beforeEach(() => {
    vi.stubGlobal('fetch', fetchMock);
    document.cookie = 'vaultrag_csrf_token=csrf-abc';
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.clearAllMocks();
  });

  it('parses CRLF chunks, multi-line data blocks, and trailing EOF block', async () => {
    const stream = makeSseStream([
      'event: metadata\r\ndata: {"query_id": "q1", "sources": [], "confidence_score": 92}\r\n\r\n',
      'event: token\ndata: {"token":\ndata: "Hello "}\n\n',
      'event: done\r\ndata: {"finish_reason": "stop", "latency_ms": 140}',
    ]);

    fetchMock.mockResolvedValueOnce(new Response(stream, { status: 200 }));

    const metadataCalls: unknown[] = [];
    const tokens: string[] = [];
    const doneCalls: unknown[] = [];

    await streamQuery('What is the policy?', {
      onMetadata: (data) => metadataCalls.push(data),
      onToken: (tok) => tokens.push(tok),
      onDone: (data) => doneCalls.push(data),
    });

    expect(metadataCalls).toEqual([
      { query_id: 'q1', sources: [], confidence_score: 92 },
    ]);
    expect(tokens).toEqual(['Hello ']);
    expect(doneCalls).toEqual([{ finish_reason: 'stop', latency_ms: 140 }]);

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(init.credentials).toBe('include');
    expect(new Headers(init.headers).get('X-CSRF-Token')).toBe('csrf-abc');
  });

  it('invokes onError callback when server emits event: error', async () => {
    const stream = makeSseStream([
      'event: error\ndata: {"detail": "Model unavailable"}\n\n',
    ]);
    fetchMock.mockResolvedValueOnce(new Response(stream, { status: 200 }));

    const errors: Error[] = [];
    await streamQuery('Test', {
      onError: (err) => errors.push(err),
    });

    expect(errors).toHaveLength(1);
    expect(errors[0]?.message).toBe('Model unavailable');
  });

  it('retries stream after 401 token refresh succeeds', async () => {
    const okStream = makeSseStream([
      'event: token\ndata: {"token": "Recovered"}\n\n',
    ]);
    fetchMock
      .mockResolvedValueOnce(new Response(null, { status: 401 }))
      .mockResolvedValueOnce(new Response(null, { status: 200 })) // /api/v1/auth/refresh
      .mockResolvedValueOnce(new Response(okStream, { status: 200 }));

    const tokens: string[] = [];
    await streamQuery('Retry test', {
      onToken: (tok) => tokens.push(tok),
    });

    expect(tokens).toEqual(['Recovered']);
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it('exits silently when reader throws AbortError', async () => {
    const abortingStream = new ReadableStream<Uint8Array>({
      pull() {
        return Promise.reject(new DOMException('Aborted', 'AbortError'));
      },
    });
    fetchMock.mockResolvedValueOnce(
      new Response(abortingStream, { status: 200 })
    );

    const onError = vi.fn();
    await expect(
      streamQuery('Cancelled query', { onError })
    ).resolves.toBeUndefined();
    expect(onError).not.toHaveBeenCalled();
  });

  it('handles event: replace by invoking onReplace with corrected answer', async () => {
    const stream = makeSseStream([
      'event: token\ndata: {"token": "Initial"}\n\n',
      'event: replace\ndata: {"query_id": "q1", "answer": "Grounded answer."}\n\n',
      'event: done\ndata: {"finish_reason": "stop", "latency_ms": 120}\n\n',
    ]);
    fetchMock.mockResolvedValueOnce(new Response(stream, { status: 200 }));

    const replacements: string[] = [];
    await streamQuery('Test replace', {
      onReplace: (data) => replacements.push(data.answer),
    });

    expect(replacements).toEqual(['Grounded answer.']);
  });
});
