'use client';
import Link from 'next/link';
import { useEffect, useRef, useState } from 'react';
import { API_BASE_URL } from '@/lib/api-config';
import { getCsrfToken } from '@/lib/auth-api';

const endpoint = `${API_BASE_URL}/auth/billing/`;
type Status = {
  plan: 'starter' | 'team';
  limit: number;
  used: number;
  status: string;
  paid_until: string | null;
  cancel_at_end: boolean;
  cancel_at: string | null;
  can_checkout: boolean;
  can_cancel: boolean;
};
type Action = 'checkout' | 'cancel' | 'refresh';
class BillingAccessDenied extends Error {}
function parse(value: Partial<Status> | null): Status {
  if (
    !value ||
    !['starter', 'team'].includes(value.plan ?? '') ||
    !Number.isInteger(value.used) ||
    !Number.isInteger(value.limit) ||
    typeof value.status !== 'string' ||
    typeof value.can_checkout !== 'boolean' ||
    typeof value.can_cancel !== 'boolean' ||
    typeof value.cancel_at_end !== 'boolean' ||
    !(
      value.cancel_at === null ||
      (typeof value.cancel_at === 'string' && Number.isFinite(Date.parse(value.cancel_at)))
    ) ||
    !(
      value.paid_until === null ||
      (typeof value.paid_until === 'string' && Number.isFinite(Date.parse(value.paid_until)))
    )
  )
    throw new Error('Billing returned an unreadable status.');
  return value as Status;
}
async function request(action?: Action, signal?: AbortSignal) {
  const response = await fetch(endpoint, {
    credentials: 'include',
    cache: 'no-store',
    signal,
    ...(action
      ? {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', 'X-CSRFToken': await getCsrfToken() },
          body: JSON.stringify({ action }),
        }
      : {}),
  });
  if (response.status === 401 || response.status === 403)
    throw new BillingAccessDenied('Sign in as a workspace manager to manage billing.');
  const data = await response.json().catch(() => null);
  if (!response.ok)
    throw new Error(typeof data?.detail === 'string' ? data.detail : 'Could not load billing.');
  return data;
}
const button = 'rounded border border-slate-500 px-3 py-2 disabled:opacity-50';
export function BillingPanel() {
  const [state, setState] = useState<Status | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const lock = useRef(false);
  useEffect(() => {
    const controller = new AbortController();
    request(undefined, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setState(parse(data));
      })
      .catch((cause) => {
        if (!controller.signal.aborted) setError(cause.message);
      });
    return () => controller.abort();
  }, []);
  async function act(action: Action) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setError('');
    setConfirm(false);
    try {
      const data = await request(action);
      if (
        action === 'checkout' &&
        typeof data?.url === 'string' &&
        new URL(data.url).origin === 'https://checkout.stripe.com'
      ) {
        window.location.assign(data.url);
      } else setState(parse(data));
    } catch (cause) {
      if (cause instanceof BillingAccessDenied) setState(null);
      setError(cause instanceof Error ? cause.message : 'Billing is unavailable.');
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  return (
    <div className="mt-4 space-y-4">
      <p>Stripe test mode</p>
      <div role="status">
        {state ? (
          <>
            <p>
              <strong>{state.plan === 'team' ? 'Team' : 'Starter'}</strong> · {state.used} of{' '}
              {state.limit} seats in use
            </p>
            <p>Subscription status: {state.status.replaceAll('_', ' ')}</p>
            {state.cancel_at && (
              <p>Cancellation takes effect {new Date(state.cancel_at).toLocaleString()}</p>
            )}
            {state.paid_until && <p>Paid through {new Date(state.paid_until).toLocaleString()}</p>}
          </>
        ) : (
          !error && 'Loading billing…'
        )}
      </div>
      {error && <p role="alert">{error}</p>}
      {state && (
        <div className="flex flex-wrap gap-2">
          {state.can_checkout && (
            <button className={button} disabled={busy} onClick={() => act('checkout')}>
              {state.status === 'pending' ? 'Resume test checkout' : 'Upgrade to Team'}
            </button>
          )}
          <button className={button} disabled={busy} onClick={() => act('refresh')}>
            Refresh billing status
          </button>
          {state.can_cancel && !confirm && (
            <button className={button} disabled={busy} onClick={() => setConfirm(true)}>
              Cancel subscription
            </button>
          )}
        </div>
      )}
      {confirm && (
        <div className="space-y-2">
          <p>
            Cancel at the end of the billing period? Existing members keep access. New invitations
            will use the Starter seat limit.
          </p>
          <button className={button} onClick={() => act('cancel')}>
            Confirm period-end cancellation
          </button>{' '}
          <button className={button} onClick={() => setConfirm(false)}>
            Keep subscription
          </button>
        </div>
      )}
      <Link className="text-teal-900 underline" href="/">
        Return to workspace
      </Link>
    </div>
  );
}
