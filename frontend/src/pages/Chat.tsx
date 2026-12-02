import React, { useState, useRef, useEffect } from 'react';
import {
  Send,
  Shield,
  Bot,
  User as UserIcon,
  Sparkles,
  AlertTriangle,
  RotateCcw,
  Zap,
} from 'lucide-react';
import type { ChatMessage, SourceCitation } from '../types/chat';
import { streamQuery } from '../services/chat';
import { CitationsPanel } from '../components/CitationsPanel';

const STARTER_PROMPTS = [
  'How many days of annual leave do employees receive?',
  'What is the policy for remote work and equipment reimbursement?',
  'What are the core working hours for engineering?',
  'What is the salary and bonus for Alice?', // Tests refusal
];

const createId = (): string =>
  typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(36).slice(2, 11)}`;

export function Chat() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState('');
  const [isGenerating, setIsGenerating] = useState(false);
  const [topK, setTopK] = useState(3);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const abortControllerRef = useRef<AbortController | null>(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  useEffect(() => {
    return () => {
      abortControllerRef.current?.abort();
    };
  }, []);

  const handleSend = async (queryText?: string) => {
    const trimmedQuery = (queryText || input).trim();
    if (!trimmedQuery || isGenerating) return;

    const userMessage: ChatMessage = {
      id: createId(),
      role: 'user',
      content: trimmedQuery,
      timestamp: new Date().toLocaleTimeString([], {
        hour: '2-digit',
        minute: '2-digit',
      }),
    };

    const assistantMsgId = createId();
    const assistantPlaceholder: ChatMessage = {
      id: assistantMsgId,
      role: 'assistant',
      content: '',
      timestamp: new Date().toLocaleTimeString([], {
        hour: '2-digit',
        minute: '2-digit',
      }),
      isStreaming: true,
      sources: [],
    };

    setMessages((prev) => [...prev, userMessage, assistantPlaceholder]);
    setInput('');
    setIsGenerating(true);

    const abortController = new AbortController();
    abortControllerRef.current = abortController;

    try {
      await streamQuery(
        trimmedQuery,
        {
          onMetadata: (metadata) => {
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantMsgId
                  ? {
                      ...msg,
                      sources: metadata.sources as SourceCitation[],
                      confidenceScore: metadata.confidence_score,
                    }
                  : msg
              )
            );
          },
          onToken: (token) => {
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantMsgId
                  ? { ...msg, content: msg.content + token }
                  : msg
              )
            );
          },
          onRefusal: (refusal) => {
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantMsgId
                  ? {
                      ...msg,
                      content: refusal.answer,
                      isRefusal: true,
                      refusalReason: refusal.refusal_reason,
                      isStreaming: false,
                    }
                  : msg
              )
            );
            setIsGenerating(false);
          },
          onDone: (doneData) => {
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantMsgId
                  ? {
                      ...msg,
                      isStreaming: false,
                      latencyMs: doneData.latency_ms,
                    }
                  : msg
              )
            );
            setIsGenerating(false);
          },
          onError: (err) => {
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantMsgId
                  ? {
                      ...msg,
                      content: `Generation failed: ${err.message}`,
                      isStreaming: false,
                    }
                  : msg
              )
            );
            setIsGenerating(false);
          },
        },
        abortController.signal,
        topK
      );
    } catch (err: unknown) {
      setMessages((prev) =>
        prev.map((msg) =>
          msg.id === assistantMsgId
            ? {
                ...msg,
                content: `Error: ${err instanceof Error ? err.message : 'Request failed'}`,
                isStreaming: false,
              }
            : msg
        )
      );
    } finally {
      setMessages((prev) =>
        prev.map((msg) =>
          msg.id === assistantMsgId && msg.isStreaming
            ? { ...msg, isStreaming: false }
            : msg
        )
      );
      setIsGenerating(false);
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  const handleClear = () => {
    if (isGenerating && abortControllerRef.current) {
      abortControllerRef.current.abort();
    }
    setMessages([]);
    setIsGenerating(false);
  };

  return (
    <div className="flex h-full flex-col">
      {/* Top Bar */}
      <header className="flex h-14 items-center justify-between border-b border-slate-800 bg-slate-900/40 px-6 backdrop-blur">
        <div className="flex items-center gap-2">
          <Sparkles className="h-4 w-4 text-emerald-400" />
          <h2 className="text-sm font-semibold text-white">
            VaultRAG Knowledge Assistant
          </h2>
        </div>

        <div className="flex items-center gap-3">
          <div className="flex items-center gap-1.5 text-xs text-slate-400">
            <span>Context Chunks:</span>
            <select
              aria-label="Context chunks count"
              value={topK}
              onChange={(e) => setTopK(Number(e.target.value))}
              className="rounded bg-slate-800 px-2 py-1 text-slate-200 focus:outline-none"
            >
              <option value={2}>Top 2</option>
              <option value={3}>Top 3</option>
              <option value={5}>Top 5</option>
            </select>
          </div>

          <button
            type="button"
            onClick={handleClear}
            title="Clear Chat"
            className="flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-900 px-2.5 py-1 text-xs text-slate-400 hover:bg-slate-800 hover:text-white"
          >
            <RotateCcw className="h-3 w-3" />
            <span>Reset</span>
          </button>
        </div>
      </header>

      {/* Message Feed */}
      <div
        role="log"
        aria-live="polite"
        aria-label="Conversation messages"
        className="flex-1 overflow-y-auto p-6 space-y-6"
      >
        {messages.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center text-center">
            <div className="flex h-16 w-16 items-center justify-center rounded-2xl bg-emerald-500/10 ring-1 ring-emerald-500/20 shadow-xl shadow-emerald-950/20">
              <Shield className="h-8 w-8 text-emerald-400" />
            </div>
            <h3 className="mt-4 text-lg font-bold text-white">
              Welcome to VaultRAG Assistant
            </h3>
            <p className="mt-1 max-w-md text-sm text-slate-400">
              Ask questions about your uploaded enterprise policies, benefits,
              and handbooks. PII is redacted prior to indexing.
            </p>

            {/* Starter Prompts */}
            <div className="mt-8 grid max-w-xl grid-cols-1 gap-2.5 sm:grid-cols-2 text-left">
              {STARTER_PROMPTS.map((prompt) => (
                <button
                  type="button"
                  key={prompt}
                  onClick={() => handleSend(prompt)}
                  className="rounded-xl border border-slate-800/80 bg-slate-900/50 p-3.5 text-xs text-slate-300 transition-all hover:border-emerald-500/40 hover:bg-slate-900 hover:text-white"
                >
                  <p className="font-medium">{prompt}</p>
                </button>
              ))}
            </div>
          </div>
        ) : (
          messages.map((msg) => (
            <div
              key={msg.id}
              className={`flex gap-3 max-w-3xl ${msg.role === 'user' ? 'ml-auto justify-end' : 'mr-auto justify-start'}`}
            >
              {msg.role === 'assistant' && (
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-emerald-500/10 text-emerald-400 ring-1 ring-emerald-500/20">
                  <Bot className="h-4 w-4" />
                </div>
              )}

              <div className="max-w-2xl">
                <div
                  className={`rounded-2xl px-4 py-3 text-sm leading-relaxed shadow-sm ${
                    msg.role === 'user'
                      ? 'bg-emerald-600 text-white rounded-br-none'
                      : msg.isRefusal
                        ? 'border border-amber-500/30 bg-amber-500/10 text-amber-200 rounded-bl-none'
                        : 'border border-slate-800 bg-slate-900/80 text-slate-200 rounded-bl-none'
                  }`}
                >
                  {/* Refusal Notice */}
                  {msg.isRefusal && (
                    <div className="mb-2 flex items-center gap-1.5 font-semibold text-amber-400 text-xs">
                      <AlertTriangle className="h-4 w-4" />
                      <span>
                        Security Refusal:{' '}
                        {msg.refusalReason || 'Restricted Query'}
                      </span>
                    </div>
                  )}

                  {/* Body Content */}
                  <div className="whitespace-pre-wrap">
                    {msg.content ||
                      (msg.isStreaming ? (
                        <span className="inline-flex items-center gap-1 text-slate-400">
                          <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-emerald-400" />
                          <span className="h-1.5 w-1.5 animate-bounce [animation-delay:0.2s] rounded-full bg-emerald-400" />
                          <span className="h-1.5 w-1.5 animate-bounce [animation-delay:0.4s] rounded-full bg-emerald-400" />
                        </span>
                      ) : (
                        ''
                      ))}
                  </div>

                  {/* Badges for Assistant Message */}
                  {msg.role === 'assistant' &&
                    !msg.isStreaming &&
                    !msg.isRefusal && (
                      <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-slate-800/80 pt-2 text-[11px] text-slate-400">
                        {msg.confidenceScore !== undefined &&
                          msg.confidenceScore !== null && (
                            <span
                              className={`rounded px-1.5 py-0.5 font-medium ${
                                msg.confidenceScore >= 70
                                  ? 'bg-emerald-500/10 text-emerald-400'
                                  : msg.confidenceScore >= 40
                                    ? 'bg-yellow-500/10 text-yellow-400'
                                    : 'bg-slate-800 text-slate-400'
                              }`}
                            >
                              Confidence: {msg.confidenceScore}%
                            </span>
                          )}

                        {msg.latencyMs != null && (
                          <span className="flex items-center gap-1 text-slate-500">
                            <Zap className="h-3 w-3" />
                            {(msg.latencyMs / 1000).toFixed(1)}s
                          </span>
                        )}
                      </div>
                    )}
                </div>

                {/* Source Citations Accordion */}
                {msg.role === 'assistant' && msg.sources && (
                  <CitationsPanel sources={msg.sources} />
                )}
              </div>

              {msg.role === 'user' && (
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-slate-800 text-slate-300">
                  <UserIcon className="h-4 w-4" />
                </div>
              )}
            </div>
          ))
        )}
        <div ref={messagesEndRef} />
      </div>

      {/* Bottom Sticky Input */}
      <footer className="border-t border-slate-800 bg-slate-900/60 p-4 backdrop-blur">
        <div className="mx-auto max-w-3xl">
          <div className="relative flex items-center">
            <textarea
              rows={1}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask a question about internal company policies..."
              className="w-full resize-none rounded-xl border border-slate-800 bg-slate-950 py-3 pl-4 pr-12 text-sm text-slate-200 placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
            />
            <button
              type="button"
              aria-label="Send message"
              onClick={() => handleSend()}
              disabled={isGenerating || !input.trim()}
              className="absolute right-2 flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-600 text-white transition-all hover:bg-emerald-500 disabled:opacity-40"
            >
              <Send className="h-4 w-4" />
            </button>
          </div>
          <p className="mt-2 text-center text-[11px] text-slate-500">
            VaultRAG strictly grounds answers in internal documents and enforces
            PII zero-leakage policies.
          </p>
        </div>
      </footer>
    </div>
  );
}
