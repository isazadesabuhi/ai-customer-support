import { fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { AuthPanel } from '@/components/auth-panel';

const user = {
  id: 7,
  username: 'support-agent',
  role: 'support_agent',
  permissions: ['support.view_conversation'],
};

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

afterEach(() => vi.unstubAllGlobals());

test('loads the inbox after the existing session check confirms a support user', async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(json(user))
    .mockResolvedValueOnce(json({ count: 1, next: null, previous: null, results: [conversation] }));
  vi.stubGlobal('fetch', fetchMock);
  render(<AuthPanel />);

  expect(await screen.findByText('Signed in as')).toBeInTheDocument();
  expect(await screen.findByRole('heading', { name: 'Order delivery issue' })).toBeInTheDocument();
  expect(fetchMock).toHaveBeenNthCalledWith(
    2,
    'http://localhost:8000/api/conversations/?page=1&page_size=20',
    expect.objectContaining({ credentials: 'include', cache: 'no-store' }),
  );
});

test('returns an authenticated workspace to sign-in when the list and session check both deny access', async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(json(user))
    .mockResolvedValueOnce(json({ detail: 'private permission detail' }, 403))
    .mockResolvedValueOnce(json({ detail: 'anonymous' }, 403));
  vi.stubGlobal('fetch', fetchMock);
  render(<AuthPanel />);

  expect(await screen.findByRole('button', { name: 'Sign in' })).toBeInTheDocument();
  expect(screen.getByRole('alert')).toHaveTextContent('Your session expired. Sign in again.');
  expect(
    screen.getByRole('heading', { name: 'Customer support workspace', level: 1 }),
  ).toHaveFocus();
  expect(screen.queryByText(/private permission detail|anonymous/)).not.toBeInTheDocument();
});

test('keeps direct conversation routes behind the existing session check', async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(json(user))
    .mockResolvedValueOnce(json(conversation))
    .mockResolvedValueOnce(json({ count: 0, next: null, previous: null, results: [] }));
  vi.stubGlobal('fetch', fetchMock);
  render(<AuthPanel conversationId={conversation.id} />);

  expect(await screen.findByRole('heading', { name: 'Order delivery issue' })).toBeInTheDocument();
  expect(fetchMock).toHaveBeenNthCalledWith(
    1,
    'http://localhost:8000/api/auth/me/',
    expect.objectContaining({ credentials: 'include', cache: 'no-store' }),
  );
  expect(fetchMock).toHaveBeenNthCalledWith(
    2,
    `http://localhost:8000/api/conversations/${conversation.id}/`,
    expect.objectContaining({ credentials: 'include', cache: 'no-store' }),
  );
});

test('keeps the active inbox accessible while restricting manager navigation', async () => {
  vi.stubGlobal(
    'fetch',
    vi
      .fn()
      .mockResolvedValueOnce(json(user))
      .mockResolvedValueOnce(json({ count: 0, next: null, previous: null, results: [] })),
  );
  render(<AuthPanel />);
  const toggle = await screen.findByRole('button', { name: 'Menu' });
  expect(toggle).toHaveAttribute('aria-expanded', 'false');
  fireEvent.click(toggle);
  expect(toggle).toHaveAttribute('aria-expanded', 'true');
  expect(screen.getByRole('link', { name: 'Inbox' })).toHaveAttribute('aria-current', 'page');
  expect(screen.queryByRole('link', { name: 'Automation settings' })).not.toBeInTheDocument();
  expect(screen.queryByRole('link', { name: 'Customers' })).not.toBeInTheDocument();
  fireEvent.click(toggle);
  expect(toggle).toHaveAttribute('aria-expanded', 'false');
});
