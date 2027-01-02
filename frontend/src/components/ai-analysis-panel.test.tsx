import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { AiAnalysisPanel } from '@/components/ai-analysis-panel';
import * as analysisApi from '@/lib/analysis-api';
import * as authApi from '@/lib/auth-api';

const messageId = '37a8754e-3156-46c9-b205-21e18fe8a42a';
const analysis = {
  id: '57a8754e-3156-46c9-b205-21e18fe8a42a',
  message_id: messageId,
  category: 'shipping' as const,
  sentiment: 'neutral' as const,
  urgency: 'normal' as const,
  confidence: null,
};
const running = {
  id: '47a8754e-3156-46c9-b205-21e18fe8a42a',
  status: 'running' as const,
  created_at: '2026-01-02T10:00:00Z',
  started_at: null,
  finished_at: null,
  error_code: null,
  analysis: null,
  draft: null,
};

afterEach(() => vi.restoreAllMocks());

test('polls an automatic job without submitting a new analysis', async () => {
  const submit = vi.spyOn(analysisApi, 'submitMessageAnalysis');
  const get = vi.spyOn(analysisApi, 'getAnalysisJob').mockResolvedValue({
    ...running,
    status: 'succeeded',
    analysis,
    finished_at: running.created_at,
  });
  render(
    <AiAnalysisPanel
      conversationId="27a8754e-3156-46c9-b205-21e18fe8a42a"
      messageId={messageId}
      automatic={{ job_id: running.id }}
      onSessionExpired={vi.fn()}
    />,
  );
  expect(await screen.findByText(/Analysis complete/, {}, { timeout: 3500 })).toBeInTheDocument();
  expect(get).toHaveBeenCalledWith(
    '27a8754e-3156-46c9-b205-21e18fe8a42a',
    messageId,
    running.id,
    expect.any(AbortSignal),
  );
  expect(submit).not.toHaveBeenCalled();
});

test('explains an automatic quota rejection and allows a manual attempt', () => {
  render(
    <AiAnalysisPanel
      conversationId="27a8754e-3156-46c9-b205-21e18fe8a42a"
      messageId={messageId}
      automatic={{ reason: 'quota' }}
      onSessionExpired={vi.fn()}
    />,
  );
  expect(screen.getByText(/reached its quota/)).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Analyze message' })).toBeEnabled();
});

test('submits once and renders validated result labels without draft text', async () => {
  const submit = vi
    .spyOn(analysisApi, 'submitMessageAnalysis')
    .mockResolvedValue({ kind: 'existing', analysis, draft: null });
  render(
    <AiAnalysisPanel
      conversationId="27a8754e-3156-46c9-b205-21e18fe8a42a"
      messageId={messageId}
      onSessionExpired={vi.fn()}
    />,
  );
  fireEvent.click(screen.getByRole('button', { name: 'Analyze message' }));
  expect(screen.getByRole('heading', { name: 'AI analysis' })).toHaveFocus();
  expect(await screen.findByText('Previously saved analysis.')).toBeInTheDocument();
  expect(screen.getByText('shipping')).toBeInTheDocument();
  expect(screen.getByText('Not recorded')).toBeInTheDocument();
  expect(submit).toHaveBeenCalledOnce();
});

test('gives repeated analysis controls message-specific names and visible keyboard focus', () => {
  render(
    <AiAnalysisPanel
      conversationId="27a8754e-3156-46c9-b205-21e18fe8a42a"
      messageId={messageId}
      messageOrdinal={4}
      onSessionExpired={vi.fn()}
    />,
  );
  const button = screen.getByRole('button', { name: 'Analyze message for customer message 4' });
  const select = screen.getByRole('combobox', { name: 'Reply language' });
  expect(select).toHaveValue('');
  select.focus();
  expect(select).toHaveFocus();
  expect(select.className).toContain('focus-visible:outline');
  button.focus();
  expect(button).toHaveFocus();
  expect(button.className).toContain('focus-visible:outline');
  expect(
    screen.getByRole('region', { name: 'AI analysis for customer message 4' }),
  ).toBeInTheDocument();
});

test('does not expose safety candidate text for withheld result', async () => {
  const submit = vi.spyOn(analysisApi, 'submitMessageAnalysis').mockResolvedValue({
    kind: 'job',
    job: {
      ...running,
      status: 'failed',
      error_code: 'draft_withheld',
      finished_at: '2026-01-02T10:00:02Z',
    },
  });
  render(
    <AiAnalysisPanel
      conversationId="27a8754e-3156-46c9-b205-21e18fe8a42a"
      messageId={messageId}
      onSessionExpired={vi.fn()}
    />,
  );
  fireEvent.click(screen.getByRole('button', { name: 'Analyze message' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('draft was withheld');
  expect(screen.queryByText(/candidate|password|internal finding/i)).not.toBeInTheDocument();
  expect(submit).toHaveBeenCalledOnce();
});

test('submits the selected reply language and displays both languages after polling', async () => {
  const submit = vi
    .spyOn(analysisApi, 'submitMessageAnalysis')
    .mockResolvedValue({ kind: 'job', job: running });
  vi.spyOn(analysisApi, 'getAnalysisJob').mockResolvedValue({
    ...running,
    status: 'succeeded',
    finished_at: '2026-01-02T10:00:02Z',
    analysis: { ...analysis, detected_language: 'und' },
    draft: {
      id: '67a8754e-3156-46c9-b205-21e18fe8a42a',
      text: 'private draft text',
      status: 'pending',
      requires_human_review: true,
      language: 'fr',
    },
  });
  render(
    <AiAnalysisPanel
      conversationId="27a8754e-3156-46c9-b205-21e18fe8a42a"
      messageId={messageId}
      onSessionExpired={vi.fn()}
    />,
  );
  fireEvent.change(screen.getByRole('combobox', { name: 'Reply language' }), {
    target: { value: 'fr' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Analyze message' }));
  expect(submit).toHaveBeenCalledWith(
    '27a8754e-3156-46c9-b205-21e18fe8a42a',
    messageId,
    expect.any(AbortSignal),
    'fr',
  );
  expect(await screen.findByText('Analysis is processing…')).toBeInTheDocument();
  await waitFor(
    () => expect(screen.getByText('Analysis complete. A draft was generated.')).toBeInTheDocument(),
    { timeout: 2500 },
  );
  expect(screen.getByText('Unknown')).toBeInTheDocument();
  expect(screen.getByText('French')).toBeInTheDocument();
  expect(screen.queryByText('private draft text')).not.toBeInTheDocument();
});

test('ignores a submission that resolves after its message route changes', async () => {
  let resolveSubmission: (
    value: Awaited<ReturnType<typeof analysisApi.submitMessageAnalysis>>,
  ) => void = () => undefined;
  const submit = vi.spyOn(analysisApi, 'submitMessageAnalysis').mockImplementation(
    () =>
      new Promise((resolve) => {
        resolveSubmission = resolve;
      }),
  );
  const onAnalysisReady = vi.fn();
  const { rerender } = render(
    <AiAnalysisPanel
      key={`27a8754e-3156-46c9-b205-21e18fe8a42a:${messageId}`}
      conversationId="27a8754e-3156-46c9-b205-21e18fe8a42a"
      messageId={messageId}
      onSessionExpired={vi.fn()}
      onAnalysisReady={onAnalysisReady}
    />,
  );
  fireEvent.click(screen.getByRole('button', { name: 'Analyze message' }));
  await waitFor(() => expect(submit).toHaveBeenCalledOnce());
  const signal = submit.mock.calls[0][2];
  rerender(
    <AiAnalysisPanel
      key={`87a8754e-3156-46c9-b205-21e18fe8a42a:${messageId}`}
      conversationId="87a8754e-3156-46c9-b205-21e18fe8a42a"
      messageId={messageId}
      onSessionExpired={vi.fn()}
      onAnalysisReady={onAnalysisReady}
    />,
  );
  expect(signal?.aborted).toBe(true);
  resolveSubmission({ kind: 'existing', analysis, draft: null });
  expect(await screen.findByRole('button', { name: 'Analyze message' })).toBeInTheDocument();
  expect(onAnalysisReady).not.toHaveBeenCalled();
  expect(screen.queryByText('Previously saved analysis.')).toBeNull();
});

test('does not report session expiration after unmount during permission reconciliation', async () => {
  let rejectCurrentUser: (error: Error) => void = () => undefined;
  vi.spyOn(analysisApi, 'submitMessageAnalysis').mockRejectedValue(
    new analysisApi.AnalysisApiError('forbidden', 'forbidden'),
  );
  vi.spyOn(authApi, 'getCurrentUser').mockImplementation(
    () =>
      new Promise((_, reject) => {
        rejectCurrentUser = reject;
      }),
  );
  const onSessionExpired = vi.fn();
  const view = render(
    <AiAnalysisPanel
      conversationId="27a8754e-3156-46c9-b205-21e18fe8a42a"
      messageId={messageId}
      onSessionExpired={onSessionExpired}
    />,
  );
  fireEvent.click(screen.getByRole('button', { name: 'Analyze message' }));
  await waitFor(() => expect(authApi.getCurrentUser).toHaveBeenCalledOnce());
  view.unmount();
  rejectCurrentUser(new authApi.AuthenticationError('expired', 'unauthenticated'));
  await waitFor(() => expect(onSessionExpired).not.toHaveBeenCalled());
});

test('opens the latest manual analysis without submitting again', async () => {
  const submit = vi.spyOn(analysisApi, 'submitMessageAnalysis');
  const get = vi.spyOn(analysisApi, 'getAnalysisJob').mockResolvedValue({
    ...running,
    status: 'succeeded',
    analysis,
    finished_at: running.created_at,
  });
  render(
    <AiAnalysisPanel
      conversationId="27a8754e-3156-46c9-b205-21e18fe8a42a"
      messageId={messageId}
      savedJobId={running.id}
      onSessionExpired={vi.fn()}
    />,
  );
  expect(await screen.findByText('shipping')).toBeVisible();
  expect(screen.queryByRole('button', { name: 'Analyze message' })).toBeNull();
  expect(get).toHaveBeenCalledOnce();
  expect(submit).not.toHaveBeenCalled();
});
