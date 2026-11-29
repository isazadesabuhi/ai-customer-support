'use client';

import { FormEvent, useEffect, useState } from 'react';
import { AuthenticationError, CurrentUser, getCurrentUser, signIn, signOut } from '@/lib/auth-api';

export function AuthPanel() {
  const [user, setUser] = useState<CurrentUser | null>(null);
  const [checkingSession, setCheckingSession] = useState(true);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');

  useEffect(() => {
    let active = true;
    getCurrentUser()
      .then((currentUser) => {
        if (active) setUser(currentUser);
      })
      .catch(() => {
        if (active) setUser(null);
      })
      .finally(() => {
        if (active) setCheckingSession(false);
      });
    return () => {
      active = false;
    };
  }, []);

  async function handleSignIn(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const username = String(form.get('username') ?? '');
    const password = String(form.get('password') ?? '');
    setBusy(true);
    setMessage('');
    try {
      const currentUser = await signIn(username, password);
      setUser(currentUser);
      formElement.reset();
    } catch (error) {
      setMessage(
        error instanceof AuthenticationError ? error.message : 'Sign-in failed. Try again.',
      );
    } finally {
      setBusy(false);
    }
  }

  async function handleSignOut() {
    setBusy(true);
    setMessage('');
    try {
      await signOut();
      setUser(null);
    } catch (error) {
      setMessage(
        error instanceof AuthenticationError ? error.message : 'Sign-out failed. Try again.',
      );
      if (error instanceof AuthenticationError && error.message.includes('expired')) {
        setUser(null);
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <section
      aria-labelledby="auth-heading"
      className="w-full max-w-md rounded-2xl bg-white p-8 shadow-sm ring-1 ring-slate-200"
    >
      <h2 id="auth-heading" className="text-xl font-semibold">
        Support workspace
      </h2>
      {checkingSession ? (
        <p role="status" className="mt-5 text-sm text-slate-600">
          Checking your session…
        </p>
      ) : user ? (
        <div className="mt-5 space-y-4">
          <p>
            Signed in as <strong>{user.username}</strong>
          </p>
          <p className="text-sm capitalize text-slate-600">{user.role.replaceAll('_', ' ')}</p>
          <button
            className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 disabled:opacity-60"
            disabled={busy}
            onClick={handleSignOut}
            type="button"
          >
            {busy ? 'Signing out…' : 'Sign out'}
          </button>
        </div>
      ) : (
        <form className="mt-5 space-y-4" onSubmit={handleSignIn}>
          <label className="block text-sm font-medium" htmlFor="username">
            Username
            <input
              autoComplete="username"
              className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 focus:border-teal-700 focus:outline-2 focus:outline-teal-700"
              id="username"
              name="username"
              required
            />
          </label>
          <label className="block text-sm font-medium" htmlFor="password">
            Password
            <input
              autoComplete="current-password"
              className="mt-1 block w-full rounded-lg border border-slate-300 px-3 py-2 focus:border-teal-700 focus:outline-2 focus:outline-teal-700"
              id="password"
              name="password"
              required
              type="password"
            />
          </label>
          <button
            className="w-full rounded-lg bg-teal-800 px-4 py-2.5 font-medium text-white hover:bg-teal-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 disabled:opacity-60"
            disabled={busy}
            type="submit"
          >
            {busy ? 'Signing in…' : 'Sign in'}
          </button>
        </form>
      )}
      {message && (
        <p className="mt-4 text-sm text-red-800" role="alert">
          {message}
        </p>
      )}
    </section>
  );
}
