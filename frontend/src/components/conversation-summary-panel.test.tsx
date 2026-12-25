import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { ConversationSummaryPanel } from '@/components/conversation-summary-panel';
import * as summaryApi from '@/lib/conversation-summary-api';

const props = {
  conversationId: '27a8754e-3156-46c9-b205-21e18fe8a42a',
  canGenerate: true,
  onSessionExpired: vi.fn(),
};
const missing = {
  status: 'missing',
  conversation_status: 'open',
  summary: null,
  error_code: null,
} as const;
const current = {
  ...missing,
  status: 'current' as const,
  summary: {
    customer_issue: 'The customer asks about delivery.',
    reported_facts: ['The customer reports a late delivery.'],
    unresolved_questions: [],
    recent_actions: ['The agent reported checking the order.'],
    generated_at: '2026-01-02T10:00:00Z',
    source_count: 2,
    source_incomplete: true,
  },
};

afterEach(() => {
  vi.restoreAllMocks();
  vi.useRealTimers();
});

test('queues, polls, and refreshes a summary when the source becomes stale', async () => {
  vi.useFakeTimers();
  const request = vi
    .spyOn(summaryApi, 'requestConversationSummary')
    .mockResolvedValueOnce(missing)
    .mockResolvedValueOnce({ ...missing, status: 'queued' })
    .mockResolvedValueOnce(current)
    .mockResolvedValueOnce({ ...missing, status: 'stale' })
    .mockResolvedValueOnce({ ...missing, status: 'queued' });
  render(<ConversationSummaryPanel {...props} />);
  await act(async () => {});

  const generate = screen.getByRole('button', { name: 'Generate summary' });
  generate.focus();
  expect(generate).toHaveFocus();
  expect(generate.className).toContain('focus-visible:outline');
  fireEvent.click(generate);
  await act(async () => {});
  expect(screen.getByRole('status')).toHaveTextContent('Generating summary');
  expect(request).toHaveBeenNthCalledWith(2, props.conversationId, expect.any(AbortSignal), true);

  await act(async () => vi.advanceTimersByTimeAsync(1500));
  expect(screen.getByText('The customer asks about delivery.')).toBeInTheDocument();
  expect(screen.getByText('The agent reported checking the order.')).toBeInTheDocument();
  expect(screen.getByText(/Based on 2 messages/)).toBeInTheDocument();
  await act(async () => vi.advanceTimersByTimeAsync(15000));
  expect(screen.queryByText('The customer asks about delivery.')).not.toBeInTheDocument();
  expect(screen.getByRole('status')).toHaveTextContent('Messages changed');
  fireEvent.click(screen.getByRole('button', { name: 'Refresh summary' }));
  await act(async () => {});
  expect(request).toHaveBeenNthCalledWith(5, props.conversationId, expect.any(AbortSignal), true);
});

test('shows summaries but hides generation controls for read-only staff', async () => {
  const request = vi.spyOn(summaryApi, 'requestConversationSummary').mockResolvedValue(missing);
  render(<ConversationSummaryPanel {...props} canGenerate={false} />);
  expect(await screen.findByText('No summary has been generated.')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Generate summary' })).not.toBeInTheDocument();
  expect(request).toHaveBeenCalledOnce();
});
