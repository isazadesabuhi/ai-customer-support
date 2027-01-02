'use client';

import { useCallback, useEffect, useEffectEvent, useRef, useState } from 'react';
import { AuthenticationError, getCurrentUser } from '@/lib/auth-api';
import {
  DraftApiError,
  draftDelivery,
  type DraftDelivery,
  emailStatusLabels,
  getMessageDrafts,
  reviewDraft,
  SupportDraft,
  updateDraft,
} from '@/lib/drafts-api';
import { draftLanguageLabel } from '@/lib/support-languages';

type Props = {
  conversationId: string;
  messageId: string;
  messageOrdinal?: number;
  permissions: string[];
  onSessionExpired: () => void;
  availableDraftId?: string;
  hideWhenEmpty?: boolean;
  email?: boolean;
};
const EDIT = 'support.change_draftresponse';
const REVIEW = 'support.review_draftresponse';
const formatDate = (value: string) =>
  new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(
    new Date(value),
  );

export function DraftReviewPanel({
  conversationId,
  messageId,
  messageOrdinal,
  permissions,
  onSessionExpired,
  availableDraftId,
  hideWhenEmpty = false,
  email = false,
}: Props) {
  const [draft, setDraft] = useState<SupportDraft | null>(null);
  const [text, setText] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [reload, setReload] = useState(0);
  const loadVersion = useRef(0);
  const heading = useRef<HTMLHeadingElement>(null);
  const editor = useRef<HTMLTextAreaElement>(null);
  const canEdit = permissions.includes(EDIT);
  const canReview = permissions.includes(REVIEW);

  const load = useCallback(async () => {
    const version = ++loadVersion.current;
    setLoading(true);
    setError('');
    try {
      const results = await getMessageDrafts(conversationId, messageId);
      if (version !== loadVersion.current) return;
      const next = results[0] ?? null;
      setDraft(next);
      setText(next?.text ?? '');
    } catch (cause) {
      if (version !== loadVersion.current) return;
      if (cause instanceof DraftApiError && cause.code === 'forbidden') {
        try {
          await getCurrentUser();
          if (version !== loadVersion.current) return;
          setError('Your account does not have access to this draft.');
        } catch (sessionError) {
          if (version !== loadVersion.current) return;
          if (
            sessionError instanceof AuthenticationError &&
            sessionError.code === 'unauthenticated'
          )
            onSessionExpired();
          else setError('Could not verify access. Check the connection and retry.');
        }
      } else
        setError(
          cause instanceof DraftApiError ? cause.message : 'Could not load this draft. Retry.',
        );
    } finally {
      if (version === loadVersion.current) setLoading(false);
    }
  }, [conversationId, messageId, onSessionExpired]);

  const alreadyShowing = useEffectEvent(
    (id: string) => draft?.id === id && draft.message_id === messageId,
  );
  useEffect(() => {
    if (availableDraftId && alreadyShowing(availableDraftId)) return;
    const timer = setTimeout(() => void load(), 0);
    return () => {
      clearTimeout(timer);
      loadVersion.current += 1;
    };
  }, [load, availableDraftId, reload]);

  async function mutate(action: () => Promise<SupportDraft>, success: string) {
    if (busy) return;
    heading.current?.focus();
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const updated = await action();
      setDraft(updated);
      setText(updated.text);
      setNotice(success);
    } catch (cause) {
      const conflict = cause instanceof DraftApiError && cause.code === 'conflict';
      const failureMessage = conflict
        ? 'The draft changed or was already reviewed. The latest version is being loaded.'
        : cause instanceof DraftApiError
          ? cause.message
          : 'The update could not be confirmed. Reloading the server version.';
      // A write may have committed even if its response was lost. Reconcile from the server before allowing another decision.
      setDraft(null);
      setText('');
      await load();
      setNotice(failureMessage);
    } finally {
      setBusy(false);
    }
  }

  if (loading && hideWhenEmpty) return null;
  if (loading)
    return (
      <p role="status" className="mt-3 text-sm text-slate-600">
        Loading draft…
      </p>
    );
  if (error && !draft)
    return (
      <div className="mt-3" role="alert">
        <p>{error}</p>
        <button
          type="button"
          onClick={() => setReload((value) => value + 1)}
          className="mt-2 rounded border px-3 py-2"
        >
          Retry draft load
        </button>
      </div>
    );
  if (!draft && hideWhenEmpty) return null;
  if (!draft)
    return <p className="mt-3 text-sm text-slate-600">No draft available for this message.</p>;
  const pending = draft.status === 'pending';
  const hasUnsavedEdits = text !== draft.text;
  const canSave =
    pending && canEdit && text.trim().length > 0 && text.length <= 10000 && hasUnsavedEdits;

  return (
    <section
      className="mt-4 rounded-lg border border-indigo-200 bg-indigo-50 p-4"
      aria-label={
        messageOrdinal ? `Draft review for customer message ${messageOrdinal}` : 'AI draft review'
      }
    >
      <h4 ref={heading} tabIndex={-1} className="font-semibold text-slate-900">
        Suggested response
      </h4>
      <p role="status" className="text-sm not-empty:mt-2">
        {notice}
        {pending &&
          canEdit &&
          canReview &&
          hasUnsavedEdits &&
          `${notice ? ' ' : ''}Save or discard your unsaved edits before reviewing this draft.`}
      </p>
      {error && (
        <p role="alert" className="mt-2 text-sm text-rose-900">
          {error}
        </p>
      )}
      {pending && canEdit ? (
        <label className="mt-3 block text-sm font-medium" htmlFor={`draft-${draft.id}`}>
          Draft text
          <textarea
            ref={editor}
            id={`draft-${draft.id}`}
            aria-describedby={`draft-help-${draft.id}`}
            aria-invalid={text.length > 0 && !text.trim()}
            required
            className="mt-1 min-h-32 w-full rounded-md border border-slate-500 bg-white p-3 font-normal focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
            maxLength={10000}
            value={text}
            onChange={(event) => setText(event.target.value)}
            disabled={busy}
          />
        </label>
      ) : (
        <p className="mt-3 whitespace-pre-wrap break-words text-sm">{draft.text}</p>
      )}
      {pending && canEdit && (
        <p id={`draft-help-${draft.id}`} className="mt-1 text-xs text-slate-700">
          Draft cannot be blank. Maximum 10,000 characters; {text.length} entered.
        </p>
      )}
      <p className="mt-2 text-sm text-slate-700">
        Status: {draft.status}.{' '}
        {draft.requires_human_review ? 'Human review required.' : 'Review complete.'}
      </p>
      <p className="text-sm text-slate-700">Draft language: {draftLanguageLabel(draft.language)}</p>
      {draft.reviewed_at && (
        <p className="text-sm text-slate-700">
          Reviewed {formatDate(draft.reviewed_at)}
          {draft.reviewed_by_id !== null ? ` by support user ${draft.reviewed_by_id}` : ''}.
        </p>
      )}
      {email && draft.status === 'approved' && (
        <EmailDeliveryActions
          key={draft.id}
          conversationId={conversationId}
          messageId={messageId}
          draftId={draft.id}
          canSend={permissions.includes('support.add_message')}
        />
      )}
      <p className="text-xs text-slate-600">
        Last updated <time dateTime={draft.updated_at}>{formatDate(draft.updated_at)}</time>
      </p>
      {pending && canEdit && (
        <div className="mt-3 flex flex-wrap gap-2">
          <button
            type="button"
            disabled={!canSave || busy}
            onClick={() =>
              void mutate(
                () => updateDraft(conversationId, messageId, draft.id, text, draft.updated_at),
                'Draft saved.',
              )
            }
            className="min-h-11 rounded-md bg-indigo-900 px-3 py-2 text-sm font-medium text-white disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
          >
            {busy ? 'Saving…' : 'Save draft'}
          </button>
          {hasUnsavedEdits && (
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                editor.current?.focus();
                setText(draft.text);
              }}
              className="min-h-11 rounded-md border border-indigo-900 px-3 py-2 text-sm font-medium text-indigo-950 disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
            >
              Discard edits
            </button>
          )}
        </div>
      )}
      {pending && canReview && (
        <div className="mt-3 flex flex-wrap gap-2">
          <button
            type="button"
            disabled={busy || (canEdit && hasUnsavedEdits)}
            onClick={() =>
              void mutate(
                () =>
                  reviewDraft(conversationId, messageId, draft.id, 'approved', draft.updated_at),
                'Draft approved. No message was sent.',
              )
            }
            className="min-h-11 rounded-md bg-teal-800 px-3 py-2 text-sm font-medium text-white disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
          >
            Approve draft
          </button>
          <button
            type="button"
            disabled={busy || (canEdit && hasUnsavedEdits)}
            onClick={() =>
              void mutate(
                () =>
                  reviewDraft(conversationId, messageId, draft.id, 'rejected', draft.updated_at),
                'Draft rejected. No message was sent.',
              )
            }
            className="min-h-11 rounded-md border border-rose-800 px-3 py-2 text-sm font-medium text-rose-900 disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-rose-800"
          >
            Reject draft
          </button>
        </div>
      )}
    </section>
  );
}

function EmailDeliveryActions({
  conversationId,
  messageId,
  draftId,
  canSend,
}: {
  conversationId: string;
  messageId: string;
  draftId: string;
  canSend: boolean;
}) {
  const [delivery, setDelivery] = useState<DraftDelivery>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const request = useCallback(
    async (send: boolean) => {
      setBusy(true);
      setError('');
      try {
        setDelivery(await draftDelivery(conversationId, messageId, draftId, send));
      } catch {
        setError(
          send
            ? 'The send could not be confirmed. Refresh delivery status before retrying.'
            : 'Could not load delivery status.',
        );
      } finally {
        setBusy(false);
      }
    },
    [conversationId, draftId, messageId],
  );
  useEffect(() => {
    const timer = setTimeout(() => void request(false), 0);
    return () => clearTimeout(timer);
  }, [request]);
  return (
    <div className="mt-3 flex flex-wrap items-center gap-2 text-sm" aria-busy={busy}>
      {delivery?.status && (
        <p role="status">Email delivery · {emailStatusLabels[delivery.status]}</p>
      )}
      {delivery && !delivery.status && !delivery.available && <p>Email delivery is unavailable.</p>}
      {error && <p role="alert">{error}</p>}
      {!error && delivery?.available && canSend && (
        <button
          type="button"
          disabled={busy}
          onClick={() => void request(true)}
          className="min-h-11 rounded-md border border-teal-800 px-3 py-2 font-medium disabled:opacity-50"
        >
          Send email reply
        </button>
      )}
      {(delivery?.status || error) && (
        <button
          type="button"
          disabled={busy}
          onClick={() => void request(false)}
          className="min-h-11 rounded-md border border-slate-500 px-3 py-2 disabled:opacity-50"
        >
          Refresh delivery status
        </button>
      )}
    </div>
  );
}
