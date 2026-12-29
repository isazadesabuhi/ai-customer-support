'use client';

import Link from 'next/link';
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { API_BASE_URL } from '@/lib/api-config';
import { getCsrfToken } from '@/lib/auth-api';

const invitations = `${API_BASE_URL}/auth/invitations/`;
const field = 'mt-1 block w-full rounded border border-slate-500 p-2';

export function OnboardingForm({ team = false }: { team?: boolean }) {
  const [company, setCompany] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [status, setStatus] = useState('');
  const submitting = useRef(false);

  useEffect(() => {
    if (!team) return;
    const controller = new AbortController();
    async function load() {
      try {
        const response = await fetch(invitations, {
          credentials: 'include',
          cache: 'no-store',
          signal: controller.signal,
        });
        if (!response.ok)
          throw new Error(
            response.status === 403
              ? 'Sign in as a workspace manager to invite members.'
              : 'Could not load the company. Reload to retry.',
          );
        const data = await response.json();
        if (typeof data.company !== 'string' || !data.company)
          throw new Error('Company registration is required before inviting members.');
        if (!controller.signal.aborted) setCompany(data.company);
      } catch (cause) {
        if (!controller.signal.aborted)
          setError(cause instanceof Error ? cause.message : 'Company unavailable.');
      }
    }
    void load();
    return () => controller.abort();
  }, [team]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitting.current) return;
    const form = event.currentTarget;
    const values = Object.fromEntries(new FormData(form));
    submitting.current = true;
    setBusy(true);
    setError('');
    setStatus('');
    try {
      const csrf = await getCsrfToken();
      const response = await fetch(team ? invitations : invitations + 'redeem/', {
        method: 'POST',
        credentials: 'include',
        cache: 'no-store',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf },
        body: JSON.stringify(values),
      });
      if (response.status !== (team ? 204 : 201)) {
        const data = await response.json().catch(() => null);
        throw new Error(
          typeof data?.detail === 'string' ? data.detail : 'Check the form details and try again.',
        );
      }
      form.reset();
      setStatus(
        team
          ? 'Invitation sent. It expires in 24 hours.'
          : 'Your account is ready. Sign in to open your workspace.',
      );
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'The request could not be completed.');
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }

  return (
    <main className="entry">
      <section>
        <h1>{team ? 'Invite a team member' : 'Accept your invitation'}</h1>
        {company && <p>{company}</p>}
        {(!team || company) && (
          <form className="mt-5 space-y-4" method="post" onSubmit={submit}>
            {team ? (
              <>
                <label className="block">
                  Member email
                  <input className={field} name="email" type="email" required maxLength={254} />
                </label>
                <label className="block">
                  Support role
                  <select className={field} name="role">
                    <option value="support_agent">Agent</option>
                    <option value="support_manager">Manager</option>
                  </select>
                </label>
              </>
            ) : (
              <>
                <label className="block">
                  Invitation code
                  <input
                    className={field}
                    name="code"
                    autoComplete="one-time-code"
                    required
                    minLength={43}
                    maxLength={43}
                  />
                </label>
                <label className="block">
                  Username
                  <input
                    className={field}
                    name="username"
                    autoComplete="username"
                    required
                    maxLength={150}
                  />
                </label>
                <label className="block">
                  Password (at least 12 characters)
                  <input
                    className={field}
                    name="password"
                    autoComplete="new-password"
                    type="password"
                    required
                    minLength={12}
                    maxLength={128}
                  />
                </label>
              </>
            )}
            <button
              className="rounded bg-teal-800 px-4 py-2 text-white"
              type="submit"
              disabled={busy}
            >
              {team ? 'Send invitation' : 'Create account'}
            </button>
          </form>
        )}
        <p role="status">{status}</p>
        {error && <p role="alert">{error}</p>}
        <nav className="mt-5 flex flex-wrap gap-4 text-teal-900 underline">
          <Link href="/">Support workspace</Link>
          {company && <Link href="/automation">Automation settings</Link>}
          {company && <Link href="/chat-settings">Chatbot settings</Link>}
          <Link href="/demo">Try the simulated demo</Link>
        </nav>
      </section>
    </main>
  );
}
