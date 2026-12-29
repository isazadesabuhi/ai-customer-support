'use client';

import { useEffect, useRef, useState } from 'react';
import { applyStaffChatAction, getStaffChat, type StaffChat } from '@/lib/staff-chat-api';

const stateLabels = {
  bot: 'Automatic chat',
  waiting: 'Visitor waiting for an agent',
  human: 'Human support active',
  closed: 'Chat ended',
};

export function StaffChatPanel({
  conversationId,
  canWrite,
}: {
  conversationId: string;
  canWrite: boolean;
}) {
  const [state, setState] = useState<StaffChat>();
  const [text, setText] = useState('');
  const [pending, setPending] = useState<{ client_id: string; text: string }>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [pollOffline, setPollOffline] = useState(false);
  const inFlight = useRef(false);
  const revision = useRef(0);

  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    let delay = 2500;
    async function poll() {
      if (controller.signal.aborted) return;
      if (!document.hidden && !inFlight.current) {
        const observed = revision.current;
        try {
          const result = await getStaffChat(conversationId, controller.signal);
          if (!controller.signal.aborted && revision.current === observed) {
            setState(result);
            setPollOffline(false);
          }
          delay = 2500;
        } catch {
          if (!controller.signal.aborted) setPollOffline(true);
          delay = Math.min(delay * 2, 20000);
        }
      }
      if (!controller.signal.aborted) timer = setTimeout(poll, delay);
    }
    void poll();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [conversationId]);

  async function act(takeover: boolean) {
    if (inFlight.current) return;
    inFlight.current = true;
    revision.current += 1;
    setBusy(true);
    setError('');
    try {
      if (takeover) {
        await applyStaffChatAction(conversationId, { action: 'takeover' });
      } else {
        const reply = pending ?? { client_id: crypto.randomUUID(), text: text.trim() };
        if (!reply.text) return;
        setPending(reply);
        await applyStaffChatAction(conversationId, { action: 'reply', ...reply });
        setPending(undefined);
        setText('');
      }
      setState(await getStaffChat(conversationId));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not confirm the chat action.');
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  return (
    <section
      aria-label="Live chat"
      className="mt-4 rounded-lg border border-slate-200 bg-slate-50 p-4"
    >
      <h3 className="font-semibold">Live chat</h3>
      {state && (
        <p role="status" className="mt-1 text-sm">
          {stateLabels[state.state]}
        </p>
      )}
      {pollOffline && (
        <p role="status" className="mt-2 text-sm">
          Live updates are retrying.
        </p>
      )}
      {state?.results.length ? (
        <ol
          aria-label="Recent chat messages"
          role="log"
          className="mt-3 max-h-80 space-y-2 overflow-auto text-sm"
          tabIndex={0}
        >
          {state.results.map((message) => (
            <li key={message.id} className="rounded border border-slate-200 bg-white p-2">
              <span className="font-medium">
                {message.sender === 'customer' ? 'Visitor' : 'Support'}
              </span>
              <p className="mt-1 whitespace-pre-wrap break-words">{message.content}</p>
            </li>
          ))}
        </ol>
      ) : null}
      {error && (
        <p role="alert" className="mt-2 text-sm text-rose-900">
          {error}
        </p>
      )}
      {canWrite && state?.can_take_over && (
        <button
          type="button"
          disabled={busy}
          onClick={() => void act(true)}
          className="mt-3 min-h-11 rounded-md border border-teal-900 px-3 py-2 text-sm font-medium disabled:opacity-50"
        >
          Take over chat
        </button>
      )}
      {canWrite && state?.can_reply && (
        <form
          className="mt-3 space-y-2"
          onSubmit={(event) => {
            event.preventDefault();
            void act(false);
          }}
        >
          <label className="block text-sm">
            Reply to visitor
            <textarea
              required
              maxLength={2000}
              value={text}
              readOnly={Boolean(pending)}
              onChange={(event) => setText(event.target.value)}
              className="mt-1 block w-full rounded border border-slate-400 px-3 py-2"
            />
          </label>
          <button
            type="submit"
            disabled={busy || !text.trim()}
            className="min-h-11 rounded-md bg-teal-800 px-3 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            {pending ? 'Retry chat reply' : 'Send chat reply'}
          </button>
        </form>
      )}
    </section>
  );
}
