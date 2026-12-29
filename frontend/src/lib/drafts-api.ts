import { getCsrfToken, AuthenticationError } from '@/lib/auth-api';
import { API_BASE_URL } from '@/lib/api-config';
import { isConversationId } from '@/lib/conversations-api';
import { DraftLanguage, isDraftLanguage } from '@/lib/support-languages';

export type DraftStatus = 'pending' | 'approved' | 'rejected';
export type SupportDraft = {
  id: string;
  message_id: string;
  text: string;
  status: DraftStatus;
  requires_human_review: boolean;
  language?: DraftLanguage | null;
  created_at: string;
  updated_at: string;
  reviewed_by_id: number | null;
  reviewed_at: string | null;
};
export type DraftErrorCode =
  | 'forbidden'
  | 'not_found'
  | 'conflict'
  | 'invalid'
  | 'unavailable'
  | 'invalid_response'
  | 'csrf'
  | 'request_failed';

export class DraftApiError extends Error {
  constructor(
    message: string,
    readonly code: DraftErrorCode,
  ) {
    super(message);
    this.name = 'DraftApiError';
  }
}

const uuidPattern = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const timestampPattern = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/;
function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}
function invalid(): DraftApiError {
  return new DraftApiError('The draft service returned invalid data.', 'invalid_response');
}

export function validateDraft(value: unknown, expectedMessageId: string): SupportDraft {
  if (
    !record(value) ||
    typeof value.id !== 'string' ||
    !uuidPattern.test(value.id) ||
    typeof value.message_id !== 'string' ||
    !uuidPattern.test(value.message_id) ||
    value.message_id.toLowerCase() !== expectedMessageId.toLowerCase() ||
    typeof value.text !== 'string' ||
    !value.text.trim() ||
    value.text.length > 10000 ||
    (value.language != null && !isDraftLanguage(value.language)) ||
    (value.status !== 'pending' && value.status !== 'approved' && value.status !== 'rejected') ||
    typeof value.requires_human_review !== 'boolean' ||
    value.requires_human_review !== (value.status === 'pending') ||
    typeof value.created_at !== 'string' ||
    !timestampPattern.test(value.created_at) ||
    Number.isNaN(Date.parse(value.created_at)) ||
    typeof value.updated_at !== 'string' ||
    !timestampPattern.test(value.updated_at) ||
    Number.isNaN(Date.parse(value.updated_at)) ||
    !(value.reviewed_by_id === null || Number.isSafeInteger(value.reviewed_by_id)) ||
    !(
      value.reviewed_at === null ||
      (typeof value.reviewed_at === 'string' &&
        timestampPattern.test(value.reviewed_at) &&
        !Number.isNaN(Date.parse(value.reviewed_at)))
    ) ||
    (value.status === 'pending' && (value.reviewed_by_id !== null || value.reviewed_at !== null)) ||
    (value.status !== 'pending' && (value.reviewed_by_id === null || value.reviewed_at === null))
  )
    throw invalid();
  return {
    id: value.id,
    message_id: value.message_id,
    text: value.text,
    status: value.status,
    requires_human_review: value.requires_human_review,
    ...(value.language !== undefined && { language: value.language }),
    created_at: value.created_at,
    updated_at: value.updated_at,
    reviewed_by_id: value.reviewed_by_id as number | null,
    reviewed_at: value.reviewed_at as string | null,
  };
}

function path(conversationId: string, messageId: string) {
  if (!isConversationId(conversationId) || !uuidPattern.test(messageId))
    throw new DraftApiError('Choose a valid message.', 'request_failed');
  return `/conversations/${encodeURIComponent(conversationId)}/messages/${encodeURIComponent(messageId)}/drafts/`;
}

async function fetchJson(url: string, init?: RequestInit): Promise<unknown> {
  let response: Response;
  try {
    response = await fetch(url, { ...init, credentials: 'include', cache: 'no-store' });
  } catch {
    throw new DraftApiError(
      'The draft service is unavailable. Check the connection and retry.',
      'unavailable',
    );
  }
  if (!response.ok) {
    if (response.status === 403)
      throw new DraftApiError('Draft access could not be confirmed.', 'forbidden');
    if (response.status === 404)
      throw new DraftApiError('This draft or message could not be found.', 'not_found');
    if (response.status === 409)
      throw new DraftApiError('The draft changed. Reload it before continuing.', 'conflict');
    if (response.status === 400)
      throw new DraftApiError(
        'The draft update was not accepted. Check the text and retry.',
        'invalid',
      );
    if (response.status >= 500)
      throw new DraftApiError(
        'The draft service is unavailable. Retry in a moment.',
        'unavailable',
      );
    throw new DraftApiError('The draft request could not be completed.', 'request_failed');
  }
  try {
    return await response.json();
  } catch {
    throw invalid();
  }
}

export async function getMessageDrafts(
  conversationId: string,
  messageId: string,
): Promise<SupportDraft[]> {
  const payload = await fetchJson(`${API_BASE_URL}${path(conversationId, messageId)}`);
  if (
    !record(payload) ||
    !Array.isArray(payload.results) ||
    typeof payload.count !== 'number' ||
    !Number.isSafeInteger(payload.count) ||
    payload.count < payload.results.length
  )
    throw invalid();
  return payload.results.map((item) => validateDraft(item, messageId));
}

async function write(
  conversationId: string,
  messageId: string,
  draftId: string,
  body: object,
  method: 'PATCH' | 'POST',
): Promise<SupportDraft> {
  const base = path(conversationId, messageId);
  if (!uuidPattern.test(draftId))
    throw new DraftApiError('Choose a valid draft.', 'request_failed');
  let token: string;
  try {
    token = await getCsrfToken();
  } catch (error) {
    if (error instanceof AuthenticationError && error.code === 'unauthenticated')
      throw new DraftApiError('Your session has expired.', 'forbidden');
    if (error instanceof AuthenticationError && error.code === 'unavailable')
      throw new DraftApiError(
        'The draft service is unavailable. Retry the request.',
        'unavailable',
      );
    throw new DraftApiError('Could not prepare a secure draft request.', 'csrf');
  }
  const suffix =
    method === 'PATCH'
      ? `${encodeURIComponent(draftId)}/`
      : `${encodeURIComponent(draftId)}/review/`;
  const payload = await fetchJson(`${API_BASE_URL}${base}${suffix}`, {
    method,
    headers: { 'Content-Type': 'application/json', 'X-CSRFToken': token },
    body: JSON.stringify(body),
  });
  return validateDraft(payload, messageId);
}

export function updateDraft(
  conversationId: string,
  messageId: string,
  draftId: string,
  text: string,
  expectedUpdatedAt: string,
): Promise<SupportDraft> {
  return write(
    conversationId,
    messageId,
    draftId,
    { text, expected_updated_at: expectedUpdatedAt },
    'PATCH',
  );
}

export function reviewDraft(
  conversationId: string,
  messageId: string,
  draftId: string,
  decision: 'approved' | 'rejected',
  expectedUpdatedAt: string,
): Promise<SupportDraft> {
  return write(
    conversationId,
    messageId,
    draftId,
    { decision, expected_updated_at: expectedUpdatedAt },
    'POST',
  );
}

export const emailStatusLabels = {
  queued: 'Queued',
  sending: 'Sending',
  sent: 'Accepted by email provider',
  delivered: 'Delivered',
  bounced: 'Bounced',
  failed: 'Failed',
  uncertain: 'Awaiting delivery confirmation',
  approval_required: 'A different support user must send the reply',
};

export type DraftDelivery = {
  status: keyof typeof emailStatusLabels | null;
  available: boolean;
};

export async function draftDelivery(
  conversationId: string,
  messageId: string,
  draftId: string,
  send = false,
): Promise<DraftDelivery> {
  if (!uuidPattern.test(draftId))
    throw new DraftApiError('Choose a valid draft.', 'request_failed');
  const url = `${API_BASE_URL}${path(conversationId, messageId)}${encodeURIComponent(draftId)}/send/`;
  const result = await fetchJson(
    url,
    send ? { method: 'POST', headers: { 'X-CSRFToken': await getCsrfToken() } } : undefined,
  );
  if (
    !record(result) ||
    typeof result.available !== 'boolean' ||
    (result.status !== null &&
      (typeof result.status !== 'string' || !Object.hasOwn(emailStatusLabels, result.status)))
  )
    throw invalid();
  return {
    status: result.status as DraftDelivery['status'],
    available: result.available,
  };
}
