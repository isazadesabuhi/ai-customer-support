import { API_BASE_URL } from '@/lib/api-config';

export const CONVERSATION_PAGE_SIZE = 20;

export const CONVERSATION_STATUSES = ['open', 'pending', 'resolved', 'closed'] as const;
export type ConversationStatus = (typeof CONVERSATION_STATUSES)[number];
export type ConversationStatusFilter = ConversationStatus | 'all';

export type ConversationSummary = {
  id: string;
  subject: string;
  status: ConversationStatus;
  customer: {
    id: string;
    name: string;
    email: string;
  };
  created_at: string;
  updated_at: string;
};

export type ConversationPage = {
  count: number;
  next: string | null;
  previous: string | null;
  results: ConversationSummary[];
};

export type ConversationApiErrorCode =
  | 'forbidden'
  | 'stale_page'
  | 'unavailable'
  | 'invalid_response'
  | 'request_failed';

export class ConversationApiError extends Error {
  constructor(
    message: string,
    readonly code: ConversationApiErrorCode,
  ) {
    super(message);
    this.name = 'ConversationApiError';
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function isUuid(value: unknown): value is string {
  return (
    typeof value === 'string' &&
    /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(value)
  );
}

function isTimestamp(value: unknown): value is string {
  return (
    typeof value === 'string' &&
    /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/.test(value) &&
    !Number.isNaN(Date.parse(value))
  );
}

function isConversationStatus(value: unknown): value is ConversationStatus {
  return CONVERSATION_STATUSES.some((status) => status === value);
}

function isPaginationLink(value: unknown): value is string | null {
  return value === null || (typeof value === 'string' && value.length > 0);
}

function invalidResponse(): ConversationApiError {
  return new ConversationApiError(
    'The conversation service returned invalid data. Retry the request.',
    'invalid_response',
  );
}

function validateConversation(value: unknown): ConversationSummary {
  if (
    !isRecord(value) ||
    !isUuid(value.id) ||
    typeof value.subject !== 'string' ||
    !value.subject.trim() ||
    !isConversationStatus(value.status) ||
    !isRecord(value.customer) ||
    !isUuid(value.customer.id) ||
    typeof value.customer.name !== 'string' ||
    typeof value.customer.email !== 'string' ||
    !isTimestamp(value.created_at) ||
    !isTimestamp(value.updated_at)
  ) {
    throw invalidResponse();
  }

  return {
    id: value.id,
    subject: value.subject,
    status: value.status,
    customer: {
      id: value.customer.id,
      name: value.customer.name,
      email: value.customer.email,
    },
    created_at: value.created_at,
    updated_at: value.updated_at,
  };
}

export function validateConversationPage(value: unknown): ConversationPage {
  if (
    !isRecord(value) ||
    !Number.isSafeInteger(value.count) ||
    (value.count as number) < 0 ||
    !isPaginationLink(value.next) ||
    !isPaginationLink(value.previous) ||
    !Array.isArray(value.results)
  ) {
    throw invalidResponse();
  }

  const results = value.results.map(validateConversation);
  if (results.length > CONVERSATION_PAGE_SIZE || results.length > (value.count as number)) {
    throw invalidResponse();
  }

  return {
    count: value.count as number,
    next: value.next,
    previous: value.previous,
    results,
  };
}

export async function getConversations(
  status: ConversationStatusFilter,
  page: number,
  signal?: AbortSignal,
): Promise<ConversationPage> {
  if (!Number.isSafeInteger(page) || page < 1) {
    throw new ConversationApiError('Choose a valid conversation page.', 'request_failed');
  }

  const query = new URLSearchParams({
    page: String(page),
    page_size: String(CONVERSATION_PAGE_SIZE),
  });
  if (status !== 'all') query.set('status', status);

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/conversations/?${query.toString()}`, {
      credentials: 'include',
      cache: 'no-store',
      signal,
    });
  } catch {
    if (signal?.aborted) throw new DOMException('Request was cancelled.', 'AbortError');
    throw new ConversationApiError(
      'Could not load conversations. Check the connection and retry.',
      'unavailable',
    );
  }

  if (!response.ok) {
    if (response.status === 403) {
      throw new ConversationApiError(
        'Access to the conversation inbox could not be confirmed.',
        'forbidden',
      );
    }
    if (response.status >= 500) {
      throw new ConversationApiError(
        'The conversation service is unavailable. Retry in a moment.',
        'unavailable',
      );
    }
    if (response.status === 400) {
      try {
        const details: unknown = await response.json();
        if (
          isRecord(details) &&
          Array.isArray(details.page) &&
          details.page.includes('Page is out of range.')
        ) {
          throw new ConversationApiError(
            'This page is no longer available. Return to the first page and try again.',
            'stale_page',
          );
        }
      } catch (error) {
        if (error instanceof ConversationApiError) throw error;
      }
    }
    throw new ConversationApiError(
      'The conversation request could not be completed. Retry the request.',
      'request_failed',
    );
  }

  let payload: unknown;
  try {
    payload = await response.json();
  } catch {
    throw invalidResponse();
  }
  return validateConversationPage(payload);
}
