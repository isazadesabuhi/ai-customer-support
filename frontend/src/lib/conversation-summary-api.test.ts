import { afterEach, expect, test, vi } from 'vitest';
import {
  requestConversationSummary,
  validateConversationSummary,
} from '@/lib/conversation-summary-api';

const conversationId = '27a8754e-3156-46c9-b205-21e18fe8a42a';
const summary = {
  customer_issue: 'The customer asks about delivery.',
  reported_facts: [],
  unresolved_questions: ['When will delivery arrive?'],
  recent_actions: [],
  generated_at: '2026-01-02T10:00:00Z',
  source_count: 2,
  source_incomplete: false,
};
const current = { status: 'current', conversation_status: 'open', summary, error_code: null };

afterEach(() => vi.unstubAllGlobals());

test('validates summary contents, state and metadata', () => {
  expect(validateConversationSummary(current)).toEqual(current);
  expect(() => validateConversationSummary({ ...current, status: 'stale' })).toThrow();
  expect(() =>
    validateConversationSummary({ ...current, status: 'failed', summary: null }),
  ).toThrow();
  expect(() =>
    validateConversationSummary({ ...current, summary: { ...summary, source_count: 13 } }),
  ).toThrow();
  expect(() =>
    validateConversationSummary({ ...current, summary: { ...summary, reported_facts: [null] } }),
  ).toThrow();
});

test('submits generation with a session and CSRF then reads without a POST', async () => {
  const queued = { ...current, status: 'queued', summary: null };
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(Response.json({ csrfToken: 'test-csrf-token' }))
    .mockResolvedValueOnce(Response.json(queued, { status: 202 }))
    .mockResolvedValueOnce(Response.json(current));
  vi.stubGlobal('fetch', fetchMock);
  const signal = new AbortController().signal;
  expect(await requestConversationSummary(conversationId, signal, true)).toEqual(queued);
  expect(await requestConversationSummary(conversationId, signal)).toEqual(current);
  expect(fetchMock.mock.calls[1][0]).toContain('/conversations/' + conversationId + '/summary/');
  expect(fetchMock.mock.calls[1][1]).toMatchObject({
    method: 'POST',
    body: '{}',
    signal,
    credentials: 'include',
    cache: 'no-store',
    headers: { 'X-CSRFToken': 'test-csrf-token' },
  });
  expect(fetchMock.mock.calls[2][1]).not.toHaveProperty('method');
});
