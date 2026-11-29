export type SupportRole = 'support_agent' | 'support_manager' | 'superuser';

export type CurrentUser = {
  id: number;
  username: string;
  role: SupportRole;
  permissions: string[];
};

type LoginResponse = {
  id: number;
  username: string;
  role: SupportRole;
  is_authenticated: true;
};

const API_BASE_URL = (process.env.NEXT_PUBLIC_API_BASE_URL ?? 'http://localhost:8000/api').replace(
  /\/+$/,
  '',
);

let csrfToken: string | null = null;

export type AuthenticationErrorCode =
  | 'unauthenticated'
  | 'credentials'
  | 'csrf'
  | 'unavailable'
  | 'invalid_response'
  | 'request_failed';

export class AuthenticationError extends Error {
  constructor(
    message: string,
    readonly code: AuthenticationErrorCode,
  ) {
    super(message);
  }
}

async function requestJson<T>(path: string, init: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      credentials: 'include',
      headers: {
        ...(init.body ? { 'Content-Type': 'application/json' } : {}),
        ...init.headers,
      },
      cache: 'no-store',
    });
  } catch {
    throw new AuthenticationError('The sign-in service is unavailable. Try again.', 'unavailable');
  }

  if (!response.ok) {
    if (response.status === 403 && path === '/auth/me/') {
      throw new AuthenticationError('There is no active support session.', 'unauthenticated');
    }
    if (response.status === 400) {
      throw new AuthenticationError(
        'The username or password could not be accepted.',
        'credentials',
      );
    }
    if (response.status === 403) {
      throw new AuthenticationError('The security check failed. Retry the request.', 'csrf');
    }
    if (response.status === 401) {
      throw new AuthenticationError('The request was not authorized.', 'request_failed');
    }
    throw new AuthenticationError(
      'The sign-in service could not complete the request.',
      response.status >= 500 ? 'unavailable' : 'request_failed',
    );
  }

  if (response.status === 204) return undefined as T;
  try {
    return (await response.json()) as T;
  } catch {
    throw new AuthenticationError(
      'The sign-in service returned an invalid response.',
      'invalid_response',
    );
  }
}

async function getCsrfToken(): Promise<string> {
  const payload = await requestJson<{ csrfToken: string }>('/auth/csrf/');
  if (
    typeof payload !== 'object' ||
    payload === null ||
    typeof payload.csrfToken !== 'string' ||
    payload.csrfToken.length === 0
  ) {
    throw new AuthenticationError('Could not start a secure sign-in session.', 'csrf');
  }
  csrfToken = payload.csrfToken;
  return csrfToken;
}

function isSupportRole(role: unknown): role is SupportRole {
  return role === 'support_agent' || role === 'support_manager' || role === 'superuser';
}

function validateCurrentUser(value: unknown): CurrentUser {
  if (
    typeof value !== 'object' ||
    value === null ||
    !('id' in value) ||
    !('username' in value) ||
    !('role' in value) ||
    !('permissions' in value) ||
    typeof value.id !== 'number' ||
    typeof value.username !== 'string' ||
    !isSupportRole(value.role) ||
    !Array.isArray(value.permissions) ||
    !value.permissions.every((permission) => typeof permission === 'string')
  ) {
    throw new AuthenticationError(
      'The sign-in service returned an invalid account.',
      'invalid_response',
    );
  }
  return value as CurrentUser;
}

export async function getCurrentUser(): Promise<CurrentUser> {
  return validateCurrentUser(await requestJson<unknown>('/auth/me/'));
}

export async function signIn(username: string, password: string): Promise<CurrentUser> {
  const token = await getCsrfToken();
  const login = await requestJson<LoginResponse>('/auth/login/', {
    method: 'POST',
    headers: { 'X-CSRFToken': token },
    body: JSON.stringify({ username, password }),
  });
  if (
    typeof login !== 'object' ||
    login === null ||
    login.is_authenticated !== true ||
    !isSupportRole(login.role) ||
    typeof login.id !== 'number' ||
    typeof login.username !== 'string'
  ) {
    csrfToken = null;
    throw new AuthenticationError(
      'The sign-in service returned an invalid account.',
      'invalid_response',
    );
  }
  csrfToken = null;
  return getCurrentUser();
}

export async function signOut(): Promise<void> {
  csrfToken = null;
  try {
    const token = await getCsrfToken();
    await requestJson<void>('/auth/logout/', {
      method: 'POST',
      headers: { 'X-CSRFToken': token },
    });
  } finally {
    csrfToken = null;
  }
}
