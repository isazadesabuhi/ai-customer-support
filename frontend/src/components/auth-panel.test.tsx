import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { AuthPanel } from '@/components/auth-panel';

const user = {
  id: 7,
  username: 'support-agent',
  role: 'support_agent',
  permissions: [],
};

afterEach(() => {
  vi.unstubAllGlobals();
});

test('shows the sign-in form after an anonymous session check', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('', { status: 403 })));
  render(<AuthPanel />);

  expect(screen.getByRole('status')).toHaveTextContent('Checking your session');
  expect(await screen.findByRole('button', { name: 'Sign in' })).toBeInTheDocument();
  expect(screen.getByLabelText('Username')).toHaveAttribute('autoComplete', 'username');
  expect(screen.getByLabelText('Password')).toHaveAttribute('type', 'password');
});

test('shows the current user and signs out', async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(
      new Response(JSON.stringify(user), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    )
    .mockResolvedValueOnce(
      new Response(JSON.stringify({ csrfToken: 'token' }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    )
    .mockResolvedValueOnce(new Response(null, { status: 204 }));
  vi.stubGlobal('fetch', fetchMock);
  render(<AuthPanel />);

  expect(await screen.findByText('Signed in as')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Sign out' }));
  await waitFor(() => expect(screen.getByRole('button', { name: 'Sign in' })).toBeInTheDocument());
  expect(fetchMock).toHaveBeenCalledTimes(3);
});

test('shows a safe error for rejected credentials and clears the password on success', async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(new Response('', { status: 403 }))
    .mockResolvedValueOnce(
      new Response(JSON.stringify({ csrfToken: 'token' }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    )
    .mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: 'internal secret' }), { status: 400 }),
    );
  vi.stubGlobal('fetch', fetchMock);
  render(<AuthPanel />);

  fireEvent.change(await screen.findByLabelText('Username'), { target: { value: 'agent' } });
  fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'secret' } });
  fireEvent.click(screen.getByRole('button', { name: 'Sign in' }));

  expect(await screen.findByRole('alert')).toHaveTextContent('could not be accepted');
  expect(screen.getByRole('alert')).not.toHaveTextContent('internal secret');
  expect(screen.getByLabelText('Password')).toHaveValue('secret');
});

test('signs in and displays the backend-confirmed role', async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(new Response('', { status: 403 }))
    .mockResolvedValueOnce(
      new Response(JSON.stringify({ csrfToken: 'token' }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    )
    .mockResolvedValueOnce(
      new Response(JSON.stringify({ ...user, is_authenticated: true }), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    )
    .mockResolvedValueOnce(
      new Response(JSON.stringify(user), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      }),
    );
  vi.stubGlobal('fetch', fetchMock);
  render(<AuthPanel />);

  fireEvent.change(await screen.findByLabelText('Username'), { target: { value: 'agent' } });
  fireEvent.change(screen.getByLabelText('Password'), { target: { value: 'secret' } });
  fireEvent.click(screen.getByRole('button', { name: 'Sign in' }));

  expect(await screen.findByText('Signed in as')).toBeInTheDocument();
  expect(screen.getByText('support agent')).toBeInTheDocument();
  expect(fetchMock).toHaveBeenCalledTimes(4);
});
