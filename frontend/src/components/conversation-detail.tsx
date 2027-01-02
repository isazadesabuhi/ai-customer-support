'use client';

import Link from 'next/link';
import { useCallback, useEffect, useState } from 'react';
import { AuthenticationError, getCurrentUser } from '@/lib/auth-api';
import { AiAnalysisPanel } from '@/components/ai-analysis-panel';
import { ConversationSummaryPanel } from '@/components/conversation-summary-panel';
import { TicketWorkflow } from '@/components/ticket-workflow';
import { DraftReviewPanel } from '@/components/draft-review-panel';
import { StaffChatPanel } from '@/components/staff-chat';
import { StaffFeedbackLink } from '@/components/customer-feedback';
import {
  CHANNEL_LABELS,
  CONVERSATION_PAGE_SIZE,
  ConversationApiError,
  ConversationMessage,
  ConversationSummary,
  getConversation,
  getConversationMessages,
  isConversationId,
  MessagePage,
} from '@/lib/conversations-api';

type ConversationDetailProps = {
  conversationId: string;
  onSessionExpired: () => void;
  permissions?: string[];
  inboxHref?: string;
};

const STATUS_LABELS = {
  open: 'Open',
  pending: 'Pending',
  resolved: 'Resolved',
  closed: 'Closed',
} as const;

const SENDER_LABELS: Record<ConversationMessage['sender'], string> = {
  customer: 'Customer',
  agent: 'Support agent',
  system: 'System',
};

function formatTimestamp(value: string): string {
  return new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(
    new Date(value),
  );
}

export function ConversationDetail({
  conversationId,
  onSessionExpired,
  permissions = [],
  inboxHref = '/',
}: ConversationDetailProps) {
  const [conversation, setConversation] = useState<ConversationSummary | null>(null);
  const [messages, setMessages] = useState<MessagePage | null>(null);
  const [page, setPage] = useState(1);
  const [retry, setRetry] = useState(0);
  const [loading, setLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState('');
  const [notFound, setNotFound] = useState(false);
  const [accessDenied, setAccessDenied] = useState(false);
  const [stalePage, setStalePage] = useState(false);
  const [availableDraftIds, setAvailableDraftIds] = useState<Record<string, string>>({});
  const refreshDraft = useCallback((messageId: string, draftId: string) => {
    setAvailableDraftIds((previous) => ({
      ...previous,
      [messageId]: draftId,
    }));
  }, []);

  useEffect(() => {
    if (!isConversationId(conversationId)) {
      return;
    }

    const controller = new AbortController();
    let active = true;
    async function load() {
      setLoading(true);
      setConversation(null);
      setMessages(null);
      setErrorMessage('');
      setNotFound(false);
      setAccessDenied(false);
      setStalePage(false);
      try {
        const summary = await getConversation(conversationId, controller.signal);
        if (!active) return;
        const messagePage = await getConversationMessages(conversationId, page, controller.signal);
        if (active) {
          setConversation(summary);
          setMessages(messagePage);
        }
      } catch (error) {
        if (!active) return;
        if (error instanceof ConversationApiError && error.code === 'forbidden') {
          try {
            await getCurrentUser();
            if (active) setAccessDenied(true);
          } catch (sessionError) {
            if (
              sessionError instanceof AuthenticationError &&
              sessionError.code === 'unauthenticated'
            ) {
              if (active) onSessionExpired();
            } else if (active) {
              setErrorMessage('Could not verify your access. Check the connection and retry.');
            }
          }
        } else if (error instanceof ConversationApiError) {
          if (error.code === 'not_found') setNotFound(true);
          else if (error.code === 'stale_page') setStalePage(true);
          else setErrorMessage(error.message);
        } else {
          setErrorMessage('Could not load this conversation. Check the connection and retry.');
        }
      } finally {
        if (active) setLoading(false);
      }
    }

    void load();
    return () => {
      active = false;
      controller.abort();
    };
  }, [conversationId, onSessionExpired, page, retry]);

  const resultStart =
    messages && messages.results.length > 0 ? (page - 1) * CONVERSATION_PAGE_SIZE + 1 : 0;
  const resultEnd = messages
    ? Math.min((page - 1) * CONVERSATION_PAGE_SIZE + messages.results.length, messages.count)
    : 0;

  return (
    <div className="case-view">
      {!isConversationId(conversationId) || notFound ? (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-6" role="alert">
          <h2 className="font-semibold text-amber-950">Conversation not found</h2>
          <p className="mt-2 text-sm text-amber-900">
            This conversation is unavailable or the link is invalid.
          </p>
          <Link className="mt-4 inline-block font-medium text-teal-900 underline" href={inboxHref}>
            Return to conversations
          </Link>
        </div>
      ) : loading ? (
        <p
          className="rounded-xl bg-white p-8 text-center text-sm text-slate-600"
          role="status"
          aria-live="polite"
        >
          Loading conversation…
        </p>
      ) : accessDenied ? (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-6" role="alert">
          <h2 className="font-semibold text-amber-950">Access denied</h2>
          <p className="mt-2 text-sm text-amber-900">
            Your account is signed in but does not have permission to view this conversation.
          </p>
          <button
            className="mt-4 mr-4 rounded-md border border-amber-800 px-3 py-2 text-sm font-medium text-amber-950 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-amber-800"
            onClick={() => {
              setLoading(true);
              setRetry((value) => value + 1);
            }}
            type="button"
          >
            Retry access check
          </button>
          <Link className="mt-4 inline-block font-medium text-teal-900 underline" href={inboxHref}>
            Return to conversations
          </Link>
        </div>
      ) : stalePage || (messages && page > 1 && messages.results.length === 0) ? (
        <div className="rounded-xl border border-amber-200 bg-amber-50 p-6" role="alert">
          <h2 className="font-semibold text-amber-950">Message page unavailable</h2>
          <p className="mt-2 text-sm text-amber-900">
            This page is no longer available. Return to the first page and try again.
          </p>
          <button
            className="mt-4 rounded-md border border-amber-800 px-3 py-2 text-sm font-medium text-amber-950"
            onClick={() => {
              setLoading(true);
              setPage(1);
            }}
            type="button"
          >
            Return to first page
          </button>
        </div>
      ) : errorMessage ? (
        <div className="rounded-xl border border-rose-200 bg-rose-50 p-6" role="alert">
          <h2 className="font-semibold text-rose-950">Could not load conversation</h2>
          <p className="mt-2 text-sm text-rose-900">{errorMessage}</p>
          <button
            className="mt-4 rounded-md bg-rose-900 px-3 py-2 text-sm font-medium text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-rose-900"
            onClick={() => {
              setLoading(true);
              setRetry((value) => value + 1);
            }}
            type="button"
          >
            Retry loading conversation
          </button>
        </div>
      ) : conversation && messages ? (
        <>
          <section
            className="rounded-2xl bg-white p-5 shadow-sm ring-1 ring-slate-200 sm:p-8"
            aria-labelledby="conversation-detail-heading"
          >
            <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
              <div className="min-w-0 max-w-full">
                <h2
                  id="conversation-detail-heading"
                  className="break-words text-2xl font-semibold tracking-tight"
                >
                  {conversation.subject}
                </h2>
                <p className="mt-2 break-words text-sm text-slate-700">
                  {permissions.includes('support.view_customer') ? (
                    <Link
                      className="text-teal-900 underline"
                      href={`/customers/${conversation.customer.id}`}
                    >
                      {conversation.customer.name}
                    </Link>
                  ) : (
                    conversation.customer.name
                  )}{' '}
                  · {conversation.customer.email}
                </p>
              </div>
              <span className="ticket-state" data-status={conversation.status}>
                {STATUS_LABELS[conversation.status]}
                {conversation.channel && ' · ' + CHANNEL_LABELS[conversation.channel]}
              </span>
            </div>
            <Link
              className="mt-4 inline-block rounded-sm font-medium text-teal-900 underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
              href={inboxHref}
            >
              Return to conversations
            </Link>
            <a className="jump" href="#message-history-heading">
              Jump to messages ↓
            </a>
            <dl className="mt-5 grid gap-3 border-t border-slate-200 pt-4 text-sm sm:grid-cols-2">
              <div>
                <dt className="font-medium text-slate-600">Created</dt>
                <dd>
                  <time dateTime={conversation.created_at}>
                    {formatTimestamp(conversation.created_at)}
                  </time>
                </dd>
              </div>
              <div>
                <dt className="font-medium text-slate-600">Last updated</dt>
                <dd>
                  <time dateTime={conversation.updated_at}>
                    {formatTimestamp(conversation.updated_at)}
                  </time>
                </dd>
              </div>
            </dl>
            {conversation.chat_state && (
              <StaffChatPanel
                key={conversationId}
                conversationId={conversationId}
                canWrite={
                  permissions.includes('support.change_conversation') &&
                  permissions.includes('support.add_message')
                }
              />
            )}
            {permissions.includes('support.view_conversation') && (
              <TicketWorkflow
                id={conversationId}
                canChange={permissions.includes('support.change_conversation')}
                onChanged={(status) =>
                  setConversation((current) => current && { ...current, status })
                }
              />
            )}
            {conversation.channel === 'email' &&
              (conversation.status === 'resolved' || conversation.status === 'closed') &&
              permissions.includes('support.add_message') &&
              permissions.includes('support.view_message') && (
                <StaffFeedbackLink key={conversationId} conversationId={conversationId} />
              )}
            {permissions.includes('support.view_conversationsummary') && (
              <ConversationSummaryPanel
                key={conversationId}
                conversationId={conversationId}
                canGenerate={permissions.includes('support.change_conversationsummary')}
                onSessionExpired={onSessionExpired}
              />
            )}
          </section>

          <section
            className="mt-6 rounded-2xl bg-white p-5 shadow-sm ring-1 ring-slate-200 sm:p-8"
            aria-labelledby="message-history-heading"
          >
            <h2 id="message-history-heading" tabIndex={-1} className="text-xl font-semibold">
              Message history
            </h2>
            {messages.results.length === 0 ? (
              <p className="py-10 text-center text-sm text-slate-600" role="status">
                No messages in this conversation yet.
              </p>
            ) : (
              <ol aria-label="Conversation messages" className="mt-5 space-y-4">
                {messages.results.map((message, messageIndex) => (
                  <li key={message.id}>
                    <article
                      data-sender={message.sender}
                      className="rounded-xl border border-slate-200 p-4"
                    >
                      <div className="flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between">
                        <h3 className="text-sm font-semibold">{SENDER_LABELS[message.sender]}</h3>
                        <time className="text-xs text-slate-500" dateTime={message.created_at}>
                          {formatTimestamp(message.created_at)}
                        </time>
                      </div>
                      <p className="mt-3 whitespace-pre-wrap break-words text-sm leading-relaxed text-slate-800">
                        {message.content}
                      </p>
                      {message.sender === 'customer' && (
                        <>
                          <AiAnalysisPanel
                            key={`${conversationId}:${message.id}`}
                            conversationId={conversationId}
                            messageId={message.id}
                            messageOrdinal={messageIndex + 1}
                            savedJobId={message.analysis_job_id}
                            automatic={message.automatic_analysis}
                            onSessionExpired={onSessionExpired}
                            onAnalysisReady={refreshDraft}
                          />
                          {permissions.includes('support.view_draftresponse') && (
                            <DraftReviewPanel
                              email={conversation.channel === 'email'}
                              conversationId={conversationId}
                              messageId={message.id}
                              messageOrdinal={messageIndex + 1}
                              onSessionExpired={onSessionExpired}
                              permissions={permissions}
                              availableDraftId={availableDraftIds[message.id]}
                              hideWhenEmpty
                            />
                          )}
                        </>
                      )}
                    </article>
                  </li>
                ))}
              </ol>
            )}
            <nav
              aria-label="Message pagination"
              className="mt-6 flex flex-col gap-3 border-t border-slate-200 pt-4 sm:flex-row sm:items-center sm:justify-between"
            >
              <p aria-live="polite" className="text-sm text-slate-600">
                Showing {resultStart}–{resultEnd} of {messages.count} messages
              </p>
              <div className="flex items-center gap-2">
                <button
                  aria-label="Previous message page"
                  className="rounded-md border border-slate-500 px-3 py-2 text-sm font-medium hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 disabled:cursor-not-allowed disabled:opacity-50"
                  disabled={loading || !messages.previous}
                  onClick={() => {
                    setLoading(true);
                    setPage((value) => Math.max(1, value - 1));
                  }}
                  type="button"
                >
                  Previous
                </button>
                <span aria-current="page" className="px-2 text-sm text-slate-700">
                  Page {page}
                </span>
                <button
                  aria-label="Next message page"
                  className="rounded-md border border-slate-500 px-3 py-2 text-sm font-medium hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 disabled:cursor-not-allowed disabled:opacity-50"
                  disabled={loading || !messages.next}
                  onClick={() => {
                    setLoading(true);
                    setPage((value) => value + 1);
                  }}
                  type="button"
                >
                  Next
                </button>
              </div>
            </nav>
          </section>
        </>
      ) : null}
    </div>
  );
}
