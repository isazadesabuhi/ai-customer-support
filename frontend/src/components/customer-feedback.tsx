'use client';

import { useEffect, useRef, useState } from 'react';
import { isFeedbackProof, staffFeedback, submitCustomerFeedback } from '@/lib/feedback-api';

const button =
  'min-h-11 rounded-md border border-teal-900 px-4 py-2 text-sm font-medium disabled:opacity-50';
const input = 'mt-1 block w-full rounded-md border border-slate-400 px-3 py-2';

export function CustomerFeedbackForm() {
  const [proof, setProof] = useState('');
  const [rating, setRating] = useState('');
  const [comment, setComment] = useState('');
  const [error, setError] = useState('');
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);
  const submissionLock = useRef(false);

  useEffect(() => {
    const timer = setTimeout(() => {
      const fragment = window.location.hash.slice(1);
      if (fragment) {
        if (isFeedbackProof(fragment)) setProof(fragment);
        window.history.replaceState(
          window.history.state,
          '',
          window.location.pathname + window.location.search,
        );
      }
    }, 0);
    return () => clearTimeout(timer);
  }, []);

  async function send() {
    if (!proof || !rating || submissionLock.current) return;
    submissionLock.current = true;
    setBusy(true);
    setError('');
    try {
      await submitCustomerFeedback(proof, Number(rating), comment);
      setProof('');
      setComment('');
      setDone(true);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not submit feedback.');
    } finally {
      submissionLock.current = false;
      setBusy(false);
    }
  }

  if (done) return <p role="status">Thank you for sharing your feedback.</p>;
  if (!proof) return <p role="status">A valid feedback link is required.</p>;
  return (
    <form
      className="space-y-4"
      onSubmit={(event) => {
        event.preventDefault();
        void send();
      }}
    >
      <label className="block text-sm">
        How satisfied were you with your support?
        <select
          required
          disabled={busy}
          className={input}
          value={rating}
          onChange={(event) => setRating(event.target.value)}
        >
          <option value="">Select a rating</option>
          <option value="1">1 · Very dissatisfied</option>
          <option value="2">2 · Dissatisfied</option>
          <option value="3">3 · Neutral</option>
          <option value="4">4 · Satisfied</option>
          <option value="5">5 · Very satisfied</option>
        </select>
      </label>
      <label className="block text-sm">
        Comment (optional)
        <textarea
          disabled={busy}
          className={input}
          value={comment}
          maxLength={1000}
          rows={4}
          onChange={(event) => setComment(event.target.value)}
        />
      </label>
      {error && (
        <p role="alert" className="text-sm text-rose-900">
          {error}
        </p>
      )}
      <button
        type="submit"
        className={`${button} bg-teal-800 text-white`}
        disabled={busy || !rating}
      >
        Send feedback
      </button>
    </form>
  );
}

export function StaffFeedbackLink({ conversationId }: { conversationId: string }) {
  const [state, setState] = useState<{ available: boolean; submitted: boolean }>();
  const [link, setLink] = useState('');
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    void staffFeedback(conversationId, false, controller.signal)
      .then((result) => {
        if (!controller.signal.aborted) setState(result);
      })
      .catch(() => {
        if (!controller.signal.aborted) setError('Could not load feedback status.');
      });
    return () => controller.abort();
  }, [conversationId]);

  async function issue() {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const { proof } = await staffFeedback(conversationId, true);
      if (!isFeedbackProof(proof)) throw new Error('Could not read the feedback credential.');
      setLink(`${window.location.origin}/feedback/#${proof}`);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not create the feedback link.');
    } finally {
      setBusy(false);
    }
  }

  if (!state?.available && !state?.submitted && !error) return null;
  return (
    <section
      aria-label="Customer feedback"
      className="mt-4 space-y-3 rounded-lg border border-slate-200 p-4"
    >
      {state?.submitted && <p className="text-sm">The customer has submitted feedback.</p>}
      {state?.available && !link && (
        <button type="button" className={button} disabled={busy} onClick={() => void issue()}>
          Create feedback link
        </button>
      )}
      {link && (
        <div className="space-y-2">
          <label className="block text-sm">
            Shareable feedback link
            <input
              className={input}
              value={link}
              readOnly
              onFocus={(event) => event.target.select()}
            />
          </label>
          <button
            type="button"
            className={button}
            onClick={() => {
              if (!navigator.clipboard) {
                setNotice('Select the link and copy it.');
                return;
              }
              void navigator.clipboard
                .writeText(link)
                .then(() => setNotice('Link copied.'))
                .catch(() => setNotice('Select the link and copy it.'));
            }}
          >
            Copy link
          </button>
          <p className="text-sm text-slate-600">
            Share this link with the customer in an approved email reply.
          </p>
        </div>
      )}
      {notice && <p role="status">{notice}</p>}
      {error && (
        <p role="alert" className="text-sm text-rose-900">
          {error}
        </p>
      )}
    </section>
  );
}
