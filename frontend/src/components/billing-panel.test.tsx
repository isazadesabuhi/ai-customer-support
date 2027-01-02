import { fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { BillingPanel } from './billing-panel';

const state = {
  plan: 'team',
  limit: 10,
  used: 4,
  status: 'active',
  paid_until: '2027-01-01T00:00:00Z',
  cancel_at: null,
  cancel_at_end: false,
  can_checkout: false,
  can_cancel: true,
};
afterEach(() => vi.unstubAllGlobals());
test('confirms the cancellation date and preserves billing state on provider failure', async () => {
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(Response.json(state))
    .mockResolvedValueOnce(Response.json({ csrfToken: 'test' }))
    .mockResolvedValueOnce(Response.json({ detail: 'Stripe is unavailable.' }, { status: 503 }));
  vi.stubGlobal('fetch', fetcher);
  render(<BillingPanel />);
  fireEvent.click(await screen.findByText('Cancel subscription'));
  expect(fetcher).toHaveBeenCalledTimes(1);
  fireEvent.click(screen.getByText('Confirm period-end cancellation'));
  expect(await screen.findByRole('alert')).toHaveTextContent('Stripe is unavailable.');
  expect(screen.getByText('Team')).toBeVisible();
  expect(fetcher.mock.calls[2][1]).toMatchObject({
    method: 'POST',
    credentials: 'include',
    headers: { 'X-CSRFToken': 'test' },
    body: JSON.stringify({ action: 'cancel' }),
  });
});
test('shows pending checkout and reloads the verified plan', async () => {
  vi.stubGlobal(
    'fetch',
    vi
      .fn()
      .mockResolvedValueOnce(
        Response.json({
          ...state,
          plan: 'starter',
          limit: 3,
          status: 'pending',
          paid_until: null,
          can_cancel: false,
          can_checkout: true,
        }),
      )
      .mockResolvedValueOnce(Response.json({ csrfToken: 'test' }))
      .mockResolvedValueOnce(Response.json(state)),
  );
  render(<BillingPanel />);
  expect(await screen.findByText('Resume test checkout')).toBeVisible();
  fireEvent.click(screen.getByText('Refresh billing status'));
  expect(await screen.findByText('Team')).toBeVisible();
});
test('does not expose checkout after access is denied', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({}, { status: 403 })));
  render(<BillingPanel />);
  expect(await screen.findByRole('alert')).toHaveTextContent('workspace manager');
  expect(screen.queryByRole('button')).toBeNull();
});

test.each([401, 403])('clears previously loaded billing after HTTP %i', async (status) => {
  vi.stubGlobal(
    'fetch',
    vi
      .fn()
      .mockResolvedValueOnce(Response.json(state))
      .mockResolvedValueOnce(Response.json({ csrfToken: 'test' }))
      .mockResolvedValueOnce(Response.json({}, { status })),
  );
  render(<BillingPanel />);
  fireEvent.click(await screen.findByRole('button', { name: 'Refresh billing status' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('workspace manager');
  expect(screen.queryByText('Team')).toBeNull();
  expect(screen.queryByRole('button')).toBeNull();
});
