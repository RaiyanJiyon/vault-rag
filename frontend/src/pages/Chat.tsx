import React, { useState, useRef, useEffect } from 'react';
import { useNavigate, useParams } from 'react-router';
import {
  Send,
  Bot,
  Sparkles,
  AlertTriangle,
  RotateCcw,
  Zap,
  ShieldCheck,
} from 'lucide-react';
import type { ChatMessage, SourceCitation } from '../types/chat';
import { streamQuery } from '../services/chat';
import {
  createConversation,
  fetchConversation,
} from '../services/conversations';
import { CitationsPanel } from '../components/CitationsPanel';
import { Badge } from '../components/ui/badge';
import { Button } from '../components/ui/button';
import {
  InputGroup,
  InputGroupAddon,
  InputGroupButton,
  InputGroupTextarea,
} from '../components/ui/input-group';
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '../components/ui/select';
import './Chat.css';

const STARTER_PROMPTS = [
  'How many days of annual leave do employees receive?',
  'What is the remote work policy?',
  'What are the core working hours for engineering?',
];

const createId = (): string =>
  typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function'
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(36).slice(2, 11)}`;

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
            timestamp: new Date(message.created_at).toLocaleTimeString([], {
              hour: '2-digit',
              minute: '2-digit',
            }),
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

  const handleSend = async (queryText?: string) => {
    const trimmedQuery = (queryText || input).trim();
    if (!trimmedQuery || isGenerating || isLoadingHistory) return;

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
        conversationId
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

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      void handleSend();
    }
  };

  const handleClear = () => {
    if (isGenerating && abortControllerRef.current) {
      abortControllerRef.current.abort();
    }
    navigate('/chat/new');
    setMessages([]);
    setIsGenerating(false);
  };

  return (
    <section className="chat-page" aria-label="VaultRAG knowledge chat">
      <div
        role="log"
        aria-live="polite"
        aria-label="Conversation messages"
        className={`chat-conversation ${messages.length === 0 ? 'chat-conversation-empty' : ''}`}
      >
        {isLoadingHistory ? (
          <div className="chat-welcome" role="status">
            Loading conversation…
          </div>
        ) : historyError ? (
          <div className="chat-welcome" role="alert">
            {historyError}
          </div>
        ) : messages.length === 0 ? (
          <div className="chat-welcome">
            <span className="chat-welcome-icon">
              <Sparkles aria-hidden="true" />
            </span>
            <p className="chat-welcome-eyebrow">VAULTRAG KNOWLEDGE ASSISTANT</p>
            <h1>What would you like to know?</h1>
            <p className="chat-welcome-description">
              Ask a question about your team’s documents. Answers are grounded
              in your accessible sources and include citations.
            </p>
            <div className="chat-trust-note">
              <ShieldCheck aria-hidden="true" /> Sensitive information stays
              protected
            </div>
          </div>
        ) : (
          <div className="chat-message-list">
            {messages.map((msg) => (
              <article
                key={msg.id}
                className={`chat-message ${msg.role === 'user' ? 'chat-message-user' : 'chat-message-assistant'}`}
              >
                {msg.role === 'assistant' && (
                  <div className="chat-assistant-mark">
                    <Bot aria-hidden="true" />
                  </div>
                )}
                <div className="chat-message-content">
                  {msg.role === 'assistant' && (
                    <p className="chat-assistant-name">VaultRAG</p>
                  )}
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
                      {msg.content ||
                        (msg.isStreaming ? (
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
                        ))}
                    </div>
                    {msg.role === 'assistant' &&
                      !msg.isStreaming &&
                      !msg.isRefusal && (
                        <div className="chat-answer-meta">
                          {msg.confidenceScore != null && (
                            <Badge variant="secondary">
                              Confidence {msg.confidenceScore}%
                            </Badge>
                          )}
                          {msg.latencyMs != null && (
                            <Badge variant="outline">
                              <Zap aria-hidden="true" />{' '}
                              {(msg.latencyMs / 1000).toFixed(1)}s
                            </Badge>
                          )}
                        </div>
                      )}
                  </div>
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

      <footer className="chat-composer-area">
        {messages.length === 0 && (
          <div className="chat-suggestions" aria-label="Suggested questions">
            {STARTER_PROMPTS.map((prompt) => (
              <Button
                type="button"
                key={prompt}
                variant="outline"
                size="sm"
                disabled={isLoadingHistory}
                onClick={() => void handleSend(prompt)}
              >
                {prompt}
              </Button>
            ))}
          </div>
        )}
        <div className="chat-composer-toolbar">
          <div className="context-select-wrap">
            <span>Sources</span>
            <Select
              value={String(topK)}
              onValueChange={(value) => {
                if (value) setTopK(Number(value));
              }}
            >
              <SelectTrigger
                size="sm"
                className="w-14"
                aria-label="Context chunks count"
              >
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="2">2</SelectItem>
                <SelectItem value="3">3</SelectItem>
                <SelectItem value="5">5</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={handleClear}
            title="Clear chat"
            className="chat-reset"
          >
            <RotateCcw aria-hidden="true" />
            <span>New chat</span>
          </Button>
        </div>
        <InputGroup className="chat-composer">
          <InputGroupTextarea
            rows={1}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            aria-label="Ask VaultRAG a question"
            placeholder="Ask about your documents..."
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
        <p className="chat-composer-note">
          VaultRAG answers from your accessible documents and shows the sources
          it used.
        </p>
      </footer>
    </section>
  );
}
