import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import {
  ConversationApiError,
  getConversations,
  validateConversationPage,
} from '@/lib/conversations-api';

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

beforeEach(() => vi.stubGlobal('fetch', vi.fn()));
afterEach(() => vi.unstubAllGlobals());

test('requests all statuses with cookies, no-store, and the API page size', async () => {
  vi.mocked(fetch).mockResolvedValueOnce(
    json({ count: 1, next: null, previous: null, results: [conversation] }),
  );

  await expect(getConversations('all', 1)).resolves.toMatchObject({ count: 1 });
  expect(fetch).toHaveBeenCalledWith(
    'http://localhost:8000/api/conversations/?page=1&page_size=20',
    expect.objectContaining({ credentials: 'include', cache: 'no-store' }),
  );
  expect(vi.mocked(fetch).mock.calls[0][1]).not.toHaveProperty('method');
  expect(vi.mocked(fetch).mock.calls[0][1]).not.toHaveProperty('body');
});

test.each(['open', 'pending', 'resolved', 'closed'] as const)(
  'encodes the %s status filter and requested page',
  async (status) => {
    vi.mocked(fetch).mockResolvedValueOnce(
      json({
        count: 1,
        next: null,
        previous: '/api/conversations/?page=1',
        results: [conversation],
      }),
    );

    await getConversations(status, 3);
    expect(fetch).toHaveBeenCalledWith(
      `http://localhost:8000/api/conversations/?page=3&page_size=20&status=${status}`,
      expect.anything(),
    );
  },
);

test('rejects malformed pagination and conversation data', () => {
  expect(() => validateConversationPage([])).toThrowError(ConversationApiError);
  expect(() =>
    validateConversationPage({ count: -1, next: null, previous: null, results: [] }),
  ).toThrowError(ConversationApiError);
  expect(() =>
    validateConversationPage({
      count: 1,
      next: null,
      previous: null,
      results: [{ ...conversation, status: 'future' }],
    }),
  ).toThrowError(ConversationApiError);
  expect(() =>
    validateConversationPage({
      count: 1,
      next: null,
      previous: null,
      results: [{ ...conversation, created_at: 'not a date' }],
    }),
  ).toThrowError(ConversationApiError);
});

test('maps network, forbidden, and invalid JSON failures to safe categories', async () => {
  vi.mocked(fetch).mockRejectedValueOnce(new TypeError('private host information'));
  await expect(getConversations('all', 1)).rejects.toMatchObject({
    code: 'unavailable',
    message: expect.not.stringContaining('private host'),
  });

  vi.mocked(fetch).mockResolvedValueOnce(json({ detail: 'private permissions' }, 403));
  await expect(getConversations('all', 1)).rejects.toMatchObject({ code: 'forbidden' });

  vi.mocked(fetch).mockResolvedValueOnce(new Response('{'));
  await expect(getConversations('all', 1)).rejects.toMatchObject({ code: 'invalid_response' });
});

test('identifies an out-of-range page without surfacing server response details', async () => {
  vi.mocked(fetch).mockResolvedValueOnce(
    json({ page: ['Page is out of range.'], private: 'internal detail' }, 400),
  );

  await expect(getConversations('all', 2)).rejects.toMatchObject({
    code: 'stale_page',
    message: 'This page is no longer available. Return to the first page and try again.',
  });
});

test('rejects invalid page numbers before making a request', async () => {
  await expect(getConversations('all', 0)).rejects.toMatchObject({ code: 'request_failed' });
  expect(fetch).not.toHaveBeenCalled();
});
