'use client';
import { Avatar, Brand, Icon } from '@/components/identity';

import { FormEvent, useCallback, useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { inboxQuery, readInboxView, type InboxView } from '@/lib/inbox-view';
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
  inboxView?: InboxView;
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
  inboxView = readInboxView(''),
  dashboard = false,
  customers = false,
  customerId,
  knowledge = false,
  automation = false,
  chatbot = false,
  chatAnalytics = false,
}: AuthPanelProps) {
  const [menuOpen, setMenuOpen] = useState(false);
  const [user, setUser] = useState<CurrentUser | null>(null);
  const inboxHref = '/' + inboxQuery(inboxView);
  const [checkingSession, setCheckingSession] = useState(true);
  const [sessionUnavailable, setSessionUnavailable] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const heading = useRef<HTMLHeadingElement>(null);
  const restoreHeadingFocus = useRef(false);
  const attachHeading = useCallback((element: HTMLHeadingElement | null) => {
    if (!element) restoreHeadingFocus.current = document.activeElement === heading.current;
    heading.current = element;
    if (element && restoreHeadingFocus.current) {
      element.focus();
      restoreHeadingFocus.current = false;
    }
  }, []);

  const handleSessionExpired = useCallback(() => {
    heading.current?.focus();
    setMenuOpen(false);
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
        setMenuOpen(false);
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
          setMenuOpen(false);
          setUser(null);
          setSessionUnavailable(false);
        } else {
          setMenuOpen(false);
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
      setMenuOpen(false);
      setUser(null);
      setSessionUnavailable(false);
    } catch (error) {
      if (error instanceof AuthenticationError && error.code === 'unauthenticated') {
        setMenuOpen(false);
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
            setMenuOpen(false);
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

  const pages = [
    { group: 'Workspace', name: 'Inbox', icon: 'inbox', href: '/', visible: true, active: false },
    {
      group: 'Workspace',
      name: 'Customers',
      icon: 'people',
      href: '/customers',
      visible: user?.permissions.includes('support.view_customer'),
      active: customers,
    },
    {
      group: 'Workspace',
      name: 'Knowledge base',
      icon: 'book',
      href: '/knowledge',
      visible: user && canViewKnowledge(user),
      active: knowledge,
    },
    {
      group: 'Reports',
      name: 'Support dashboard',
      icon: 'metrics',
      href: '/dashboard',
      visible: user && canViewDashboard(user),
      active: dashboard,
    },
    {
      group: 'Reports',
      name: 'Chatbot analytics',
      icon: 'chart',
      href: '/chat-analytics',
      visible: user && canViewChatAnalytics(user),
      active: chatAnalytics,
    },
    {
      group: 'Settings',
      name: 'Automation settings',
      icon: 'auto',
      href: '/automation',
      visible: user && canManageAutomation(user),
      active: automation,
    },
    {
      group: 'Settings',
      name: 'Chatbot settings',
      icon: 'chat',
      href: '/chat-settings',
      visible: user && canManageChatbot(user),
      active: chatbot,
    },
  ] as const;
  const current = pages.find((page) => page.active) ?? pages[0];
  const title = customerId
    ? 'Customer profile'
    : conversationId
      ? 'Conversation detail'
      : current.name;
  const alert = message && (
    <p className="mt-4 text-sm text-red-800" id="auth-message" role="alert">
      {message}
    </p>
  );
  return (
    <>
      {!user ? (
        <div className="entry">
          <section className="welcome">
            <Brand />
            <h1 ref={attachHeading} tabIndex={-1}>
              Customer support workspace
            </h1>
            <p>Sign in to review conversations and AI drafts.</p>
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
            {alert}
            <Link className="demo-link" href="/onboarding">
              Accept an invitation
            </Link>
            <Link className="demo-link" href="/demo">
              <Icon name="demo" />
              Open the simulated demo
            </Link>
          </section>
        </div>
      ) : (
        <div className="desk">
          <a className="skip-link" href="#workspace-heading">
            Skip to workspace content
          </a>
          <aside className="rail">
            <div className="rail-top">
              <Brand />
              <button
                className="menu-toggle"
                type="button"
                aria-expanded={menuOpen}
                aria-controls="rail-menu"
                onClick={() => setMenuOpen(!menuOpen)}
              >
                <Icon name="menu" />
                Menu
              </button>
            </div>
            <div id="rail-menu" data-open={menuOpen}>
              <nav aria-label="Workspace navigation">
                {['Workspace', 'Reports', 'Settings'].map((group) => {
                  const items = pages.filter((page) => page.group === group && page.visible);
                  return (
                    items.length > 0 && (
                      <div key={group}>
                        <p className="eyebrow">{group}</p>
                        {items.map((page) => (
                          <Link
                            key={page.href}
                            href={page.href === '/' ? inboxHref : page.href}
                            aria-current={
                              page === current
                                ? customerId || conversationId
                                  ? 'location'
                                  : 'page'
                                : undefined
                            }
                            onClick={() => setMenuOpen(false)}
                          >
                            <Icon name={page.icon} />
                            {page.name}
                          </Link>
                        ))}
                      </div>
                    )
                  );
                })}
              </nav>
              <div className="account">
                {(user.role === 'support_manager' || user.role === 'superuser') && (
                  <>
                    <Link className="demo-link" href="/billing">
                      Workspace billing
                    </Link>
                    <Link className="demo-link" href="/onboarding/team">
                      Invite team members
                    </Link>
                  </>
                )}
                <Link className="demo-link" href="/demo">
                  <Icon name="demo" />
                  Open the simulated demo
                </Link>
                <div className="identity">
                  <Avatar name={user.username} />
                  <div>
                    <p>
                      Signed in as <strong>{user.username}</strong>
                    </p>
                    <p className="capitalize">{user.role.replaceAll('_', ' ')}</p>
                  </div>
                </div>
                <button className="sign-out" disabled={busy} onClick={handleSignOut} type="button">
                  <Icon name="exit" />
                  {busy
                    ? 'Signing out…'
                    : message.toLowerCase().includes('retry sign out')
                      ? 'Retry sign out'
                      : 'Sign out'}
                </button>
              </div>
            </div>
          </aside>
          <div className="workspace">
            <div className="breadcrumb">
              <Icon name={current.icon} />
              {current.group} <span>/</span> <b>{title}</b>
            </div>
            <div className="canvas">
              <h1 className="page-title" id="workspace-heading" ref={attachHeading} tabIndex={-1}>
                {title}
              </h1>
              {customerId && (
                <Link className="back" href="/customers">
                  Return to customers
                </Link>
              )}
              {alert}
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
                    <CustomersDirectory
                      canCreate={user.permissions.includes('support.add_customer')}
                    />
                  )
                ) : (
                  <p className="mt-6 text-slate-700" role="alert">
                    You do not have customer access.
                  </p>
                )
              ) : user && conversationId ? (
                <ConversationDetail
                  key={conversationId}
                  inboxHref={inboxHref}
                  conversationId={conversationId}
                  onSessionExpired={handleSessionExpired}
                  permissions={user.permissions}
                />
              ) : user ? (
                <ConversationsInbox
                  onSessionExpired={handleSessionExpired}
                  view={inboxView}
                  onViewChange={(next) =>
                    window.history.replaceState(null, '', '/' + inboxQuery(next))
                  }
                />
              ) : null}
            </div>
          </div>
        </div>
      )}
    </>
  );
}
