import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { OnboardingForm } from './onboarding-form';

afterEach(() => vi.unstubAllGlobals());

test('redeems a code with CSRF and directs the new account to sign in', async () => {
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(Response.json({ csrfToken: 'test-token' }))
    .mockResolvedValueOnce(new Response(null, { status: 201 }));
  vi.stubGlobal('fetch', fetcher);
  render(<OnboardingForm />);
  const code = screen.getByLabelText('Invitation code');
  expect(code.closest('form')).toHaveAttribute('method', 'post');
  fireEvent.change(code, { target: { value: 'x'.repeat(43) } });
  fireEvent.change(screen.getByLabelText('Username'), { target: { value: 'member' } });
  fireEvent.change(screen.getByLabelText(/Password/), {
    target: { value: 'example-long-password' },
  });
  fireEvent.submit(code.closest('form')!);
  expect(await screen.findByText(/Your account is ready/)).toBeVisible();
  expect(fetcher).toHaveBeenLastCalledWith(
    expect.stringMatching(/invitations\/redeem\/$/),
    expect.objectContaining({
      credentials: 'include',
      headers: expect.objectContaining({ 'X-CSRFToken': 'test-token' }),
    }),
  );
  expect(code).toHaveValue('');
});

test('exposes delivery failure to the manager and preserves the form for retry', async () => {
  vi.stubGlobal(
    'fetch',
    vi
      .fn()
      .mockResolvedValueOnce(Response.json({ company: 'Example' }))
      .mockResolvedValueOnce(Response.json({ csrfToken: 'token' }))
      .mockResolvedValueOnce(Response.json({ detail: 'Issue a new invitation.' }, { status: 503 })),
  );
  render(<OnboardingForm team />);
  const email = await screen.findByLabelText('Member email');
  fireEvent.change(email, { target: { value: 'agent@example.test' } });
  fireEvent.submit(email.closest('form')!);
  await waitFor(() =>
    expect(screen.getByRole('alert')).toHaveTextContent('Issue a new invitation.'),
  );
  expect(email).toHaveValue('agent@example.test');
});
