import React, { useState, useRef, useEffect } from 'react';
import { useNavigate, useParams } from 'react-router';
import {
  Send,
  AlertTriangle,
  Clock,
  Copy,
  Check,
  Pencil,
  X,
} from 'lucide-react';
import type { ChatMessage, SourceCitation } from '../types/chat';
import { streamQuery } from '../services/chat';
import {
  createConversation,
  fetchConversation,
} from '../services/conversations';
import { CitationsPanel } from '../components/CitationsPanel';
import { MarkdownMessage } from '../components/MarkdownMessage';
import { Badge } from '../components/ui/badge';
import {
  InputGroup,
  InputGroupAddon,
  InputGroupButton,
  InputGroupTextarea,
} from '../components/ui/input-group';
import './Chat.css';

const createId = (): string =>
  typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(36).slice(2, 11)}`;

const formatMessageTimestamp = (timestamp: string): string => {
  const date = new Date(timestamp);
  if (Number.isNaN(date.getTime())) return '';

  const now = new Date();
  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  const isSameDay = (first: Date, second: Date) =>
    first.getFullYear() === second.getFullYear() &&
    first.getMonth() === second.getMonth() &&
    first.getDate() === second.getDate();
  const time = date.toLocaleTimeString([], {
    hour: 'numeric',
    minute: '2-digit',
  });

  if (isSameDay(date, now)) return `Today ${time}`;
  if (isSameDay(date, yesterday)) return `Yesterday ${time}`;
  return `${date.toLocaleDateString([], { month: 'short', day: 'numeric' })} ${time}`;
};

export function Chat() {
  const { conversationId: routeConversationId = 'new' } = useParams();
  const navigate = useNavigate();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [activeConversationId, setActiveConversationId] = useState<
    string | null
  >(routeConversationId === 'new' ? null : routeConversationId);
  const [isLoadingHistory, setIsLoadingHistory] = useState(false);
  const [historyError, setHistoryError] = useState('');
  const [input, setInput] = useState('');
  const [isGenerating, setIsGenerating] = useState(false);
  const [editingMessageId, setEditingMessageId] = useState<string | null>(null);
  const [editDraft, setEditDraft] = useState('');
  const [copiedMessageId, setCopiedMessageId] = useState<string | null>(null);
  const topK = 3;
  const isFreshChat =
    messages.length === 0 && !isLoadingHistory && !historyError;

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

  useEffect(() => {
    if (routeConversationId === 'new') {
      setActiveConversationId(null);
      setMessages([]);
      setHistoryError('');
      setIsLoadingHistory(false);
      return;
    }

    const controller = new AbortController();
    setActiveConversationId(routeConversationId);
    setIsLoadingHistory(true);
    setHistoryError('');
    void fetchConversation(routeConversationId, controller.signal)
      .then((conversation) => {
        setMessages(
          conversation.messages.map((message) => ({
            id: message.id,
            role: message.role,
            content: message.content,
            timestamp: message.created_at,
            sources: message.sources,
            confidenceScore: message.confidence_score,
            isRefusal: message.is_refusal,
            refusalReason: message.refusal_reason,
            latencyMs: message.latency_ms ?? undefined,
          }))
        );
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setHistoryError(
            error instanceof Error ? error.message : 'Could not load this chat.'
          );
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setIsLoadingHistory(false);
      });

    return () => {
      controller.abort();
      abortControllerRef.current?.abort();
    };
  }, [routeConversationId]);

  const handleSend = async (queryText?: string, replaceMessageId?: string) => {
    const trimmedQuery = (queryText ?? input).trim();
    if (!trimmedQuery || isGenerating || isLoadingHistory) return;

    const userMessage: ChatMessage = {
      id: createId(),
      role: 'user',
      content: trimmedQuery,
      timestamp: new Date().toISOString(),
    };

    const assistantMsgId = createId();
    const assistantPlaceholder: ChatMessage = {
      id: assistantMsgId,
      role: 'assistant',
      content: '',
      timestamp: new Date().toISOString(),
      isStreaming: true,
      sources: [],
    };

    setMessages((prev) => {
      if (!replaceMessageId)
        return [...prev, userMessage, assistantPlaceholder];

      const messageIndex = prev.findIndex(
        (message) => message.id === replaceMessageId && message.role === 'user'
      );
      if (messageIndex < 0) return prev;

      return [
        ...prev.slice(0, messageIndex),
        { ...prev[messageIndex], content: trimmedQuery },
        assistantPlaceholder,
      ];
    });
    setInput('');
    setIsGenerating(true);

    const abortController = new AbortController();
    abortControllerRef.current = abortController;

    try {
      const conversationId =
        activeConversationId ?? (await createConversation()).id;
      if (!activeConversationId) {
        setActiveConversationId(conversationId);
        window.dispatchEvent(new CustomEvent('vaultrag:conversations-changed'));
      }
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
          onReplace: (replacement) => {
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantMsgId
                  ? { ...msg, content: replacement.answer }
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
        topK,
        true,
        conversationId,
        replaceMessageId
      );
      window.dispatchEvent(new CustomEvent('vaultrag:conversations-changed'));
      if (routeConversationId === 'new') {
        navigate(`/chat/${conversationId}`, { replace: true });
      }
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

  const handleCopyPrompt = async (message: ChatMessage) => {
    try {
      await navigator.clipboard.writeText(message.content);
      setCopiedMessageId(message.id);
      window.setTimeout(() => setCopiedMessageId(null), 1400);
    } catch {
      setCopiedMessageId(null);
    }
  };

  const handleEditPrompt = (message: ChatMessage) => {
    setEditingMessageId(message.id);
    setEditDraft(message.content);
  };

  const submitEditedPrompt = (messageId: string) => {
    const updatedPrompt = editDraft.trim();
    if (!updatedPrompt || isGenerating) return;
    setEditingMessageId(null);
    setEditDraft('');
    void handleSend(updatedPrompt, messageId);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      void handleSend();
    }
  };

  const renderComposer = (centered = false) => (
    <InputGroup
      className={`chat-composer ${centered ? 'chat-composer-centered' : ''}`}
    >
      <InputGroupTextarea
        rows={1}
        value={input}
        onChange={(e) => setInput(e.target.value)}
        onKeyDown={handleKeyDown}
        aria-label="Ask VaultRAG a question"
        placeholder="Ask about your team’s documents..."
      />
      <InputGroupAddon align="inline-end" className="pr-2">
        <InputGroupButton
          type="button"
          size="icon-sm"
          aria-label="Send message"
          onClick={() => void handleSend()}
          disabled={isGenerating || isLoadingHistory || !input.trim()}
          className="chat-send-button"
        >
          <Send aria-hidden="true" />
        </InputGroupButton>
      </InputGroupAddon>
    </InputGroup>
  );

  const latestUserMessageId = [...messages]
    .reverse()
    .find((message) => message.role === 'user')?.id;

  return (
    <section
      className={`chat-page ${isFreshChat ? 'chat-page-empty' : ''}`}
      aria-label="VaultRAG knowledge chat"
    >
      <div
        role="log"
        aria-live="polite"
        aria-label="Conversation messages"
        className={`chat-conversation ${isFreshChat ? 'chat-conversation-empty' : ''}`}
      >
        {isLoadingHistory ? (
          <div className="chat-welcome" role="status">
            Loading conversation…
          </div>
        ) : historyError ? (
          <div className="chat-welcome" role="alert">
            {historyError}
          </div>
        ) : isFreshChat ? (
          <>
            <div className="chat-welcome">
              <h1>What would you like to know about your team’s documents?</h1>
            </div>
            {renderComposer(true)}
          </>
        ) : messages.length === 0 ? null : (
          <div className="chat-message-list">
            {messages.map((msg) => (
              <article
                key={msg.id}
                className={`chat-message ${msg.role === 'user' ? 'chat-message-user' : 'chat-message-assistant'}`}
              >
                <div className="chat-message-content">
                  {msg.role === 'user' && (
                    <time
                      className="chat-user-message-time"
                      dateTime={msg.timestamp}
                    >
                      {formatMessageTimestamp(msg.timestamp)}
                    </time>
                  )}
                  {msg.role === 'user' && editingMessageId === msg.id ? (
                    <div className="chat-message-edit">
                      <textarea
                        aria-label="Edit your latest prompt"
                        autoFocus
                        value={editDraft}
                        onChange={(event) => setEditDraft(event.target.value)}
                        onKeyDown={(event) => {
                          if (
                            event.key === 'Enter' &&
                            (event.metaKey || event.ctrlKey)
                          ) {
                            event.preventDefault();
                            submitEditedPrompt(msg.id);
                          }
                          if (event.key === 'Escape') {
                            setEditingMessageId(null);
                            setEditDraft('');
                          }
                        }}
                      />
                      <div className="chat-message-edit-actions">
                        <button
                          type="button"
                          onClick={() => {
                            setEditingMessageId(null);
                            setEditDraft('');
                          }}
                        >
                          <X aria-hidden="true" />
                          Cancel
                        </button>
                        <button
                          type="button"
                          disabled={!editDraft.trim() || isGenerating}
                          onClick={() => submitEditedPrompt(msg.id)}
                        >
                          <Check aria-hidden="true" />
                          Update
                        </button>
                      </div>
                    </div>
                  ) : (
                    <div
                      className={`chat-message-body ${msg.role === 'user' ? 'user-bubble' : ''} ${msg.isRefusal ? 'refusal-bubble' : ''}`}
                    >
                      {msg.isRefusal && (
                        <div className="chat-refusal-label">
                          <AlertTriangle aria-hidden="true" />
                          <span>
                            Security refusal:{' '}
                            {msg.refusalReason || 'Restricted query'}
                          </span>
                        </div>
                      )}
                      <div className="chat-message-text">
                        {msg.content ? (
                          msg.role === 'assistant' && !msg.isRefusal ? (
                            <MarkdownMessage content={msg.content} />
                          ) : (
                            msg.content
                          )
                        ) : msg.isStreaming ? (
                          <span
                            className="chat-typing"
                            aria-label="Generating response"
                          >
                            <i />
                            <i />
                            <i />
                          </span>
                        ) : (
                          ''
                        )}
                      </div>
                      {msg.role === 'assistant' &&
                        !msg.isStreaming &&
                        !msg.isRefusal && (
                          <div className="chat-answer-meta">
                            {msg.confidenceScore != null && (
                              <Badge variant="secondary">
                                Query coverage {msg.confidenceScore}%
                              </Badge>
                            )}
                            {msg.latencyMs != null && (
                              <Badge variant="outline">
                                <Clock aria-hidden="true" />{' '}
                                {(msg.latencyMs / 1000).toFixed(1)}s
                              </Badge>
                            )}
                          </div>
                        )}
                    </div>
                  )}
                  {msg.role === 'user' && editingMessageId !== msg.id && (
                    <div className="chat-user-message-actions">
                      <button
                        type="button"
                        aria-label={
                          copiedMessageId === msg.id
                            ? 'Prompt copied'
                            : 'Copy prompt'
                        }
                        title={
                          copiedMessageId === msg.id ? 'Copied' : 'Copy prompt'
                        }
                        onClick={() => void handleCopyPrompt(msg)}
                      >
                        {copiedMessageId === msg.id ? (
                          <Check aria-hidden="true" />
                        ) : (
                          <Copy aria-hidden="true" />
                        )}
                      </button>
                      {msg.id === latestUserMessageId && !isGenerating && (
                        <button
                          type="button"
                          aria-label="Edit latest prompt"
                          title="Edit prompt"
                          onClick={() => handleEditPrompt(msg)}
                        >
                          <Pencil aria-hidden="true" />
                        </button>
                      )}
                    </div>
                  )}
                  {msg.role === 'assistant' && msg.sources && (
                    <CitationsPanel sources={msg.sources} />
                  )}
                </div>
              </article>
            ))}
            <div ref={messagesEndRef} />
          </div>
        )}
      </div>

      {!isFreshChat && (
        <footer className="chat-composer-area">{renderComposer()}</footer>
      )}
    </section>
  );
}
