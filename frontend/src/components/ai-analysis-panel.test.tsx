import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { AiAnalysisPanel } from '@/components/ai-analysis-panel';
import * as analysisApi from '@/lib/analysis-api';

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
  expect(
    await screen.findByText('Previously saved analysis. No new draft is available.'),
  ).toBeInTheDocument();
  expect(screen.getByText('shipping')).toBeInTheDocument();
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
  const button = screen.getByRole('button', { name: 'Analyze customer message 4' });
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

test('polls one known job and renders its successful result', async () => {
  vi.spyOn(analysisApi, 'submitMessageAnalysis').mockResolvedValue({ kind: 'job', job: running });
  vi.spyOn(analysisApi, 'getAnalysisJob').mockResolvedValue({
    ...running,
    status: 'succeeded',
    finished_at: '2026-01-02T10:00:02Z',
    analysis,
    draft: {
      id: '67a8754e-3156-46c9-b205-21e18fe8a42a',
      text: 'private draft text',
      status: 'pending',
      requires_human_review: true,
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
  expect(await screen.findByText('Analysis is processing…')).toBeInTheDocument();
  await waitFor(
    () =>
      expect(
        screen.getByText('Analysis complete. A draft is available for human review.'),
      ).toBeInTheDocument(),
    { timeout: 2500 },
  );
  expect(screen.queryByText('private draft text')).not.toBeInTheDocument();
});
