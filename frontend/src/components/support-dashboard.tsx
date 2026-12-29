'use client';

import { useEffect, useState } from 'react';
import { AuthenticationError, getCurrentUser } from '@/lib/auth-api';
import {
  type ChatAnalytics,
  type ChatReportDays,
  Dashboard,
  DashboardError,
  getChatAnalytics,
  getDashboard,
} from '@/lib/dashboard-api';

type State =
  | { status: 'loading' }
  | { status: 'denied' }
  | { status: 'unavailable' }
  | { status: 'ready'; data: Dashboard };

const number = new Intl.NumberFormat(undefined, { maximumFractionDigits: 3 });
const time = new Intl.DateTimeFormat(undefined, {
  dateStyle: 'medium',
  timeStyle: 'short',
  timeZone: 'UTC',
});

function durationLabel(value: { average_seconds: number | null; samples: number }): string {
  if (value.average_seconds === null) return 'No samples';
  const measure = `${number.format(value.average_seconds)} s`;
  return `${measure} (${number.format(value.samples)} ${value.samples === 1 ? 'sample' : 'samples'})`;
}

function MetricGroup({ title, metrics }: { title: string; metrics: [string, number | string][] }) {
  return (
    <section className="metric rounded-2xl bg-white p-5 ring-1 ring-slate-200 sm:p-6">
      <h3 className="text-lg font-semibold text-slate-950">{title}</h3>
      <dl className="mt-4 divide-y divide-slate-200">
        {metrics.map(([label, value]) => (
          <div className="flex items-baseline justify-between gap-4 py-2.5" key={label}>
            <dt className="text-sm text-slate-700">{label}</dt>
            <dd className="text-right font-semibold text-slate-950 tabular-nums">
              {typeof value === 'number' ? number.format(value) : value}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function rateLabel(value: ChatAnalytics['handoff_rate']): string {
  return value.percent === null
    ? 'No eligible records'
    : `${number.format(value.percent)}% (${number.format(value.numerator)} of ${number.format(value.denominator)})`;
}

export function ChatAnalyticsPanel({ onSessionExpired }: { onSessionExpired: () => void }) {
  const [days, setDays] = useState<ChatReportDays>(30);
  const [data, setData] = useState<ChatAnalytics>();
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);
  const feedback = data?.feedback;

  useEffect(() => {
    const controller = new AbortController();
    void getChatAnalytics(days, controller.signal)
      .then((result) => {
        if (!controller.signal.aborted) setData(result);
      })
      .catch(async (cause) => {
        if (controller.signal.aborted) return;
        if (cause instanceof DashboardError && cause.code === 'forbidden') {
          try {
            await getCurrentUser();
            if (!controller.signal.aborted) setError('You do not have chatbot analytics access.');
            return;
          } catch (sessionError) {
            if (controller.signal.aborted) return;
            if (
              sessionError instanceof AuthenticationError &&
              sessionError.code === 'unauthenticated'
            ) {
              onSessionExpired();
              return;
            }
          }
        }
        setError('Chatbot analytics are temporarily unavailable.');
      });
    return () => controller.abort();
  }, [days, onSessionExpired, retry]);

  return (
    <section className="space-y-4" aria-label="Chatbot analytics">
      <label className="block text-sm">
        Reporting period
        <select
          className="mt-1 block rounded-md border border-slate-400 px-3 py-2"
          value={days}
          onChange={(event) => {
            setData(undefined);
            setError('');
            setDays(Number(event.target.value) as ChatReportDays);
          }}
        >
          <option value="7">Last 7 days</option>
          <option value="30">Last 30 days</option>
          <option value="90">Last 90 days</option>
        </select>
      </label>
      {error && (
        <div>
          <p role="alert">{error}</p>
          <button
            type="button"
            className="mt-2 rounded border border-slate-400 px-3 py-2"
            onClick={() => {
              setError('');
              setRetry((value) => value + 1);
            }}
          >
            Retry analytics
          </button>
        </div>
      )}
      {!data && !error && <p role="status">Loading chatbot analytics…</p>}
      {data && (
        <>
          <p className="text-sm text-slate-700">
            {time.format(new Date(data.period.start))} to {time.format(new Date(data.period.end))}{' '}
            UTC
          </p>
          <div className="grid gap-4 lg:grid-cols-3">
            <MetricGroup
              title="Volume"
              metrics={[
                ['Visitor sessions started', data.sessions],
                ['Chats started', data.chats],
                ['Visitor messages', data.visitor_messages],
                ['Staff replies', data.staff_replies],
              ]}
            />
            <MetricGroup
              title="Resolution and handoff"
              metrics={[
                ['Resolved or closed chats', data.resolved],
                ['Chats that reached handoff', rateLabel(data.handoff_rate)],
                ['Human takeovers', data.takeovers],
                ['Resolved with bot reply and no handoff', rateLabel(data.containment_rate)],
                ['Average first substantive reply', durationLabel(data.first_reply_time)],
              ]}
            />
            <MetricGroup
              title="Automatic replies"
              metrics={[
                ['Pending jobs', data.automatic.pending],
                ['Completed jobs', data.automatic.completed],
                ['Skipped jobs', data.automatic.skipped],
                ['Fallback reply rate', rateLabel(data.automatic.fallback_rate)],
              ]}
            />
          </div>
          {feedback && (
            <section aria-label="Customer satisfaction" className="space-y-3">
              <h2 className="text-xl font-semibold">Customer satisfaction</h2>
              <div className="grid gap-4 sm:grid-cols-2">
                {(['chat', 'email'] as const).map((channel) => (
                  <MetricGroup
                    key={channel}
                    title={channel === 'chat' ? 'Chat feedback' : 'Email feedback'}
                    metrics={[
                      ['Response rate', rateLabel(feedback[channel].response_rate)],
                      ['CSAT (ratings of 4 or 5)', rateLabel(feedback[channel].csat)],
                    ]}
                  />
                ))}
              </div>
            </section>
          )}
        </>
      )}
    </section>
  );
}

export function SupportDashboard({ onSessionExpired }: { onSessionExpired: () => void }) {
  const [state, setState] = useState<State>({ status: 'loading' });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const request = new AbortController();
    async function load() {
      try {
        const data = await getDashboard(request.signal);
        if (!request.signal.aborted) setState({ status: 'ready', data });
      } catch (error) {
        if (request.signal.aborted) return;
        if (!(error instanceof DashboardError) || error.code !== 'forbidden') {
          setState({ status: 'unavailable' });
          return;
        }
        try {
          await getCurrentUser();
          if (!request.signal.aborted) setState({ status: 'denied' });
        } catch (sessionError) {
          if (request.signal.aborted) return;
          if (
            sessionError instanceof AuthenticationError &&
            sessionError.code === 'unauthenticated'
          ) {
            onSessionExpired();
          } else {
            setState({ status: 'unavailable' });
          }
        }
      }
    }
    void load();
    return () => request.abort();
  }, [attempt, onSessionExpired]);

  if (state.status === 'loading') {
    return (
      <p className="mt-6 text-slate-700" role="status">
        Loading dashboard…
      </p>
    );
  }
  if (state.status === 'denied') {
    return (
      <p className="mt-6 text-slate-700" role="alert">
        You do not have dashboard access.
      </p>
    );
  }
  if (state.status === 'unavailable') {
    return (
      <div className="mt-6 space-y-3">
        <p role="alert">Dashboard data is temporarily unavailable.</p>
        <button
          className="rounded-lg bg-teal-800 px-4 py-2 text-sm font-medium text-white hover:bg-teal-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
          onClick={() => {
            setState({ status: 'loading' });
            setAttempt((value) => value + 1);
          }}
          type="button"
        >
          Retry dashboard
        </button>
      </div>
    );
  }
  const { period, conversations, analysis, drafts } = state.data;
  const statusTotal =
    conversations.open + conversations.pending + conversations.resolved + conversations.closed;
  const empty =
    Object.values(conversations).every((count) => count === 0) &&
    analysis.succeeded === 0 &&
    analysis.failed === 0 &&
    drafts.approved === 0 &&
    drafts.rejected === 0;
  return (
    <section className="mt-6 space-y-4" aria-labelledby="metrics-heading">
      <div>
        <h2 className="text-xl font-semibold" id="metrics-heading">
          Workspace metrics
        </h2>
        <p className="mt-1 text-sm text-slate-700">
          Last 30 days · {time.format(new Date(period.start))} to{' '}
          {time.format(new Date(period.end))} UTC
        </p>
        {empty && (
          <p className="mt-2 text-sm text-slate-700" role="status">
            No recorded activity.
          </p>
        )}
      </div>
      <div className="distribution" aria-hidden="true">
        {(['open', 'pending', 'resolved', 'closed'] as const).map((status) => (
          <div key={status} data-status={status}>
            <span>{status}</span>
            <b>{number.format(conversations[status])}</b>
            <div>
              <div
                style={{
                  width: (100 * conversations[status]) / Math.max(1, statusTotal) + '%',
                }}
              />
            </div>
          </div>
        ))}
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <MetricGroup
          title="Conversations"
          metrics={[
            ['Created in period', conversations.created],
            ['Open now', conversations.open],
            ['Pending now', conversations.pending],
            ['Resolved now', conversations.resolved],
            ['Closed now', conversations.closed],
          ]}
        />
        <MetricGroup
          title="AI analysis jobs"
          metrics={[
            ['Succeeded', analysis.succeeded],
            ['Failed', analysis.failed],
            ['Draft withheld (of failed)', analysis.draft_withheld],
            ['Average processing time', durationLabel(analysis.processing_time)],
          ]}
        />
        <MetricGroup
          title="Draft reviews"
          metrics={[
            ['Approved', drafts.approved],
            ['Rejected', drafts.rejected],
            ['Average time to review', durationLabel(drafts.review_time)],
          ]}
        />
      </div>
    </section>
  );
}
