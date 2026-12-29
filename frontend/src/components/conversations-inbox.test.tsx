import { useState } from 'react';
import { readInboxView } from '@/lib/inbox-view';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { ConversationsInbox } from '@/components/conversations-inbox';

const conversation = {
  id: '27a8754e-3156-46c9-b205-21e18fe8a42a',
  subject: 'Order delivery issue',
  status: 'open',
  customer: {
    id: '8725e411-b684-49a2-82bf-c6f8228d5cd2',
    name: 'Example Customer',
    email: 'customer@example.com',
  },
  created_at: '2026-01-01T10:00:00Z',
  updated_at: '2026-01-01T10:00:00Z',
};

function json(data: unknown, status = 200) {
  return new Response(JSON.stringify(data), { status });
}

function page(
  results = [conversation],
  count = results.length,
  next: string | null = null,
  previous: string | null = null,
) {
  return json({ count, next, previous, results });
}

function renderInbox(onSessionExpired = vi.fn()) {
  function TestInbox() {
    const [view, setView] = useState(() => readInboxView(''));
    return (
      <ConversationsInbox onSessionExpired={onSessionExpired} view={view} onViewChange={setView} />
    );
  }
  return {
    ...render(<TestInbox />),
    onSessionExpired,
  };
}

afterEach(() => vi.unstubAllGlobals());

test('shows loading and then renders accessible conversation summaries and pagination', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(page([conversation], 25, '/next', null)));
  renderInbox();

  expect(screen.getByRole('status')).toHaveTextContent('Loading conversations');
  expect(await screen.findByRole('heading', { name: 'Order delivery issue' })).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'Order delivery issue' })).toHaveAttribute(
    'href',
    `/conversations/${conversation.id}`,
  );
  expect(screen.getByText('Example Customer · customer@example.com')).toBeInTheDocument();
  expect(screen.getByText('Showing 1–1 of 25')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Previous page' })).toBeDisabled();
  expect(screen.getByRole('button', { name: 'Next page' })).toBeEnabled();
  expect(screen.getByRole('combobox', { name: 'Filter by status' })).toHaveValue('all');
});

test('navigates pages and resets to page one when the status filter changes', async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(page([conversation], 25, '/next'))
    .mockResolvedValueOnce(
      page(
        [{ ...conversation, id: '27a8754e-3156-46c9-b205-21e18fe8a429' }],
        25,
        null,
        '/previous',
      ),
    )
    .mockResolvedValueOnce(page([{ ...conversation, status: 'open' }], 4));
  vi.stubGlobal('fetch', fetchMock);
  renderInbox();

  await screen.findByRole('heading', { name: 'Order delivery issue' });
  fireEvent.click(screen.getByRole('button', { name: 'Next page' }));
  await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
  expect(await screen.findByText('Showing 21–21 of 25')).toBeInTheDocument();
  expect(screen.getByText('Page 2')).toHaveAttribute('aria-current', 'page');

  fireEvent.change(screen.getByRole('combobox', { name: 'Filter by status' }), {
    target: { value: 'open' },
  });
  expect(await screen.findByText('Showing 1–1 of 4')).toBeInTheDocument();
  expect(fetchMock).toHaveBeenNthCalledWith(
    2,
    'http://localhost:8000/api/conversations/?page=2&page_size=20',
    expect.anything(),
  );
  expect(fetchMock).toHaveBeenNthCalledWith(
    3,
    'http://localhost:8000/api/conversations/?page=1&page_size=20&status=open',
    expect.anything(),
  );
});

test('shows an empty state for all conversations and for the selected status', async () => {
  const fetchMock = vi.fn().mockResolvedValueOnce(page([], 0)).mockResolvedValueOnce(page([], 0));
  vi.stubGlobal('fetch', fetchMock);
  renderInbox();

  expect(await screen.findByRole('status')).toHaveTextContent('No conversations are available yet');
  fireEvent.change(screen.getByRole('combobox', { name: 'Filter by status' }), {
    target: { value: 'closed' },
  });
  expect(await screen.findByRole('status')).toHaveTextContent('No closed conversations found');
});

test('filters by channel and labels email conversations', async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(page())
    .mockResolvedValueOnce(
      json({
        count: 1,
        next: null,
        previous: null,
        results: [{ ...conversation, channel: 'email' }],
      }),
    );
  vi.stubGlobal('fetch', fetchMock);
  renderInbox();
  await screen.findByRole('heading', { name: conversation.subject });
  fireEvent.change(screen.getByRole('combobox', { name: 'Filter by channel' }), {
    target: { value: 'email' },
  });
  expect(await screen.findByText('Open · Email')).toBeInTheDocument();
  expect(fetchMock).toHaveBeenLastCalledWith(
    'http://localhost:8000/api/conversations/?page=1&page_size=20&channel=email',
    expect.anything(),
  );
});

test('retries a network failure without showing raw transport details', async () => {
  const fetchMock = vi
    .fn()
    .mockRejectedValueOnce(new TypeError('private host and port'))
    .mockResolvedValueOnce(page());
  vi.stubGlobal('fetch', fetchMock);
  renderInbox();

  expect(await screen.findByRole('alert')).toHaveTextContent('Could not load conversations');
  expect(screen.getByRole('alert')).not.toHaveTextContent('private host');
  fireEvent.click(screen.getByRole('button', { name: 'Retry loading conversations' }));
  expect(await screen.findByRole('heading', { name: 'Order delivery issue' })).toBeInTheDocument();
});

test('retries a temporary server failure', async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(json({ detail: 'internal server detail' }, 503))
    .mockResolvedValueOnce(page());
  vi.stubGlobal('fetch', fetchMock);
  renderInbox();

  expect(await screen.findByRole('alert')).toHaveTextContent('service is unavailable');
  expect(screen.getByRole('alert')).not.toHaveTextContent('internal server detail');
  fireEvent.click(screen.getByRole('button', { name: 'Retry loading conversations' }));
  expect(await screen.findByRole('heading', { name: 'Order delivery issue' })).toBeInTheDocument();
});

test('treats an empty later page as stale and offers a return to the first page', async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(page([conversation], 21, '/page/2/'))
    .mockResolvedValueOnce(page([], 21, null, '/page/1/'))
    .mockResolvedValueOnce(page([conversation], 21, '/page/2/'));
  vi.stubGlobal('fetch', fetchMock);
  renderInbox();

  await screen.findByRole('heading', { name: 'Order delivery issue' });
  fireEvent.click(screen.getByRole('button', { name: 'Next page' }));
  expect(await screen.findByRole('alert')).toHaveTextContent(
    'This page no longer has conversations',
  );
  fireEvent.click(screen.getByRole('button', { name: 'Return to first page' }));
  expect(await screen.findByText('Showing 1–1 of 21')).toBeInTheDocument();
});

test('recovers from an out-of-range page after the result count changes', async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(page([conversation], 21, '/page/2/'))
    .mockResolvedValueOnce(json({ page: ['Page is out of range.'] }, 400))
    .mockResolvedValueOnce(page([conversation], 20));
  vi.stubGlobal('fetch', fetchMock);
  renderInbox();

  await screen.findByRole('heading', { name: 'Order delivery issue' });
  fireEvent.click(screen.getByRole('button', { name: 'Next page' }));
  await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
  expect(fetchMock).toHaveBeenNthCalledWith(
    2,
    'http://localhost:8000/api/conversations/?page=2&page_size=20',
    expect.anything(),
  );
  expect(await screen.findByRole('alert')).toHaveTextContent('This page is no longer available');
  fireEvent.click(screen.getByRole('button', { name: 'Return to first page' }));
  expect(await screen.findByText('Showing 1–1 of 20')).toBeInTheDocument();
});

test('allows recovery from a malformed response', async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(json({ results: [] }))
    .mockResolvedValueOnce(page());
  vi.stubGlobal('fetch', fetchMock);
  renderInbox();

  expect(await screen.findByRole('alert')).toHaveTextContent('returned invalid data');
  fireEvent.click(screen.getByRole('button', { name: 'Retry loading conversations' }));
  expect(await screen.findByRole('heading', { name: 'Order delivery issue' })).toBeInTheDocument();
});

test('returns to sign-in when a forbidden list request is confirmed as an expired session', async () => {
  const onSessionExpired = vi.fn();
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(json({ detail: 'private permission detail' }, 403))
    .mockResolvedValueOnce(json({ detail: 'anonymous' }, 403));
  vi.stubGlobal('fetch', fetchMock);
  renderInbox(onSessionExpired);

  await waitFor(() => expect(onSessionExpired).toHaveBeenCalledOnce());
  expect(screen.queryByText(/private permission detail|anonymous/)).not.toBeInTheDocument();
});

test('distinguishes a signed-in user without list permission from an expired session', async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(json({ detail: 'forbidden' }, 403))
    .mockResolvedValueOnce(
      json({ id: 4, username: 'agent', role: 'support_agent', permissions: [] }),
    );
  vi.stubGlobal('fetch', fetchMock);
  const { onSessionExpired } = renderInbox();

  expect(await screen.findByRole('alert')).toHaveTextContent(
    'does not have permission to view conversations',
  );
  expect(onSessionExpired).not.toHaveBeenCalled();
  expect(screen.getByRole('button', { name: 'Retry access check' })).toBeInTheDocument();
});

test('offers retry when access cannot be confirmed because the session check is unavailable', async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(json({ detail: 'forbidden' }, 403))
    .mockRejectedValueOnce(new TypeError('private network detail'))
    .mockResolvedValueOnce(page());
  vi.stubGlobal('fetch', fetchMock);
  renderInbox();

  expect(await screen.findByRole('alert')).toHaveTextContent('Could not verify your access');
  expect(screen.getByRole('alert')).not.toHaveTextContent('private network detail');
  fireEvent.click(screen.getByRole('button', { name: 'Retry loading conversations' }));
  expect(await screen.findByRole('heading', { name: 'Order delivery issue' })).toBeInTheDocument();
});

test('does not let a late response from a previous filter replace the current results', async () => {
  let resolveAll: (response: Response) => void = () => undefined;
  const fetchMock = vi
    .fn()
    .mockImplementationOnce(() => new Promise<Response>((resolve) => (resolveAll = resolve)))
    .mockResolvedValueOnce(page([{ ...conversation, subject: 'Open request', status: 'open' }]));
  vi.stubGlobal('fetch', fetchMock);
  renderInbox();

  fireEvent.change(screen.getByRole('combobox', { name: 'Filter by status' }), {
    target: { value: 'open' },
  });
  expect(await screen.findByRole('heading', { name: 'Open request' })).toBeInTheDocument();
  resolveAll(page([{ ...conversation, subject: 'Stale all-status request' }]));
  await waitFor(() =>
    expect(screen.queryByText('Stale all-status request')).not.toBeInTheDocument(),
  );
  expect(screen.getByRole('heading', { name: 'Open request' })).toBeInTheDocument();
});

test('does not expire the session from a stale forbidden response after the filter changes', async () => {
  let resolveSession: (response: Response) => void = () => undefined;
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(json({ detail: 'forbidden' }, 403))
    .mockImplementationOnce(() => new Promise<Response>((resolve) => (resolveSession = resolve)))
    .mockResolvedValueOnce(page([{ ...conversation, status: 'open' }]));
  vi.stubGlobal('fetch', fetchMock);
  const { onSessionExpired } = renderInbox();

  await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
  fireEvent.change(screen.getByRole('combobox', { name: 'Filter by status' }), {
    target: { value: 'open' },
  });
  expect(await screen.findByRole('heading', { name: 'Order delivery issue' })).toBeInTheDocument();
  resolveSession(json({ detail: 'anonymous' }, 403));
  await waitFor(() => expect(onSessionExpired).not.toHaveBeenCalled());
  expect(screen.getByRole('heading', { name: 'Order delivery issue' })).toBeInTheDocument();
});
