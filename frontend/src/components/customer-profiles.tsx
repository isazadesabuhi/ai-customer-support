'use client';
import { Avatar } from '@/components/identity';

import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { FormEvent, useEffect, useState } from 'react';
import {
  CustomerApiError,
  CustomerContact,
  CustomerProfile,
  getCustomer,
  listCustomerConversations,
  listCustomers,
  saveCustomer,
} from '@/lib/customer-api';

const buttonStyle =
  'min-h-11 rounded-md border border-teal-800 px-3 py-2 text-sm font-medium text-teal-900 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 disabled:opacity-50';
const fieldStyle = 'min-h-11 rounded-md border border-slate-400 px-3 py-2';
const linkStyle =
  'text-teal-900 underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700';

function errorText(cause: unknown) {
  return cause instanceof CustomerApiError
    ? cause.message
    : 'The customer service is temporarily unavailable.';
}

function CustomerForm({
  existing,
  onSaved,
  onReload,
}: {
  existing?: CustomerProfile;
  onSaved: (profile: CustomerProfile) => void;
  onReload?: () => void;
}) {
  const [contact, setContact] = useState<CustomerContact>(() => ({
    name: existing?.name ?? '',
    email: existing?.email ?? '',
  }));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [stale, setStale] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || stale) return;
    setBusy(true);
    setError('');
    try {
      onSaved(await saveCustomer(contact, existing));
    } catch (cause) {
      setError(errorText(cause));
      setStale(cause instanceof CustomerApiError && cause.code === 'stale_profile');
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="mt-3 grid max-w-lg gap-3">
      <label className="grid gap-1 text-sm font-medium">
        Name
        <input
          required
          maxLength={200}
          value={contact.name}
          disabled={busy}
          className={fieldStyle}
          onChange={(event) => setContact({ ...contact, name: event.target.value })}
        />
      </label>
      <label className="grid gap-1 text-sm font-medium">
        Email
        <input
          type="email"
          required
          maxLength={254}
          value={contact.email}
          disabled={busy}
          className={fieldStyle}
          onChange={(event) => setContact({ ...contact, email: event.target.value })}
        />
      </label>
      {error && (
        <p role="alert" className="text-sm text-rose-900">
          {error}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        <button type="submit" className={buttonStyle} disabled={busy || stale}>
          {busy ? 'Saving…' : existing ? 'Save profile' : 'Create customer'}
        </button>
        {stale && onReload && (
          <button type="button" className={buttonStyle} onClick={onReload}>
            Reload profile
          </button>
        )}
      </div>
    </form>
  );
}

function PageControls({
  page,
  previous,
  next,
  setPage,
}: {
  page: number;
  previous: string | null;
  next: string | null;
  setPage: (page: number) => void;
}) {
  if (!next && !previous) return null;
  return (
    <nav aria-label="Pagination" className="mt-3 flex gap-2">
      <button className={buttonStyle} disabled={!previous} onClick={() => setPage(page - 1)}>
        Previous page
      </button>
      <button className={buttonStyle} disabled={!next} onClick={() => setPage(page + 1)}>
        Next page
      </button>
    </nav>
  );
}

export function CustomersDirectory({ canCreate }: { canCreate: boolean }) {
  const router = useRouter();
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState({ query: '', page: 1 });
  const [directory, setDirectory] = useState<Awaited<ReturnType<typeof listCustomers>> | null>(
    null,
  );
  const [error, setError] = useState('');
  useEffect(() => {
    const controller = new AbortController();
    listCustomers(filter.query, filter.page, controller.signal).then(
      (result) => {
        if (!controller.signal.aborted) setDirectory(result);
      },
      (cause) => {
        if (!controller.signal.aborted) setError(errorText(cause));
      },
    );
    return () => controller.abort();
  }, [filter]);

  function load(query: string, page: number) {
    setDirectory(null);
    setError('');
    setFilter({ query, page });
  }

  return (
    <div className="directory">
      <section aria-label="Search customers" className="rounded-xl bg-white p-5 shadow-sm">
        <form
          className="flex flex-wrap items-end gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            load(search.trim(), 1);
          }}
        >
          <label className="grid gap-1 text-sm font-medium">
            Name or email
            <input
              maxLength={254}
              className={fieldStyle}
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </label>
          <button type="submit" className={buttonStyle}>
            Search customers
          </button>
        </form>
        {error && (
          <p role="alert" className="mt-3 text-sm text-rose-900">
            {error}
          </p>
        )}
        {!directory && !error && (
          <p role="status" className="mt-3 text-sm">
            Loading customers…
          </p>
        )}
        {directory && (
          <>
            {directory.results.length === 0 ? (
              <p className="mt-3 text-sm">No matching customers.</p>
            ) : (
              <ul className="mt-3 divide-y divide-slate-200">
                {directory.results.map((customer) => (
                  <li key={customer.id} className="contact">
                    <Avatar name={customer.name} />
                    <div>
                      <Link href={`/customers/${customer.id}`} className={linkStyle}>
                        {customer.name}
                      </Link>
                      <p className="text-sm text-slate-600">{customer.email}</p>
                    </div>
                  </li>
                ))}
              </ul>
            )}
            <PageControls
              page={filter.page}
              next={directory.next}
              previous={directory.previous}
              setPage={(page) => load(filter.query, page)}
            />
          </>
        )}
      </section>
      {canCreate && (
        <section className="rounded-xl bg-white p-5 shadow-sm">
          <h2 className="text-lg font-semibold">New customer</h2>
          <CustomerForm onSaved={(customer) => router.push(`/customers/${customer.id}`)} />
        </section>
      )}
    </div>
  );
}

function CustomerHistory({ customerId }: { customerId: string }) {
  const [page, setPage] = useState(1);
  const [history, setHistory] = useState<Awaited<
    ReturnType<typeof listCustomerConversations>
  > | null>(null);
  const [error, setError] = useState('');
  useEffect(() => {
    const controller = new AbortController();
    listCustomerConversations(customerId, page, controller.signal).then(
      (value) => {
        if (!controller.signal.aborted) setHistory(value);
      },
      (cause) => {
        if (!controller.signal.aborted) setError(errorText(cause));
      },
    );
    return () => controller.abort();
  }, [customerId, page]);

  return (
    <section className="mt-6 rounded-xl bg-white p-5 shadow-sm">
      <h2 className="text-lg font-semibold">Conversation history</h2>
      {error && <p role="alert">{error}</p>}
      {!history && !error && <p role="status">Loading conversation history…</p>}
      {history && (
        <>
          {history.results.length === 0 ? (
            <p>No conversations yet.</p>
          ) : (
            <ul className="mt-2 divide-y divide-slate-200">
              {history.results.map((conversation) => (
                <li key={conversation.id} className="record">
                  <Link href={`/conversations/${conversation.id}`} className={linkStyle}>
                    {conversation.subject}
                  </Link>
                  <p className="ticket-state capitalize" data-status={conversation.status}>
                    {conversation.status}
                  </p>
                </li>
              ))}
            </ul>
          )}
          <PageControls
            page={page}
            next={history.next}
            previous={history.previous}
            setPage={(nextPage) => {
              setHistory(null);
              setError('');
              setPage(nextPage);
            }}
          />
        </>
      )}
    </section>
  );
}

export function CustomerProfileView({
  customerId,
  canChange,
  canViewHistory,
}: {
  customerId: string;
  canChange: boolean;
  canViewHistory: boolean;
}) {
  const [profile, setProfile] = useState<CustomerProfile | null>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [reload, setReload] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    getCustomer(customerId, controller.signal).then(
      (value) => {
        if (!controller.signal.aborted) setProfile(value);
      },
      (cause) => {
        if (!controller.signal.aborted) setError(errorText(cause));
      },
    );
    return () => controller.abort();
  }, [customerId, reload]);

  if (error)
    return (
      <p role="alert" className="mt-4 text-rose-900">
        {error}
      </p>
    );
  if (!profile)
    return (
      <p role="status" className="mt-4">
        Loading customer profile…
      </p>
    );
  return (
    <div className="profile">
      <section className="mt-6 rounded-xl bg-white p-5 shadow-sm">
        <Avatar name={profile.name} />
        <h2 className="break-words text-xl font-semibold">{profile.name}</h2>
        <p className="break-words text-sm text-slate-600">{profile.email}</p>
        <p className="mt-2 text-sm">
          {profile.account_reference
            ? `Workspace account reference ${profile.account_reference.id} (${profile.account_reference.is_active ? 'active' : 'inactive'})`
            : 'No linked workspace account.'}
        </p>
        {notice && (
          <p role="status" className="mt-2 text-sm">
            {notice}
          </p>
        )}
        {canChange && (
          <CustomerForm
            key={profile.updated_at}
            existing={profile}
            onSaved={(value) => {
              setProfile(value);
              setNotice('Profile saved.');
            }}
            onReload={() => {
              setProfile(null);
              setNotice('');
              setReload((value) => value + 1);
            }}
          />
        )}
      </section>
      {canViewHistory && <CustomerHistory customerId={customerId} />}
    </div>
  );
}
