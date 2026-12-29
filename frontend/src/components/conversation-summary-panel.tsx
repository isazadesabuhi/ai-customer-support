'use client';

import { useEffect, useState } from 'react';
import { AuthenticationError, getCurrentUser } from '@/lib/auth-api';
import {
  ConversationSummaryState,
  requestConversationSummary,
  SummaryRequestError,
} from '@/lib/conversation-summary-api';

const POLL_INTERVAL = 1500;
const MAX_POLLS = 40;
const FRESHNESS_INTERVAL = 15000;

const failureMessages = {
  access_changed: 'Access changed before the summary could be generated.',
  source_changed: 'Messages changed during generation. Request a new summary.',
  worker_timeout: 'Summary generation expired. You can try again.',
  configuration: 'Summary generation is unavailable.',
  timeout: 'The summary service took too long to respond.',
  invalid_output: 'The summary service returned an invalid result.',
  provider_unavailable: 'The summary service is temporarily unavailable.',
  internal: 'The summary could not be generated.',
};

export function ConversationSummaryPanel({
  conversationId,
  canGenerate,
  onSessionExpired,
}: {
  conversationId: string;
  canGenerate: boolean;
  onSessionExpired: () => void;
}) {
  const [result, setResult] = useState<ConversationSummaryState | null>(null);
  const [error, setError] = useState('');
  const [operation, setOperation] = useState({ generate: false });
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    let polls = 0;

    async function request(generate = false) {
      try {
        const next = await requestConversationSummary(conversationId, controller.signal, generate);
        if (controller.signal.aborted) return;
        setResult(next);
        setLoading(false);
        if (next.status === 'queued' || next.status === 'running') {
          if (polls >= MAX_POLLS) {
            setError('Summary generation is still in progress. Check again in a moment.');
          } else {
            polls += 1;
            timer = setTimeout(() => void request(), POLL_INTERVAL);
          }
        } else if (next.status === 'current') {
          timer = setTimeout(() => void request(), FRESHNESS_INTERVAL);
        }
      } catch (cause) {
        if (controller.signal.aborted) return;
        if (cause instanceof SummaryRequestError && cause.status === 403) {
          try {
            await getCurrentUser();
          } catch (sessionError) {
            if (
              !controller.signal.aborted &&
              sessionError instanceof AuthenticationError &&
              sessionError.code === 'unauthenticated'
            ) {
              onSessionExpired();
              return;
            }
          }
        } else if (cause instanceof AuthenticationError && cause.code === 'unauthenticated') {
          onSessionExpired();
          return;
        }
        if (controller.signal.aborted) return;
        setError(
          cause instanceof SummaryRequestError
            ? cause.message
            : 'Could not load the conversation summary.',
        );
        setResult(null);
        setLoading(false);
      }
    }
    void request(operation.generate);
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [conversationId, onSessionExpired, operation]);

  function start(generate: boolean) {
    setError('');
    setLoading(true);
    setOperation({ generate });
  }

  const summary = result?.summary;
  const status = result?.status;
  const pending = status === 'queued' || status === 'running';
  const mayGenerate = status === 'missing' || status === 'stale' || status === 'failed';

  return (
    <section
      className="mt-4 rounded-lg border border-slate-200 bg-slate-50 p-4"
      aria-label="AI conversation summary"
    >
      <h3 className="font-semibold text-slate-900">AI summary</h3>
      {loading && (
        <p role="status" className="mt-2 text-sm">
          Loading summary…
        </p>
      )}
      {!loading && pending && !error && (
        <p role="status" className="mt-2 text-sm">
          Generating summary…
        </p>
      )}
      {!loading && status === 'empty' && (
        <p className="mt-2 text-sm">No messages to summarize yet.</p>
      )}
      {!loading && status === 'missing' && (
        <p className="mt-2 text-sm">No summary has been generated.</p>
      )}
      {!loading && status === 'stale' && (
        <p role="status" className="mt-2 text-sm">
          Messages changed since the last summary.
        </p>
      )}
      {!loading && result?.error_code && (
        <p role="alert" className="mt-2 text-sm">
          {failureMessages[result.error_code]}
        </p>
      )}
      {summary && !loading && (
        <div className="mt-2 space-y-3 break-words text-sm">
          <p role="status">{summary.customer_issue}</p>
          {(
            [
              ['Reported facts', summary.reported_facts],
              ['Unresolved questions', summary.unresolved_questions],
              ['Recent actions', summary.recent_actions],
            ] as const
          ).map(
            ([title, items]) =>
              items.length > 0 && (
                <div key={title}>
                  <h4 className="font-medium">{title}</h4>
                  <ul className="list-disc pl-5">
                    {items.map((item, index) => (
                      <li key={index}>{item}</li>
                    ))}
                  </ul>
                </div>
              ),
          )}
          <p className="text-slate-600">
            Based on {summary.source_count} {summary.source_count === 1 ? 'message' : 'messages'}.
            {summary.source_incomplete
              ? ' Earlier or longer messages are only partly covered.'
              : ''}
            {' Generated '}
            <time dateTime={summary.generated_at}>
              {new Date(summary.generated_at).toLocaleString()}
            </time>
            .
          </p>
        </div>
      )}
      {!loading && (error || (mayGenerate && canGenerate)) && (
        <>
          {error && (
            <p role="alert" className="mt-2 text-sm text-rose-900">
              {error}
            </p>
          )}
          <button
            type="button"
            onClick={() => start(!error)}
            className="mt-2 min-h-11 rounded-md border border-teal-800 px-3 py-2 text-sm font-medium text-teal-900 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
          >
            {error
              ? 'Check summary status'
              : status === 'missing'
                ? 'Generate summary'
                : 'Refresh summary'}
          </button>
        </>
      )}
    </section>
  );
}
