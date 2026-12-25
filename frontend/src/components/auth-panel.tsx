'use client';

import { FormEvent, useCallback, useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { AuthenticationError, CurrentUser, getCurrentUser, signIn, signOut } from '@/lib/auth-api';
import { ConversationsInbox } from '@/components/conversations-inbox';
import { ConversationDetail } from '@/components/conversation-detail';
import { ChatAnalyticsPanel, SupportDashboard } from '@/components/support-dashboard';
import { CustomerProfileView, CustomersDirectory } from '@/components/customer-profiles';
import { KnowledgeManager } from '@/components/knowledge-manager';
import { AutomationSettingsPanel } from '@/components/automation-settings';
import { ChatWidgetSettings } from '@/components/chat-widget-settings';

type AuthPanelProps = {
  conversationId?: string;
  dashboard?: boolean;
  customers?: boolean;
  customerId?: string;
  knowledge?: boolean;
  automation?: boolean;
  chatbot?: boolean;
  chatAnalytics?: boolean;
};

function canViewDashboard(user: CurrentUser) {
  return (
    (user.role === 'support_manager' || user.role === 'superuser') &&
    ['support.view_conversation', 'support.view_aianalysis', 'support.view_draftresponse'].every(
      (permission) => user.permissions.includes(permission),
    )
  );
}

function canViewKnowledge(user: CurrentUser) {
  return (
    (user.role === 'support_manager' || user.role === 'superuser') &&
    user.permissions.includes('support.view_knowledgedocument')
  );
}

function canManageAutomation(user: CurrentUser) {
  return (
    (user.role === 'support_manager' || user.role === 'superuser') &&
    [
      'support.view_conversation',
      'support.change_conversation',
      'support.review_draftresponse',
    ].every((permission) => user.permissions.includes(permission))
  );
}

function canManageChatbot(user: CurrentUser) {
  return (
    (user.role === 'support_manager' || user.role === 'superuser') &&
    ['support.view_conversation', 'support.change_conversation'].every((permission) =>
      user.permissions.includes(permission),
    )
  );
}

function canViewChatAnalytics(user: CurrentUser) {
  return (
    (user.role === 'support_manager' || user.role === 'superuser') &&
    user.permissions.includes('support.view_conversation') &&
    user.permissions.includes('support.view_message')
  );
}

export function AuthPanel({
  conversationId,
  dashboard = false,
  customers = false,
  customerId,
  knowledge = false,
  automation = false,
  chatbot = false,
  chatAnalytics = false,
}: AuthPanelProps) {
  const [user, setUser] = useState<CurrentUser | null>(null);
  const [checkingSession, setCheckingSession] = useState(true);
  const [sessionUnavailable, setSessionUnavailable] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const heading = useRef<HTMLHeadingElement>(null);

  const handleSessionExpired = useCallback(() => {
    heading.current?.focus();
    setUser(null);
    setMessage('Your session expired. Sign in again.');
  }, []);

  async function checkSession() {
    heading.current?.focus();
    setCheckingSession(true);
    setSessionUnavailable(false);
    setMessage('');
    try {
      setUser(await getCurrentUser());
    } catch (error) {
      if (error instanceof AuthenticationError && error.code === 'unauthenticated') {
        setUser(null);
      } else {
        setSessionUnavailable(true);
        setMessage('Could not check your session. Check the connection and retry.');
      }
    } finally {
      setCheckingSession(false);
    }
  }

  useEffect(() => {
    if (conversationId && document.activeElement === document.body) heading.current?.focus();
  }, [conversationId]);

  useEffect(() => {
    let active = true;
    getCurrentUser()
      .then((currentUser) => {
        if (active) setUser(currentUser);
        if (active) setSessionUnavailable(false);
      })
      .catch((error: unknown) => {
        if (!active) return;
        if (error instanceof AuthenticationError && error.code === 'unauthenticated') {
          setUser(null);
          setSessionUnavailable(false);
        } else {
          setUser(null);
          setSessionUnavailable(true);
          setMessage('Could not check your session. Check the connection and retry.');
        }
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
    heading.current?.focus();
    setBusy(true);
    setMessage('');
    try {
      const currentUser = await signIn(username, password);
      setUser(currentUser);
      setSessionUnavailable(false);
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
    heading.current?.focus();
    setBusy(true);
    setMessage('');
    try {
      await signOut();
      setUser(null);
      setSessionUnavailable(false);
    } catch (error) {
      if (error instanceof AuthenticationError && error.code === 'unauthenticated') {
        setUser(null);
        setMessage('Your session has ended. Sign in again.');
      } else {
        try {
          const currentUser = await getCurrentUser();
          setUser(currentUser);
          setMessage('Sign-out was not confirmed. Your session is still active. Retry sign out.');
        } catch (sessionError) {
          if (
            sessionError instanceof AuthenticationError &&
            sessionError.code === 'unauthenticated'
          ) {
            setUser(null);
            setMessage('Your session has ended. Sign in again.');
          } else {
            setMessage('Could not confirm sign-out. Check the connection and retry sign out.');
          }
        }
      }
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="w-full max-w-6xl">
      <section
        aria-labelledby="auth-heading"
        className={`w-full ${user ? 'max-w-6xl' : 'max-w-md'} rounded-2xl bg-white p-6 shadow-sm ring-1 ring-slate-200 sm:p-8`}
      >
        <h2 id="auth-heading" ref={heading} tabIndex={-1} className="text-xl font-semibold">
          Support workspace
        </h2>
        {checkingSession ? (
          <p role="status" className="mt-5 text-sm text-slate-600">
            Checking your session…
          </p>
        ) : sessionUnavailable ? (
          <div className="mt-5 space-y-4">
            <p className="text-sm text-slate-600">Your session could not be checked.</p>
            <button
              className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 disabled:opacity-60"
              disabled={busy}
              onClick={checkSession}
              type="button"
            >
              {checkingSession ? 'Checking…' : 'Retry connection'}
            </button>
          </div>
        ) : user ? (
          <div className="mt-5 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <p>
                Signed in as <strong>{user.username}</strong>
              </p>
              <p className="text-sm capitalize text-slate-600">{user.role.replaceAll('_', ' ')}</p>
            </div>
            <button
              className="w-fit rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 disabled:opacity-60"
              disabled={busy}
              onClick={handleSignOut}
              type="button"
            >
              {busy
                ? 'Signing out…'
                : message.toLowerCase().includes('retry sign out')
                  ? 'Retry sign out'
                  : 'Sign out'}
            </button>
          </div>
        ) : (
          <form className="mt-5 space-y-4" onSubmit={handleSignIn}>
            <label className="block text-sm font-medium" htmlFor="username">
              Username
              <input
                autoComplete="username"
                className="mt-1 block w-full rounded-lg border border-slate-500 px-3 py-2 focus:border-teal-700 focus:outline-2 focus:outline-teal-700"
                id="username"
                name="username"
                required
                disabled={busy}
                aria-describedby={message ? 'auth-message' : undefined}
              />
            </label>
            <label className="block text-sm font-medium" htmlFor="password">
              Password
              <input
                autoComplete="current-password"
                className="mt-1 block w-full rounded-lg border border-slate-500 px-3 py-2 focus:border-teal-700 focus:outline-2 focus:outline-teal-700"
                id="password"
                name="password"
                required
                type="password"
                disabled={busy}
                aria-describedby={message ? 'auth-message' : undefined}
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
        {user &&
          !knowledge &&
          !automation &&
          !chatbot &&
          !chatAnalytics &&
          !customers &&
          !dashboard &&
          !conversationId &&
          canViewDashboard(user) && (
            <Link
              className="mt-4 inline-block font-medium text-teal-900 underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
              href="/dashboard"
            >
              View support dashboard
            </Link>
          )}
        {user && !knowledge && canViewKnowledge(user) && (
          <Link
            className="mt-4 block w-fit font-medium text-teal-900 underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
            href="/knowledge"
          >
            Knowledge base
          </Link>
        )}
        {user && !automation && canManageAutomation(user) && (
          <Link
            className="mt-4 block w-fit font-medium text-teal-900 underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
            href="/automation"
          >
            Automation settings
          </Link>
        )}
        {user && !chatbot && canManageChatbot(user) && (
          <Link
            className="mt-4 block w-fit font-medium text-teal-900 underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
            href="/chat-settings"
          >
            Chatbot settings
          </Link>
        )}
        {user && !chatAnalytics && canViewChatAnalytics(user) && (
          <Link
            className="mt-4 block w-fit font-medium text-teal-900 underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
            href="/chat-analytics"
          >
            Chatbot analytics
          </Link>
        )}
        {user && !customers && user.permissions.includes('support.view_customer') && (
          <Link
            className="mt-4 ml-0 block w-fit font-medium text-teal-900 underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
            href="/customers"
          >
            Customers
          </Link>
        )}
        {message && (
          <p className="mt-4 text-sm text-red-800" id="auth-message" role="alert">
            {message}
          </p>
        )}
      </section>
      {user && dashboard ? (
        canViewDashboard(user) ? (
          <SupportDashboard key={user.id} onSessionExpired={handleSessionExpired} />
        ) : (
          <p className="mt-6 text-slate-700" role="alert">
            You do not have dashboard access.
          </p>
        )
      ) : user && chatAnalytics ? (
        canViewChatAnalytics(user) ? (
          <ChatAnalyticsPanel key={user.id} onSessionExpired={handleSessionExpired} />
        ) : (
          <p className="mt-6 text-slate-700" role="alert">
            You do not have chatbot analytics access.
          </p>
        )
      ) : user && chatbot ? (
        canManageChatbot(user) ? (
          <ChatWidgetSettings key={user.id} />
        ) : (
          <p className="mt-6 text-slate-700" role="alert">
            You do not have chatbot settings access.
          </p>
        )
      ) : user && automation ? (
        canManageAutomation(user) ? (
          <AutomationSettingsPanel key={user.id} />
        ) : (
          <p className="mt-6 text-slate-700" role="alert">
            You do not have automation settings access.
          </p>
        )
      ) : user && knowledge ? (
        canViewKnowledge(user) ? (
          <KnowledgeManager
            canUpload={user.permissions.includes('support.add_knowledgedocument')}
            canChange={user.permissions.includes('support.change_knowledgedocument')}
          />
        ) : (
          <p className="mt-6 text-slate-700" role="alert">
            You do not have knowledge-base access.
          </p>
        )
      ) : user && customers ? (
        user.permissions.includes('support.view_customer') ? (
          customerId ? (
            <CustomerProfileView
              key={customerId}
              customerId={customerId}
              canChange={user.permissions.includes('support.change_customer')}
              canViewHistory={user.permissions.includes('support.view_conversation')}
            />
          ) : (
            <CustomersDirectory canCreate={user.permissions.includes('support.add_customer')} />
          )
        ) : (
          <p className="mt-6 text-slate-700" role="alert">
            You do not have customer access.
          </p>
        )
      ) : user && conversationId ? (
        <ConversationDetail
          key={conversationId}
          conversationId={conversationId}
          onSessionExpired={handleSessionExpired}
          permissions={user.permissions}
        />
      ) : user ? (
        <ConversationsInbox onSessionExpired={handleSessionExpired} />
      ) : null}
    </div>
  );
}
