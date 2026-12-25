'use client';

import { FormEvent, useEffect, useState } from 'react';
import { getCsrfToken } from '@/lib/auth-api';
import { API_BASE_URL } from '@/lib/api-config';
import { CONVERSATION_STATUSES, ConversationStatus } from '@/lib/conversations-api';

const ACTIONS = ['assign', 'unassign', 'escalate', 'resolve', 'reopen'] as const;
type Action = (typeof ACTIONS)[number];
type Ticket = {
  status: ConversationStatus;
  assignee: string | null;
  escalated_at: string | null;
  escalation_reason: string;
  updated_at: string;
};
type TicketEvent = { id: number; action: Action; actor: string; assignee: string; reason: string };
const labels = {
  assign: 'Assigned',
  unassign: 'Unassigned',
  escalate: 'Escalated',
  resolve: 'Resolved',
  reopen: 'Reopened',
};
const control =
  'min-h-11 rounded-md border border-slate-400 px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 disabled:opacity-50';

function isObject(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function readTicket(value: unknown): Ticket {
  if (
    !isObject(value) ||
    !CONVERSATION_STATUSES.includes(value.status as ConversationStatus) ||
    (value.assignee !== null && typeof value.assignee !== 'string') ||
    (value.escalated_at !== null && typeof value.escalated_at !== 'string') ||
    typeof value.escalation_reason !== 'string' ||
    typeof value.updated_at !== 'string'
  )
    throw new Error('Invalid ticket state.');
  return value as Ticket;
}

async function request(path: string, init?: RequestInit): Promise<unknown> {
  const response = await fetch(path, { credentials: 'include', cache: 'no-store', ...init });
  const value: unknown = await response.json().catch(() => undefined);
  if (response.ok) return value;
  if (response.status === 409 && isObject(value) && typeof value.detail === 'string') {
    throw new Error(value.detail);
  }
  if (response.status === 400 && isObject(value) && Array.isArray(value.assignee)) {
    throw new Error('Choose an active workspace support user.');
  }
  throw new Error('The ticket operation could not be completed.');
}

export function TicketWorkflow({
  id,
  canChange,
  onChanged,
}: {
  id: string;
  canChange: boolean;
  onChanged: (status: ConversationStatus) => void;
}) {
  const base = `${API_BASE_URL}/conversations/${encodeURIComponent(id)}/workflow/`;
  const [ticket, setTicket] = useState<Ticket | null>(null);
  const [events, setEvents] = useState<TicketEvent[]>([]);
  const [username, setUsername] = useState('');
  const [reason, setReason] = useState('');
  const [revision, setRevision] = useState(0);
  const [page, setPage] = useState(1);
  const [hasNext, setHasNext] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [eventsError, setEventsError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    request(base, { signal: controller.signal })
      .then(readTicket)
      .then(
        (value) => {
          if (!controller.signal.aborted) setTicket(value);
        },
        () => {
          if (!controller.signal.aborted) setError('Could not load ticket workflow.');
        },
      );
    return () => controller.abort();
  }, [base, revision]);

  useEffect(() => {
    const controller = new AbortController();
    request(`${base}events/?page=${page}`, { signal: controller.signal }).then(
      (value) => {
        if (controller.signal.aborted) return;
        if (!isObject(value) || !Array.isArray(value.results)) {
          setEventsError('Could not read ticket activity.');
          return;
        }
        const rows = value.results.filter(
          (row): row is TicketEvent =>
            isObject(row) &&
            typeof row.id === 'number' &&
            ACTIONS.includes(row.action as Action) &&
            typeof row.actor === 'string' &&
            typeof row.assignee === 'string' &&
            typeof row.reason === 'string',
        );
        setEvents(rows);
        setHasNext(typeof value.next === 'string');
        setEventsError('');
      },
      () => {
        if (!controller.signal.aborted) setEventsError('Could not load ticket activity.');
      },
    );
    return () => controller.abort();
  }, [base, page, revision]);

  async function apply(action: Action) {
    if (!ticket || busy) return;
    setBusy(true);
    setError('');
    try {
      const csrf = await getCsrfToken();
      const updated = readTicket(
        await request(base, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf },
          body: JSON.stringify({
            action,
            expected_updated_at: ticket.updated_at,
            ...(action === 'assign' ? { assignee: username } : {}),
            ...(action === 'escalate' ? { reason } : {}),
          }),
        }),
      );
      setTicket(updated);
      setUsername('');
      setReason('');
      setPage(1);
      setRevision((value) => value + 1);
      onChanged(updated.status);
    } catch (cause) {
      setError(
        cause instanceof Error && cause.message.startsWith('The ticket changed.')
          ? cause.message
          : 'The ticket operation could not be completed. Check the current state and inputs.',
      );
    } finally {
      setBusy(false);
    }
  }

  const active = ticket?.status === 'open' || ticket?.status === 'pending';
  return (
    <section className="mt-4 rounded-lg border border-slate-200 p-4" aria-label="Ticket workflow">
      <h3 className="font-semibold">Ticket workflow</h3>
      {error && (
        <div className="mt-2 text-sm">
          <p role="alert" className="text-rose-900">
            {error}
          </p>
          <button
            type="button"
            className={control}
            onClick={() => {
              setError('');
              setRevision((value) => value + 1);
            }}
          >
            Reload ticket
          </button>
        </div>
      )}
      {!ticket && !error && <p role="status">Loading ticket…</p>}
      {ticket && (
        <>
          <p className="mt-1 text-sm">
            {ticket.assignee ? `Assigned to ${ticket.assignee}` : 'Unassigned'}
          </p>
          {ticket.escalation_reason && (
            <p className="mt-1 break-words text-sm">Escalated: {ticket.escalation_reason}</p>
          )}
          {canChange && active && (
            <div className="mt-3 grid gap-2">
              <form
                className="flex flex-wrap items-end gap-2"
                onSubmit={(event: FormEvent) => {
                  event.preventDefault();
                  void apply('assign');
                }}
              >
                <label className="grid gap-1 text-sm">
                  Assignee username
                  <input
                    className={control}
                    maxLength={150}
                    required
                    value={username}
                    onChange={(event) => setUsername(event.target.value)}
                  />
                </label>
                <button className={control} disabled={busy}>
                  Assign
                </button>
                {ticket.assignee && (
                  <button
                    type="button"
                    className={control}
                    disabled={busy}
                    onClick={() => void apply('unassign')}
                  >
                    Unassign
                  </button>
                )}
              </form>
              <form
                className="flex flex-wrap items-end gap-2"
                onSubmit={(event) => {
                  event.preventDefault();
                  void apply('escalate');
                }}
              >
                <label className="grid gap-1 text-sm">
                  Escalation reason
                  <input
                    className={control}
                    maxLength={500}
                    required
                    value={reason}
                    onChange={(event) => setReason(event.target.value)}
                  />
                </label>
                <button className={control} disabled={busy}>
                  Escalate
                </button>
              </form>
              <button
                type="button"
                className={control + ' w-fit'}
                disabled={busy}
                onClick={() => void apply('resolve')}
              >
                Resolve ticket
              </button>
            </div>
          )}
          {canChange && ticket.status === 'resolved' && (
            <button
              type="button"
              className={control + ' mt-2'}
              disabled={busy}
              onClick={() => void apply('reopen')}
            >
              Reopen ticket
            </button>
          )}
        </>
      )}
      <h4 className="mt-4 font-medium">Ticket activity</h4>
      {eventsError && (
        <p role="alert" className="text-sm">
          {eventsError}
        </p>
      )}
      <ul className="mt-1 space-y-1 text-sm">
        {events.map((event) => (
          <li key={event.id} className="break-words">
            {labels[event.action]} by {event.actor}
            {event.assignee ? ' · ' + event.assignee : ''}
            {event.reason ? ' · ' + event.reason : ''}
          </li>
        ))}
      </ul>
      {page > 1 && (
        <button type="button" className={control} onClick={() => setPage(page - 1)}>
          Newer activity
        </button>
      )}
      {hasNext && (
        <button type="button" className={control} onClick={() => setPage(page + 1)}>
          Earlier activity
        </button>
      )}
    </section>
  );
}
