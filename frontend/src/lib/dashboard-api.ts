import { API_BASE_URL } from '@/lib/api-config';

type Duration = { average_seconds: number | null; samples: number };
type Rate = { numerator: number; denominator: number; percent: number | null };
export type ChatReportDays = 7 | 30 | 90;

export type ChatAnalytics = {
  period: { start: string; end: string; days: ChatReportDays };
  sessions: number;
  chats: number;
  resolved: number;
  visitor_messages: number;
  staff_replies: number;
  takeovers: number;
  handoff_rate: Rate;
  containment_rate: Rate;
  first_reply_time: Duration;
  automatic: { pending: number; completed: number; skipped: number; fallback_rate: Rate };
  feedback?: Record<'chat' | 'email', { response_rate: Rate; csat: Rate }>;
};

export type Dashboard = {
  period: { start: string; end: string };
  conversations: Record<'created' | 'open' | 'pending' | 'resolved' | 'closed', number>;
  analysis: {
    succeeded: number;
    failed: number;
    draft_withheld: number;
    processing_time: Duration;
  };
  drafts: { approved: number; rejected: number; review_time: Duration };
};

export class DashboardError extends Error {
  constructor(readonly code: 'forbidden' | 'unavailable' | 'invalid_response') {
    super('Could not load the support dashboard.');
    this.name = 'DashboardError';
  }
}

function record(value: unknown): Record<string, unknown> {
  if (typeof value !== 'object' || value === null || Array.isArray(value)) {
    throw new DashboardError('invalid_response');
  }
  return value as Record<string, unknown>;
}

function count(value: unknown): number {
  if (typeof value !== 'number' || !Number.isSafeInteger(value) || value < 0) {
    throw new DashboardError('invalid_response');
  }
  return value;
}

function utcTimestamp(value: unknown): string {
  if (
    typeof value !== 'string' ||
    !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|\+00:00)$/.test(value) ||
    !Number.isFinite(Date.parse(value))
  ) {
    throw new DashboardError('invalid_response');
  }
  return value;
}

function duration(value: unknown): Duration {
  const data = record(value);
  const samples = count(data.samples);
  const average = data.average_seconds;
  if (samples === 0 && average === null) {
    return { samples, average_seconds: null };
  }
  if (samples === 0 || typeof average !== 'number' || !Number.isFinite(average) || average < 0) {
    throw new DashboardError('invalid_response');
  }
  return { samples, average_seconds: average };
}

function parseDashboard(payload: unknown): Dashboard {
  const data = record(payload);
  const period = record(data.period);
  const start = utcTimestamp(period.start);
  const end = utcTimestamp(period.end);
  if (Date.parse(start) >= Date.parse(end)) throw new DashboardError('invalid_response');

  const conversations = record(data.conversations);
  const analysis = record(data.analysis);
  const drafts = record(data.drafts);
  const failed = count(analysis.failed);
  const succeeded = count(analysis.succeeded);
  const withheld = count(analysis.draft_withheld);
  const approved = count(drafts.approved);
  const rejected = count(drafts.rejected);
  const processingTime = duration(analysis.processing_time);
  const reviewTime = duration(drafts.review_time);
  if (
    withheld > failed ||
    processingTime.samples > failed + succeeded ||
    reviewTime.samples > approved + rejected
  ) {
    throw new DashboardError('invalid_response');
  }

  return {
    period: { start, end },
    conversations: {
      created: count(conversations.created),
      open: count(conversations.open),
      pending: count(conversations.pending),
      resolved: count(conversations.resolved),
      closed: count(conversations.closed),
    },
    analysis: {
      succeeded,
      failed,
      draft_withheld: withheld,
      processing_time: processingTime,
    },
    drafts: { approved, rejected, review_time: reviewTime },
  };
}

export async function getDashboard(signal: AbortSignal): Promise<Dashboard> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/support-dashboard/`, {
      credentials: 'include',
      cache: 'no-store',
      signal,
    });
  } catch {
    throw new DashboardError('unavailable');
  }
  if (response.status === 401 || response.status === 403) throw new DashboardError('forbidden');
  if (!response.ok) throw new DashboardError('unavailable');
  try {
    return parseDashboard(await response.json());
  } catch {
    throw new DashboardError('invalid_response');
  }
}

function rate(value: unknown): Rate {
  const data = record(value);
  const numerator = count(data.numerator);
  const denominator = count(data.denominator);
  if (!denominator && !numerator && data.percent === null)
    return { numerator, denominator, percent: null };
  if (
    !denominator ||
    numerator > denominator ||
    typeof data.percent !== 'number' ||
    !Number.isFinite(data.percent) ||
    Math.abs(data.percent - (100 * numerator) / denominator) > 0.006
  )
    throw new DashboardError('invalid_response');
  return { numerator, denominator, percent: data.percent };
}

function feedbackRates(value: unknown) {
  const data = record(value);
  const result = { response_rate: rate(data.response_rate), csat: rate(data.csat) };
  if (result.csat.denominator !== result.response_rate.numerator)
    throw new DashboardError('invalid_response');
  return result;
}

export async function getChatAnalytics(
  days: ChatReportDays,
  signal: AbortSignal,
): Promise<ChatAnalytics> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/chat-analytics/?days=${days}`, {
      credentials: 'include',
      cache: 'no-store',
      signal,
    });
  } catch {
    throw new DashboardError('unavailable');
  }
  if (response.status === 401 || response.status === 403) throw new DashboardError('forbidden');
  if (!response.ok) throw new DashboardError('unavailable');
  try {
    const data = record(await response.json());
    const period = record(data.period);
    const start = utcTimestamp(period.start);
    const end = utcTimestamp(period.end);
    if (period.days !== days || Date.parse(end) - Date.parse(start) !== days * 86400000)
      throw new DashboardError('invalid_response');
    const automatic = record(data.automatic);
    const feedback = data.feedback === undefined ? undefined : record(data.feedback);
    const result = {
      period: { start, end, days },
      sessions: count(data.sessions),
      chats: count(data.chats),
      resolved: count(data.resolved),
      visitor_messages: count(data.visitor_messages),
      staff_replies: count(data.staff_replies),
      takeovers: count(data.takeovers),
      handoff_rate: rate(data.handoff_rate),
      containment_rate: rate(data.containment_rate),
      first_reply_time: duration(data.first_reply_time),
      automatic: {
        pending: count(automatic.pending),
        completed: count(automatic.completed),
        skipped: count(automatic.skipped),
        fallback_rate: rate(automatic.fallback_rate),
      },
      ...(feedback && {
        feedback: { chat: feedbackRates(feedback.chat), email: feedbackRates(feedback.email) },
      }),
    };
    if (
      result.resolved > result.chats ||
      result.takeovers > result.handoff_rate.numerator ||
      result.handoff_rate.denominator !== result.chats ||
      result.containment_rate.denominator !== result.resolved ||
      result.first_reply_time.samples > result.chats ||
      result.automatic.fallback_rate.denominator !== result.automatic.completed
    )
      throw new DashboardError('invalid_response');
    return result;
  } catch {
    throw new DashboardError('invalid_response');
  }
}
