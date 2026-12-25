import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { AuthPanel } from '@/components/auth-panel';
import { SupportDashboard } from '@/components/support-dashboard';
import { getDashboard } from '@/lib/dashboard-api';

const example = {
  period: { start: '2026-11-25T12:00:00+00:00', end: '2026-12-25T12:00:00+00:00' },
  conversations: { created: 4, open: 1, pending: 2, resolved: 1, closed: 0 },
  analysis: {
    succeeded: 12,
    failed: 3,
    draft_withheld: 1,
    processing_time: { average_seconds: 2.5, samples: 11 },
  },
  drafts: { approved: 5, rejected: 0, review_time: { average_seconds: 140, samples: 5 } },
};

const manager = {
  id: 8,
  username: 'manager',
  role: 'support_manager',
  permissions: [
    'support.view_conversation',
    'support.view_aianalysis',
    'support.view_draftresponse',
  ],
};

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('support dashboard', () => {
  it('loads aggregate counts and sample-aware durations inside the staff workspace', async () => {
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(Response.json(manager))
      .mockResolvedValueOnce(Response.json(example));
    vi.stubGlobal('fetch', fetch);
    await act(async () => {
      render(<AuthPanel dashboard />);
    });
    expect(screen.getByRole('heading', { name: 'Workspace metrics' })).toBeVisible();
    const formattedDuration = new Intl.NumberFormat().format(2.5);
    expect(screen.getByText(`${formattedDuration} s (11 samples)`)).toBeVisible();
    expect(screen.getByText('Draft withheld (of failed)')).toBeVisible();
    expect(fetch).toHaveBeenLastCalledWith(
      expect.stringMatching(/\/support-dashboard\/$/),
      expect.objectContaining({ credentials: 'include', cache: 'no-store' }),
    );
  });

  it('does not request metrics for staff without dashboard access', async () => {
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(Response.json({ ...manager, role: 'support_agent' }));
    vi.stubGlobal('fetch', fetch);
    render(<AuthPanel dashboard />);
    expect(await screen.findByRole('alert')).toHaveTextContent('You do not have dashboard access.');
    expect(fetch).toHaveBeenCalledTimes(1);
  });

  it('retries an unavailable request and keeps unknown timing separate from zero counts', async () => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValueOnce(new Response(null, { status: 503 }))
        .mockResolvedValueOnce(
          Response.json({
            period: example.period,
            conversations: { created: 0, open: 0, pending: 0, resolved: 0, closed: 0 },
            analysis: {
              succeeded: 0,
              failed: 0,
              draft_withheld: 0,
              processing_time: { average_seconds: null, samples: 0 },
            },
            drafts: {
              approved: 0,
              rejected: 0,
              review_time: { average_seconds: null, samples: 0 },
            },
          }),
        ),
    );
    render(<SupportDashboard onSessionExpired={vi.fn()} />);
    expect(await screen.findByRole('alert')).toHaveTextContent('temporarily unavailable');
    fireEvent.click(screen.getByRole('button', { name: 'Retry dashboard' }));
    expect(await screen.findByText('No recorded activity.')).toBeVisible();
    expect(screen.getAllByText('No samples')).toHaveLength(2);
  });

  it.each([true, false])(
    'distinguishes expired sessions from revoked access (%s)',
    async (expired) => {
      vi.stubGlobal(
        'fetch',
        vi
          .fn()
          .mockResolvedValueOnce(new Response(null, { status: 403 }))
          .mockResolvedValueOnce(
            expired ? new Response(null, { status: 403 }) : Response.json(manager),
          ),
      );
      const onSessionExpired = vi.fn();
      render(<SupportDashboard onSessionExpired={onSessionExpired} />);
      if (expired) {
        await waitFor(() => expect(onSessionExpired).toHaveBeenCalledOnce());
      } else {
        expect(await screen.findByRole('alert')).toHaveTextContent(
          'You do not have dashboard access.',
        );
        expect(onSessionExpired).not.toHaveBeenCalled();
      }
    },
  );

  it.each([
    { ...example, conversations: { ...example.conversations, open: -1 } },
    { ...example, period: { ...example.period, start: example.period.end } },
    { ...example, drafts: { ...example.drafts, review_time: { average_seconds: 0, samples: 0 } } },
    { ...example, analysis: { ...example.analysis, draft_withheld: 4 } },
  ])('rejects invalid counts, timestamps, or sample relationships', async (payload) => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(Response.json(payload)));
    await expect(getDashboard(new AbortController().signal)).rejects.toMatchObject({
      code: 'invalid_response',
    });
  });
});
