import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { AuthenticationError, getCurrentUser, signIn, signOut } from '@/lib/auth-api';

const currentUser = {
  id: 7,
  username: 'agent@example.test',
  role: 'support_agent',
  permissions: ['support.view_conversation'],
};

function json(data: unknown, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn());
});

afterEach(() => {
  vi.unstubAllGlobals();
});

test('loads the current user with cookie credentials and no-store caching', async () => {
  vi.mocked(fetch).mockResolvedValueOnce(json(currentUser));

  await expect(getCurrentUser()).resolves.toEqual(currentUser);
  expect(fetch).toHaveBeenCalledWith(
    'http://localhost:8000/api/auth/me/',
    expect.objectContaining({ credentials: 'include', cache: 'no-store' }),
  );
});

test('bootstraps CSRF, logs in, then fetches the current user', async () => {
  vi.mocked(fetch)
    .mockResolvedValueOnce(json({ csrfToken: 'masked-token' }))
    .mockResolvedValueOnce(json({ ...currentUser, is_authenticated: true }))
    .mockResolvedValueOnce(json(currentUser));

  await expect(signIn('agent', 'secret')).resolves.toEqual(currentUser);
  expect(fetch).toHaveBeenNthCalledWith(
    1,
    'http://localhost:8000/api/auth/csrf/',
    expect.objectContaining({ credentials: 'include' }),
  );
  expect(fetch).toHaveBeenNthCalledWith(
    2,
    'http://localhost:8000/api/auth/login/',
    expect.objectContaining({
      method: 'POST',
      credentials: 'include',
      headers: { 'X-CSRFToken': 'masked-token', 'Content-Type': 'application/json' },
      body: JSON.stringify({ username: 'agent', password: 'secret' }),
    }),
  );
  expect(fetch).toHaveBeenNthCalledWith(
    3,
    'http://localhost:8000/api/auth/me/',
    expect.objectContaining({ credentials: 'include' }),
  );
});

test('logs out with a freshly bootstrapped CSRF token', async () => {
  vi.mocked(fetch)
    .mockResolvedValueOnce(json({ csrfToken: 'logout-token' }))
    .mockResolvedValueOnce(new Response(null, { status: 204 }));

  await expect(signOut()).resolves.toBeUndefined();
  expect(fetch).toHaveBeenNthCalledWith(
    2,
    'http://localhost:8000/api/auth/logout/',
    expect.objectContaining({
      method: 'POST',
      credentials: 'include',
      headers: { 'X-CSRFToken': 'logout-token' },
    }),
  );
});

test.each([400, 403, 500])('returns a safe message for HTTP %s', async (status) => {
  vi.mocked(fetch).mockResolvedValueOnce(json({ detail: 'internal detail and secret' }, status));

  const result = getCurrentUser();
  await expect(result).rejects.toThrow(/session|service|username|password/i);
  await expect(result).rejects.not.toThrow(/secret|internal detail/i);
});

test('provides a safe message when the backend cannot be reached', async () => {
  vi.mocked(fetch).mockRejectedValueOnce(new Error('private network detail'));

  await expect(getCurrentUser()).rejects.toThrow('The sign-in service is unavailable. Try again.');
});

test('rejects malformed current-user responses', async () => {
  vi.mocked(fetch).mockResolvedValueOnce(json({ ...currentUser, role: 'ordinary_user' }));

  await expect(getCurrentUser()).rejects.toThrow('invalid account');
});

test('rejects a malformed login response without treating it as a successful session', async () => {
  vi.mocked(fetch)
    .mockResolvedValueOnce(json({ csrfToken: 'masked-token' }))
    .mockResolvedValueOnce(json(null));

  await expect(signIn('agent', 'secret')).rejects.toMatchObject({
    code: 'invalid_response',
  });
});

test('rejects a malformed CSRF bootstrap response with a safe error', async () => {
  vi.mocked(fetch).mockResolvedValueOnce(json(null));

  await expect(signIn('agent', 'secret')).rejects.toMatchObject({
    code: 'csrf',
    message: 'Could not start a secure sign-in session.',
  });
});

test('identifies an expected anonymous session separately from service errors', async () => {
  vi.mocked(fetch).mockResolvedValueOnce(json({ detail: 'forbidden' }, 403));

  await expect(getCurrentUser()).rejects.toMatchObject({
    code: 'unauthenticated',
    message: 'There is no active support session.',
  });
});

test.each([
  [500, 'unavailable'],
  [503, 'unavailable'],
  [403, 'unauthenticated'],
])('classifies current-user HTTP %s responses', async (status, code) => {
  vi.mocked(fetch).mockResolvedValueOnce(json({ detail: 'private details' }, status));

  await expect(getCurrentUser()).rejects.toMatchObject({ code });
});

test('classifies an invalid JSON body as an invalid response', async () => {
  vi.mocked(fetch).mockResolvedValueOnce(new Response('{', { status: 200 }));

  await expect(getCurrentUser()).rejects.toMatchObject({
    code: 'invalid_response',
    message: 'The sign-in service returned an invalid response.',
  });
});

test('classifies a CSRF rejection without treating it as a completed logout', async () => {
  vi.mocked(fetch)
    .mockResolvedValueOnce(json({ csrfToken: 'stale-token' }))
    .mockResolvedValueOnce(json({ detail: 'private csrf detail' }, 403));

  await expect(signOut()).rejects.toMatchObject({ code: 'csrf' });
  expect(fetch).toHaveBeenCalledTimes(2);
});

test('retries logout with a fresh CSRF token after a CSRF failure', async () => {
  vi.mocked(fetch)
    .mockResolvedValueOnce(json({ csrfToken: 'first-token' }))
    .mockResolvedValueOnce(json({ detail: 'csrf rejected' }, 403))
    .mockResolvedValueOnce(json({ csrfToken: 'fresh-token' }))
    .mockResolvedValueOnce(new Response(null, { status: 204 }));

  await expect(signOut()).rejects.toBeInstanceOf(AuthenticationError);
  await expect(signOut()).resolves.toBeUndefined();
  expect(fetch).toHaveBeenNthCalledWith(
    4,
    'http://localhost:8000/api/auth/logout/',
    expect.objectContaining({
      headers: { 'X-CSRFToken': 'fresh-token' },
    }),
  );
});
