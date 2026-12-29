import { getCsrfToken, AuthenticationError } from '@/lib/auth-api';
import { API_BASE_URL } from '@/lib/api-config';
import { isConversationId } from '@/lib/conversations-api';
import { DetectedLanguage, DraftLanguage, isDraftLanguage } from '@/lib/support-languages';

export const ANALYSIS_JOB_STATUSES = ['queued', 'running', 'succeeded', 'failed'] as const;
export type AnalysisJobStatus = (typeof ANALYSIS_JOB_STATUSES)[number];

export const ANALYSIS_ERROR_CODES = [
  'draft_withheld',
  'target_changed',
  'invalid_target',
  'invalid_output',
  'configuration',
  'provider_unavailable',
  'timeout',
  'worker_timeout',
  'internal',
] as const;
export type AnalysisErrorCode = (typeof ANALYSIS_ERROR_CODES)[number];

export type AnalysisLabels = {
  id: string;
  message_id: string;
  category: 'shipping' | 'refund' | 'billing' | 'product' | 'account' | 'general' | 'other';
  sentiment: 'positive' | 'neutral' | 'negative';
  urgency: 'low' | 'normal' | 'high';
  confidence: number | null;
  detected_language?: DetectedLanguage | null;
};

export type AnalysisDraftSummary = {
  id: string;
  text: string;
  status: 'pending' | 'approved' | 'rejected';
  requires_human_review: boolean;
  language?: DraftLanguage | null;
};

export type AnalysisJob = {
  id: string;
  status: AnalysisJobStatus;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  error_code: AnalysisErrorCode | null;
  analysis: AnalysisLabels | null;
  draft: AnalysisDraftSummary | null;
};

export type AnalysisSubmission =
  | { kind: 'job'; job: AnalysisJob }
  | { kind: 'existing'; analysis: AnalysisLabels; draft: null };

export type AnalysisApiErrorCode =
  | 'forbidden'
  | 'not_found'
  | 'unavailable'
  | 'invalid_response'
  | 'request_failed'
  | 'csrf';

export class AnalysisApiError extends Error {
  constructor(
    message: string,
    readonly code: AnalysisApiErrorCode,
  ) {
    super(message);
    this.name = 'AnalysisApiError';
  }
}

const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const TIMESTAMP_PATTERN = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$/;

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function uuid(value: unknown): value is string {
  return typeof value === 'string' && UUID_PATTERN.test(value);
}

function timestamp(value: unknown): value is string {
  return (
    typeof value === 'string' && TIMESTAMP_PATTERN.test(value) && !Number.isNaN(Date.parse(value))
  );
}

function invalidResponse(): AnalysisApiError {
  return new AnalysisApiError('The analysis service returned invalid data.', 'invalid_response');
}

function validateAnalysis(value: unknown, expectedMessageId: string): AnalysisLabels {
  if (
    !record(value) ||
    !uuid(value.id) ||
    !uuid(value.message_id) ||
    value.message_id.toLowerCase() !== expectedMessageId.toLowerCase() ||
    !['shipping', 'refund', 'billing', 'product', 'account', 'general', 'other'].includes(
      String(value.category),
    ) ||
    !['positive', 'neutral', 'negative'].includes(String(value.sentiment)) ||
    !['low', 'normal', 'high'].includes(String(value.urgency)) ||
    (value.detected_language != null &&
      value.detected_language !== 'und' &&
      !isDraftLanguage(value.detected_language)) ||
    !(
      value.confidence === null ||
      (typeof value.confidence === 'number' &&
        Number.isFinite(value.confidence) &&
        value.confidence >= 0 &&
        value.confidence <= 1)
    )
  ) {
    throw invalidResponse();
  }
  return {
    id: value.id,
    message_id: value.message_id,
    category: value.category as AnalysisLabels['category'],
    sentiment: value.sentiment as AnalysisLabels['sentiment'],
    urgency: value.urgency as AnalysisLabels['urgency'],
    confidence: value.confidence,
    ...(value.detected_language !== undefined && { detected_language: value.detected_language }),
  };
}

function validateDraft(value: unknown): AnalysisDraftSummary {
  if (
    !record(value) ||
    !uuid(value.id) ||
    typeof value.text !== 'string' ||
    !value.text.trim() ||
    (value.language != null && !isDraftLanguage(value.language)) ||
    (value.status !== 'pending' && value.status !== 'approved' && value.status !== 'rejected') ||
    typeof value.requires_human_review !== 'boolean' ||
    value.requires_human_review !== (value.status === 'pending')
  ) {
    throw invalidResponse();
  }
  return {
    id: value.id,
    text: value.text,
    status: value.status,
    requires_human_review: value.requires_human_review,
    ...(value.language !== undefined && { language: value.language }),
  };
}

export function validateAnalysisJob(value: unknown, expectedMessageId: string): AnalysisJob {
  if (
    !record(value) ||
    !uuid(value.id) ||
    !ANALYSIS_JOB_STATUSES.includes(value.status as AnalysisJobStatus) ||
    !timestamp(value.created_at) ||
    !(value.started_at === null || timestamp(value.started_at)) ||
    !(value.finished_at === null || timestamp(value.finished_at)) ||
    !(
      value.error_code === null ||
      ANALYSIS_ERROR_CODES.includes(value.error_code as AnalysisErrorCode)
    )
  ) {
    throw invalidResponse();
  }

  const analysis =
    value.analysis === null ? null : validateAnalysis(value.analysis, expectedMessageId);
  const draft = value.draft === null ? null : validateDraft(value.draft);
  const status = value.status as AnalysisJobStatus;
  if (
    ((status === 'queued' || status === 'running') && (analysis !== null || draft !== null)) ||
    (status === 'succeeded' && analysis === null) ||
    (status === 'failed' && (analysis !== null || draft !== null || value.error_code === null)) ||
    (status !== 'failed' && value.error_code !== null)
  ) {
    throw invalidResponse();
  }
  return {
    id: value.id,
    status,
    created_at: value.created_at,
    started_at: value.started_at,
    finished_at: value.finished_at,
    error_code: value.error_code as AnalysisErrorCode | null,
    analysis,
    draft,
  };
}

export function validateAnalysisSubmission(
  value: unknown,
  expectedMessageId: string,
  responseStatus: number,
): AnalysisSubmission {
  if (responseStatus === 202)
    return { kind: 'job', job: validateAnalysisJob(value, expectedMessageId) };
  if (
    responseStatus === 200 &&
    record(value) &&
    Object.hasOwn(value, 'analysis') &&
    value.draft === null
  ) {
    return {
      kind: 'existing',
      analysis: validateAnalysis(value.analysis, expectedMessageId),
      draft: null,
    };
  }
  throw invalidResponse();
}

function apiPath(conversationId: string, messageId: string): string {
  if (!isConversationId(conversationId) || !uuid(messageId)) {
    throw new AnalysisApiError('Choose a valid customer message.', 'request_failed');
  }
  return `/conversations/${encodeURIComponent(conversationId)}/messages/${encodeURIComponent(messageId)}/analysis/`;
}

async function request(url: string, init: RequestInit): Promise<Response> {
  try {
    return await fetch(url, { ...init, credentials: 'include', cache: 'no-store' });
  } catch {
    if (init.signal?.aborted) throw new DOMException('Request cancelled.', 'AbortError');
    throw new AnalysisApiError(
      'The analysis service is unavailable. Retry the request.',
      'unavailable',
    );
  }
}

async function throwForResponse(response: Response): Promise<never> {
  if (response.status === 403) {
    throw new AnalysisApiError('Access to message analysis could not be confirmed.', 'forbidden');
  }
  if (response.status === 404) {
    throw new AnalysisApiError('This message or analysis job could not be found.', 'not_found');
  }
  if (response.status >= 500) {
    throw new AnalysisApiError(
      'The analysis service is unavailable. Retry in a moment.',
      'unavailable',
    );
  }
  throw new AnalysisApiError('The analysis request could not be completed.', 'request_failed');
}

async function responseJson(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    throw invalidResponse();
  }
}

export async function submitMessageAnalysis(
  conversationId: string,
  messageId: string,
  signal?: AbortSignal,
  language?: DraftLanguage,
): Promise<AnalysisSubmission> {
  const path = apiPath(conversationId, messageId);
  let csrf: string;
  try {
    csrf = await getCsrfToken();
  } catch (error) {
    if (error instanceof AuthenticationError && error.code === 'unauthenticated') {
      throw new AnalysisApiError('Your session is no longer active.', 'forbidden');
    }
    if (error instanceof AuthenticationError && error.code === 'unavailable') {
      throw new AnalysisApiError(
        'The analysis service is unavailable. Retry the request.',
        'unavailable',
      );
    }
    throw new AnalysisApiError(
      'Could not prepare a secure analysis request. Retry the request.',
      'csrf',
    );
  }
  if (signal?.aborted) throw new DOMException('Request cancelled.', 'AbortError');
  const response = await request(`${API_BASE_URL}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf },
    body: JSON.stringify(language ? { language } : {}),
    signal,
  });
  if (response.status !== 200 && response.status !== 202) return throwForResponse(response);
  return validateAnalysisSubmission(await responseJson(response), messageId, response.status);
}

export async function getAnalysisJob(
  conversationId: string,
  messageId: string,
  jobId: string,
  signal?: AbortSignal,
): Promise<AnalysisJob> {
  const base = apiPath(conversationId, messageId);
  if (!uuid(jobId)) throw new AnalysisApiError('Choose a valid analysis job.', 'request_failed');
  const response = await request(`${API_BASE_URL}${base}jobs/${encodeURIComponent(jobId)}/`, {
    signal,
  });
  if (!response.ok) return throwForResponse(response);
  return validateAnalysisJob(await responseJson(response), messageId);
}
