'use client';
import { Avatar } from '@/components/identity';

import { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { inboxQuery, type InboxView } from '@/lib/inbox-view';
import { AuthenticationError, getCurrentUser } from '@/lib/auth-api';
import {
  CHANNEL_LABELS,
  CONVERSATION_STATUSES,
  CONVERSATION_PAGE_SIZE,
  ConversationApiError,
  ConversationPage,
  ConversationStatusFilter,
  TicketQueue,
  ChannelFilter,
  getConversations,
} from '@/lib/conversations-api';

type ConversationsInboxProps = {
  onSessionExpired: () => void;
  view: InboxView;
  onViewChange: (view: InboxView) => void;
};

const STATUS_LABELS: Record<ConversationStatusFilter, string> = {
  all: 'All statuses',
  open: 'Open',
  pending: 'Pending',
  resolved: 'Resolved',
  closed: 'Closed',
};

function formatCreatedAt(value: string): string {
  return new Intl.DateTimeFormat(undefined, {
    dateStyle: 'medium',
    timeStyle: 'short',
  }).format(new Date(value));
}

export function ConversationsInbox({
  onSessionExpired,
  view,
  onViewChange,
}: ConversationsInboxProps) {
  const pageStatusRef = useRef<HTMLParagraphElement>(null);
  const pageFocusPending = useRef(false);
  const { status, channel, queue, page } = view;
  const [retry, setRetry] = useState(0);
  const [data, setData] = useState<ConversationPage | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState('');
  const [accessDenied, setAccessDenied] = useState(false);
  const [stalePage, setStalePage] = useState(false);

  useEffect(() => {
    if (!loading && data && pageFocusPending.current) {
      pageStatusRef.current?.focus();
      pageFocusPending.current = false;
    }
  }, [data, loading]);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    let timer: ReturnType<typeof setTimeout>;

    async function refreshChatQueue() {
      if (!active) return;
      if (!document.hidden) {
        try {
          const result = await getConversations(status, page, controller.signal, channel, queue);
          if (active) setData(result);
        } catch {
          // Keep the last confirmed page during a temporary interruption.
        }
      }
      if (active) timer = setTimeout(refreshChatQueue, 5000);
    }

    async function load() {
      setLoading(true);
      setData(null);
      setErrorMessage('');
      setAccessDenied(false);
      setStalePage(false);
      try {
        const result = await getConversations(status, page, controller.signal, channel, queue);
        if (active) setData(result);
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
          if (error.code === 'stale_page') setStalePage(true);
          else setErrorMessage(error.message);
        } else {
          setErrorMessage('Could not load conversations. Check the connection and retry.');
        }
      } finally {
        if (active) setLoading(false);
      }
    }

    void load().then(() => {
      if (active && channel === 'chat') timer = setTimeout(refreshChatQueue, 5000);
    });
    return () => {
      active = false;
      clearTimeout(timer);
      controller.abort();
    };
  }, [onSessionExpired, page, retry, status, channel, queue]);

  function changeView(changes: Partial<typeof view>) {
    onViewChange({ ...view, ...changes });
  }

  const count = data?.count ?? 0;
  const firstResult = data && data.results.length > 0 ? (page - 1) * CONVERSATION_PAGE_SIZE + 1 : 0;
  const lastResult = data
    ? Math.min((page - 1) * CONVERSATION_PAGE_SIZE + data.results.length, count)
    : 0;

  return (
    <section aria-labelledby="conversations-heading" className="inbox">
      <div className="inbox-toolbar">
        <div>
          <h2
            id="conversations-heading"
            className="rounded-sm text-2xl font-semibold tracking-tight focus:outline-2 focus:outline-offset-2 focus:outline-teal-700"
            tabIndex={-1}
          >
            Conversations
          </h2>
          <p className="mt-1 text-sm text-slate-600">
            Browse and filter customer support requests.
          </p>
        </div>
        <label className="flex flex-col gap-1 text-sm font-medium text-slate-800 sm:min-w-48">
          Filter by status
          <select
            className="rounded-lg border border-slate-500 bg-white px-3 py-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
            onChange={(event) =>
              changeView({ status: event.target.value as ConversationStatusFilter, page: 1 })
            }
            value={status}
          >
            <option value="all">{STATUS_LABELS.all}</option>
            {CONVERSATION_STATUSES.map((value) => (
              <option key={value} value={value}>
                {STATUS_LABELS[value]}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm font-medium text-slate-800 sm:min-w-48">
          Filter by channel
          <select
            className="rounded-lg border border-slate-500 bg-white px-3 py-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
            value={channel}
            onChange={(event) => {
              changeView({ channel: event.target.value as ChannelFilter, page: 1 });
            }}
          >
            <option value="all">All channels</option>
            {Object.entries(CHANNEL_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-sm font-medium text-slate-800">
          Ticket queue
          <select
            className="rounded-lg border border-slate-500 bg-white px-3 py-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
            value={queue}
            onChange={(event) => {
              changeView({ queue: event.target.value as TicketQueue, page: 1 });
            }}
          >
            <option value="all">All tickets</option>
            <option value="mine">Assigned to me</option>
            <option value="unassigned">Unassigned</option>
            <option value="escalated">Escalated</option>
          </select>
        </label>
      </div>

      {loading ? (
        <p className="py-10 text-center text-sm text-slate-600" role="status" aria-live="polite">
          Loading conversations…
        </p>
      ) : errorMessage ? (
        <div className="mt-6 rounded-lg border border-rose-200 bg-rose-50 p-4" role="alert">
          <p className="text-sm text-rose-900">{errorMessage}</p>
          <button
            className="mt-3 rounded-md bg-rose-900 px-3 py-2 text-sm font-medium text-white hover:bg-rose-800 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-rose-900"
            onClick={() => setRetry((value) => value + 1)}
            type="button"
          >
            Retry loading conversations
          </button>
        </div>
      ) : accessDenied ? (
        <div className="mt-6 rounded-lg border border-amber-200 bg-amber-50 p-4" role="alert">
          <p className="text-sm text-amber-950">
            Your account is signed in but does not have permission to view conversations.
          </p>
          <button
            className="mt-3 rounded-md border border-amber-800 px-3 py-2 text-sm font-medium text-amber-950 hover:bg-amber-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-amber-800"
            onClick={() => setRetry((value) => value + 1)}
            type="button"
          >
            Retry access check
          </button>
        </div>
      ) : stalePage || (data && page > 1 && data.results.length === 0) ? (
        <div className="mt-6 rounded-lg border border-amber-200 bg-amber-50 p-4" role="alert">
          <p className="text-sm text-amber-950">
            {stalePage
              ? 'This page is no longer available. Return to the first page and try again.'
              : 'This page no longer has conversations. Return to the first page and try again.'}
          </p>
          <button
            className="mt-3 rounded-md border border-amber-800 px-3 py-2 text-sm font-medium text-amber-950 hover:bg-amber-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-amber-800"
            onClick={() => changeView({ page: 1 })}
            type="button"
          >
            Return to first page
          </button>
        </div>
      ) : !data || data.results.length === 0 ? (
        <p className="py-10 text-center text-sm text-slate-600" role="status">
          {status === 'all'
            ? 'No conversations are available yet.'
            : `No ${STATUS_LABELS[status].toLowerCase()} conversations found.`}
        </p>
      ) : (
        <>
          <ul aria-label="Customer conversations" className="mt-6 divide-y divide-slate-200">
            {data.results.map((conversation) => (
              <li key={conversation.id}>
                <article className="ticket">
                  <Avatar name={conversation.customer.name} />
                  <div className="min-w-0">
                    <h3 className="break-words font-semibold text-slate-950">
                      <Link
                        className="rounded-sm underline decoration-slate-300 underline-offset-4 hover:text-teal-900 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
                        href={`/conversations/${encodeURIComponent(conversation.id)}/${inboxQuery(view)}`}
                      >
                        {conversation.subject}
                      </Link>
                    </h3>
                    <p className="mt-1 break-words text-sm text-slate-700">
                      {conversation.customer.name} · {conversation.customer.email}
                    </p>
                  </div>
                  <p className="timestamp">
                    Created{' '}
                    <time dateTime={conversation.created_at}>
                      {formatCreatedAt(conversation.created_at)}
                    </time>
                  </p>
                  <span className="ticket-state" data-status={conversation.status}>
                    {STATUS_LABELS[conversation.status]}
                    {conversation.channel && ' · ' + CHANNEL_LABELS[conversation.channel]}
                    {conversation.chat_state === 'waiting' && ' · Waiting for an agent'}
                  </span>
                </article>
              </li>
            ))}
          </ul>

          <nav
            aria-label="Conversation pagination"
            className="mt-6 flex flex-col gap-3 border-t border-slate-200 pt-4 sm:flex-row sm:items-center sm:justify-between"
          >
            <p
              ref={pageStatusRef}
              aria-live="polite"
              className="rounded-sm text-sm text-slate-600 focus:outline-2 focus:outline-offset-2 focus:outline-teal-700"
              tabIndex={-1}
            >
              Showing {firstResult}–{lastResult} of {count}
            </p>
            <div className="flex gap-2">
              <button
                aria-label="Previous page"
                className="rounded-md border border-slate-500 px-3 py-2 text-sm font-medium hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 disabled:cursor-not-allowed disabled:opacity-50"
                disabled={loading || !data.previous}
                onClick={() => {
                  pageFocusPending.current = true;
                  changeView({ page: page - 1 });
                }}
                type="button"
              >
                Previous
              </button>
              <span className="self-center px-2 text-sm text-slate-700" aria-current="page">
                Page {page}
              </span>
              <button
                aria-label="Next page"
                className="rounded-md border border-slate-500 px-3 py-2 text-sm font-medium hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 disabled:cursor-not-allowed disabled:opacity-50"
                disabled={loading || !data.next}
                onClick={() => {
                  pageFocusPending.current = true;
                  changeView({ page: page + 1 });
                }}
                type="button"
              >
                Next
              </button>
            </div>
          </nav>
        </>
      )}
    </section>
  );
}
