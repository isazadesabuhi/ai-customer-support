import { fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { CustomerFeedbackForm } from '@/components/customer-feedback';

afterEach(() => {
  vi.unstubAllGlobals();
  window.history.replaceState(null, '', '/');
});

test('uses a private link to submit a rating and optional comment without cookies', async () => {
  const proof = 'p'.repeat(43);
  window.history.replaceState(null, '', `/feedback/#${proof}`);
  const fetcher = vi.fn().mockResolvedValue(Response.json({ submitted: true }, { status: 201 }));
  vi.stubGlobal('fetch', fetcher);
  render(<CustomerFeedbackForm />);
  const rating = await screen.findByLabelText(/How satisfied/);
  expect(window.location.hash).toBe('');
  expect(fetcher).not.toHaveBeenCalled();
  fireEvent.change(rating, { target: { value: '5' } });
  fireEvent.change(screen.getByLabelText('Comment (optional)'), {
    target: { value: 'Clear answer.' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Send feedback' }));
  expect(await screen.findByText('Thank you for sharing your feedback.')).toBeVisible();
  expect(fetcher).toHaveBeenCalledOnce();
  expect(fetcher.mock.calls[0][0]).toMatch(/\/customer-feedback\/$/);
  expect(fetcher.mock.calls[0][1].credentials).toBe('omit');
  expect(JSON.parse(fetcher.mock.calls[0][1].body)).toEqual({
    proof,
    rating: 5,
    comment: 'Clear answer.',
  });
});
