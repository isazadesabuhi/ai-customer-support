import { getCsrfToken } from '@/lib/auth-api';
import { API_BASE_URL } from '@/lib/api-config';
import { isConversationId } from '@/lib/conversations-api';

const STATES = ['empty', 'missing', 'queued', 'running', 'current', 'stale', 'failed'] as const;
const CONVERSATION_STATUSES = ['open', 'pending', 'resolved', 'closed'] as const;
const ERRORS = [
  'access_changed',
  'source_changed',
  'worker_timeout',
  'configuration',
  'timeout',
  'invalid_output',
  'provider_unavailable',
  'internal',
] as const;

export type ConversationSummary = {
  customer_issue: string;
  reported_facts: string[];
  unresolved_questions: string[];
  recent_actions: string[];
  generated_at: string;
  source_count: number;
  source_incomplete: boolean;
};

export type ConversationSummaryState = {
  status: (typeof STATES)[number];
  conversation_status: (typeof CONVERSATION_STATUSES)[number];
  summary: ConversationSummary | null;
  error_code: (typeof ERRORS)[number] | null;
};

export class SummaryRequestError extends Error {
  constructor(
    message: string,
    readonly status?: number,
  ) {
    super(message);
    this.name = 'SummaryRequestError';
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function isSummaryText(value: unknown): value is string {
  return typeof value === 'string' && value.trim().length > 0 && [...value].length <= 320;
}

function isSummaryList(value: unknown): value is string[] {
  return Array.isArray(value) && value.length <= 4 && value.every(isSummaryText);
}

function invalid(): SummaryRequestError {
  return new SummaryRequestError('The summary service returned invalid data.');
}

export function validateConversationSummary(value: unknown): ConversationSummaryState {
  if (
    !isRecord(value) ||
    !STATES.includes(value.status as (typeof STATES)[number]) ||
    !CONVERSATION_STATUSES.includes(
      value.conversation_status as (typeof CONVERSATION_STATUSES)[number],
    ) ||
    (value.error_code !== null && !ERRORS.includes(value.error_code as (typeof ERRORS)[number])) ||
    (value.status === 'failed') !== (value.error_code !== null)
  ) {
    throw invalid();
  }
  const summary = value.summary;
  if (value.status === 'current') {
    if (
      !isRecord(summary) ||
      !isSummaryText(summary.customer_issue) ||
      !isSummaryList(summary.reported_facts) ||
      !isSummaryList(summary.unresolved_questions) ||
      !isSummaryList(summary.recent_actions) ||
      typeof summary.generated_at !== 'string' ||
      !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/.test(
        summary.generated_at,
      ) ||
      !Number.isFinite(Date.parse(summary.generated_at)) ||
      typeof summary.source_count !== 'number' ||
      !Number.isInteger(summary.source_count) ||
      summary.source_count < 1 ||
      summary.source_count > 12 ||
      typeof summary.source_incomplete !== 'boolean'
    ) {
      throw invalid();
    }
  } else if (summary !== null) {
    throw invalid();
  }
  return value as ConversationSummaryState;
}

export async function requestConversationSummary(
  conversationId: string,
  signal: AbortSignal,
  generate = false,
): Promise<ConversationSummaryState> {
  if (!isConversationId(conversationId)) throw invalid();
  const init: RequestInit = { credentials: 'include', cache: 'no-store', signal };
  if (generate) {
    const csrf = await getCsrfToken();
    signal.throwIfAborted();
    init.method = 'POST';
    init.body = '{}';
    init.headers = { 'Content-Type': 'application/json', 'X-CSRFToken': csrf };
  }
  const response = await fetch(
    `${API_BASE_URL}/conversations/${encodeURIComponent(conversationId)}/summary/`,
    init,
  );
  if (!response.ok) {
    const messages: Record<number, string> = {
      403: 'You do not have access to this summary operation.',
      404: 'This conversation could not be found.',
      409: 'There are no messages to summarize.',
      429: 'Summary request limit reached. Retry later.',
    };
    const message = messages[response.status] ?? 'The summary service is temporarily unavailable.';
    throw new SummaryRequestError(message, response.status);
  }
  return validateConversationSummary(await response.json());
}
