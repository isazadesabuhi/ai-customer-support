import { afterEach, expect, test, vi } from 'vitest';
import {
  DraftApiError,
  getMessageDrafts,
  reviewDraft,
  updateDraft,
  validateDraft,
} from '@/lib/drafts-api';

const conversationId = '27a8754e-3156-46c9-b205-21e18fe8a42a';
const messageId = '37a8754e-3156-46c9-b205-21e18fe8a42a';
const draft = {
  id: '47a8754e-3156-46c9-b205-21e18fe8a42a',
  message_id: messageId,
  text: 'Draft body',
  status: 'pending',
  requires_human_review: true,
  created_at: '2026-01-02T10:00:00Z',
  updated_at: '2026-01-02T10:00:00.123456Z',
  reviewed_by_id: null,
  reviewed_at: null,
};
const json = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status });
afterEach(() => vi.unstubAllGlobals());

test('validates exact scope, status and revision timestamp', () => {
  expect(validateDraft(draft, messageId).updated_at).toBe(draft.updated_at);
  expect(() => validateDraft({ ...draft, message_id: conversationId }, messageId)).toThrow(
    DraftApiError,
  );
  expect(() => validateDraft({ ...draft, status: 'unknown' }, messageId)).toThrow(DraftApiError);
});

test('loads the scoped draft list and writes with CSRF and exact revision', async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(json({ count: 1, next: null, previous: null, results: [draft] }))
    .mockResolvedValueOnce(json({ csrfToken: 'fresh-csrf' }))
    .mockResolvedValueOnce(json({ ...draft, text: 'Updated' }))
    .mockResolvedValueOnce(json({ csrfToken: 'fresh-csrf-2' }))
    .mockResolvedValueOnce(
      json({
        ...draft,
        status: 'approved',
        requires_human_review: false,
        reviewed_by_id: 9,
        reviewed_at: '2026-01-02T11:00:00Z',
      }),
    );
  vi.stubGlobal('fetch', fetchMock);
  expect((await getMessageDrafts(conversationId, messageId))[0].id).toBe(draft.id);
  const updated = await updateDraft(
    conversationId,
    messageId,
    draft.id,
    'Updated',
    draft.updated_at,
  );
  expect(updated.text).toBe('Updated');
  expect(fetchMock.mock.calls[2][1]).toMatchObject({
    method: 'PATCH',
    credentials: 'include',
    cache: 'no-store',
    headers: { 'X-CSRFToken': 'fresh-csrf' },
    body: JSON.stringify({ text: 'Updated', expected_updated_at: draft.updated_at }),
  });
  const reviewed = await reviewDraft(
    conversationId,
    messageId,
    draft.id,
    'approved',
    draft.updated_at,
  );
  expect(reviewed.status).toBe('approved');
  expect(fetchMock.mock.calls[4][1]).toMatchObject({
    method: 'POST',
    body: JSON.stringify({ decision: 'approved', expected_updated_at: draft.updated_at }),
  });
});

test('maps revision conflicts and rejects mismatched paginated data', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn().mockResolvedValueOnce(
      json({
        count: 1,
        next: null,
        previous: null,
        results: [{ ...draft, message_id: conversationId }],
      }),
    ),
  );
  await expect(getMessageDrafts(conversationId, messageId)).rejects.toMatchObject({
    code: 'invalid_response',
  });
  vi.stubGlobal(
    'fetch',
    vi
      .fn()
      .mockResolvedValueOnce(json({ csrfToken: 'csrf' }))
      .mockResolvedValueOnce(json({}, 409)),
  );
  await expect(
    updateDraft(conversationId, messageId, draft.id, 'Updated', draft.updated_at),
  ).rejects.toMatchObject({ code: 'conflict' });
});
