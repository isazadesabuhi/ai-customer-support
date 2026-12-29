import { afterEach, expect, it, vi } from 'vitest';

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
  vi.resetModules();
});

it('uses the current workspace origin for browser API requests', async () => {
  vi.stubEnv('NEXT_PUBLIC_API_BASE_URL', '/api/');
  vi.resetModules();
  const fetch = vi.fn().mockResolvedValue(
    Response.json({
      id: 21,
      username: 'staff',
      role: 'support_agent',
      permissions: ['support.view_conversation'],
    }),
  );
  vi.stubGlobal('fetch', fetch);

  const { getCurrentUser } = await import('@/lib/auth-api');
  await expect(getCurrentUser()).resolves.toMatchObject({ username: 'staff' });
  expect(fetch).toHaveBeenCalledWith(
    '/api/auth/me/',
    expect.objectContaining({ credentials: 'include', cache: 'no-store' }),
  );
});
