import { API_BASE_URL } from '@/lib/api-config';
import { getCsrfToken } from '@/lib/auth-api';

export function isFeedbackProof(value: unknown): value is string {
  return typeof value === 'string' && /^[A-Za-z0-9_-]{43}$/.test(value);
}

export async function submitCustomerFeedback(proof: string, rating: number, comment: string) {
  const response = await fetch(`${API_BASE_URL}/customer-feedback/`, {
    method: 'POST',
    credentials: 'omit',
    cache: 'no-store',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ proof, rating, comment }),
  });
  if (response.status === 404) throw new Error('This feedback link is unavailable or has expired.');
  if (response.status === 409)
    throw new Error('Feedback has already been submitted for this conversation.');
  if (!response.ok) throw new Error('Could not confirm your feedback. Please try again.');
}

export async function staffFeedback(conversationId: string, issue = false, signal?: AbortSignal) {
  const response = await fetch(
    `${API_BASE_URL}/conversations/${encodeURIComponent(conversationId)}/feedback/`,
    {
      cache: 'no-store',
      credentials: 'include',
      signal,
      ...(issue && {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-CSRFToken': await getCsrfToken() },
        body: '{}',
      }),
    },
  );
  if (response.status === 409)
    throw new Error('A feedback link is no longer available for this ticket.');
  if (!response.ok) throw new Error('Could not load feedback settings.');
  return response.json();
}
