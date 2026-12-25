import { fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { ChatAnalyticsPanel } from '@/components/support-dashboard';
import { getChatAnalytics } from '@/lib/dashboard-api';

const now = '2026-12-25T12:00:00Z';
const none = { numerator: 0, denominator: 0, percent: null };
function data(days: number) {
  return {
    period: { start: new Date(Date.parse(now) - days * 86400000).toISOString(), end: now, days },
    sessions: 5,
    chats: 4,
    resolved: 2,
    visitor_messages: 10,
    staff_replies: 3,
    takeovers: 1,
    handoff_rate: { numerator: 1, denominator: 4, percent: 25 },
    containment_rate: { numerator: 1, denominator: 2, percent: 50 },
    first_reply_time: { average_seconds: null, samples: 0 },
    automatic: { pending: 1, completed: 0, skipped: 0, fallback_rate: none },
  };
}

afterEach(() => vi.unstubAllGlobals());

test('switches periods and distinguishes unanswered chats and empty denominators', async () => {
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(Response.json(data(30)))
    .mockResolvedValueOnce(Response.json({ ...data(7), sessions: 6 }));
  vi.stubGlobal('fetch', fetcher);
  render(<ChatAnalyticsPanel onSessionExpired={vi.fn()} />);
  expect(await screen.findByText('25% (1 of 4)')).toBeVisible();
  expect(screen.getByText('50% (1 of 2)')).toBeVisible();
  expect(screen.getByText('No eligible records')).toBeVisible();
  expect(screen.getByText('No samples')).toBeVisible();
  fireEvent.change(screen.getByLabelText('Reporting period'), { target: { value: '7' } });
  expect(await screen.findByText('6')).toBeVisible();
  expect(fetcher.mock.calls[1][0]).toMatch(/days=7$/);
});

test('shows CSAT and invitation response rate as separate measures', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn().mockResolvedValue(
      Response.json({
        ...data(30),
        feedback: {
          chat: {
            response_rate: { numerator: 1, denominator: 2, percent: 50 },
            csat: { numerator: 1, denominator: 1, percent: 100 },
          },
          email: { response_rate: none, csat: none },
        },
      }),
    ),
  );
  render(<ChatAnalyticsPanel onSessionExpired={vi.fn()} />);
  expect(await screen.findByRole('heading', { name: 'Chat feedback' })).toBeVisible();
  expect(screen.getByRole('heading', { name: 'Email feedback' })).toBeVisible();
  expect(screen.getByText('100% (1 of 1)')).toBeVisible();
  expect(screen.getAllByText('CSAT (ratings of 4 or 5)')).toHaveLength(2);
});

test('rejects a rate with an inconsistent numerator', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn().mockResolvedValue(
      Response.json({
        ...data(30),
        handoff_rate: { numerator: 5, denominator: 4, percent: 125 },
      }),
    ),
  );
  await expect(getChatAnalytics(30, new AbortController().signal)).rejects.toMatchObject({
    code: 'invalid_response',
  });
});
