import { afterEach, expect, test, vi } from 'vitest';
import { AnalysisApiError, submitMessageAnalysis, validateAnalysisJob } from '@/lib/analysis-api';

const conversationId = '27a8754e-3156-46c9-b205-21e18fe8a42a';
const messageId = '37a8754e-3156-46c9-b205-21e18fe8a42a';
const jobId = '47a8754e-3156-46c9-b205-21e18fe8a42a';
const analysis = {
  id: '57a8754e-3156-46c9-b205-21e18fe8a42a',
  message_id: messageId,
  category: 'shipping',
  sentiment: 'neutral',
  urgency: 'normal',
  confidence: null,
};
const job = {
  id: jobId,
  status: 'succeeded',
  created_at: '2026-01-02T10:00:00Z',
  started_at: '2026-01-02T10:00:01Z',
  finished_at: '2026-01-02T10:00:02Z',
  error_code: null,
  analysis,
  draft: null,
};

afterEach(() => vi.unstubAllGlobals());

test('strictly validates job state and message ownership', () => {
  expect(validateAnalysisJob(job, messageId).analysis?.category).toBe('shipping');
  expect(() =>
    validateAnalysisJob({ ...job, analysis: { ...analysis, message_id: jobId } }, messageId),
  ).toThrow(AnalysisApiError);
  expect(() => validateAnalysisJob({ ...job, status: 'unknown' }, messageId)).toThrow(
    AnalysisApiError,
  );
});

test('uses CSRF bootstrap and submits one credentialed empty-object request', async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(new Response(JSON.stringify({ csrfToken: 'csrf-example' })))
    .mockResolvedValueOnce(new Response(JSON.stringify(job), { status: 202 }));
  vi.stubGlobal('fetch', fetchMock);
  const result = await submitMessageAnalysis(conversationId, messageId);
  expect(result.kind).toBe('job');
  expect(fetchMock).toHaveBeenCalledTimes(2);
  expect(fetchMock.mock.calls[1][0]).toBe(
    `http://localhost:8000/api/conversations/${conversationId}/messages/${messageId}/analysis/`,
  );
  expect(fetchMock.mock.calls[1][1]).toMatchObject({
    method: 'POST',
    credentials: 'include',
    cache: 'no-store',
    headers: { 'X-CSRFToken': 'csrf-example' },
    body: '{}',
  });
});

test('treats a repeated analysis as existing data without inventing a job', async () => {
  vi.stubGlobal(
    'fetch',
    vi
      .fn()
      .mockResolvedValueOnce(new Response(JSON.stringify({ csrfToken: 'csrf' })))
      .mockResolvedValueOnce(new Response(JSON.stringify({ analysis, draft: null }))),
  );
  expect(await submitMessageAnalysis(conversationId, messageId)).toEqual({
    kind: 'existing',
    analysis,
    draft: null,
  });
});

test('sends an explicit language and validates optional language metadata', async () => {
  const multilingualJob = {
    ...job,
    analysis: { ...analysis, detected_language: 'en' },
    draft: {
      id: '67a8754e-3156-46c9-b205-21e18fe8a42a',
      text: 'Bonjour !',
      status: 'pending',
      requires_human_review: true,
      language: 'fr',
    },
  };
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(new Response(JSON.stringify({ csrfToken: 'csrf' })))
    .mockResolvedValueOnce(new Response(JSON.stringify(multilingualJob), { status: 202 }));
  vi.stubGlobal('fetch', fetchMock);
  expect(await submitMessageAnalysis(conversationId, messageId, undefined, 'fr')).toEqual({
    kind: 'job',
    job: multilingualJob,
  });
  expect(fetchMock.mock.calls[1][1].body).toBe('{"language":"fr"}');
  expect(() =>
    validateAnalysisJob(
      {
        ...multilingualJob,
        analysis: { ...analysis, detected_language: 'de' },
      },
      messageId,
    ),
  ).toThrow(AnalysisApiError);
  expect(() =>
    validateAnalysisJob(
      {
        ...multilingualJob,
        draft: { ...multilingualJob.draft, language: 'und' },
      },
      messageId,
    ),
  ).toThrow(AnalysisApiError);
});

test('rejects malformed successful payload and sanitizes unavailable errors', async () => {
  vi.stubGlobal(
    'fetch',
    vi
      .fn()
      .mockResolvedValueOnce(new Response(JSON.stringify({ csrfToken: 'csrf' })))
      .mockResolvedValueOnce(new Response('{')),
  );
  await expect(submitMessageAnalysis(conversationId, messageId)).rejects.toMatchObject({
    code: 'invalid_response',
  });
  vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('private server URL')));
  await expect(submitMessageAnalysis(conversationId, messageId)).rejects.toThrow('unavailable');
});
