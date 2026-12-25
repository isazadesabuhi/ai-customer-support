'use client';

import { useEffect, useState } from 'react';
import { AuthenticationError, getCurrentUser } from '@/lib/auth-api';
import { Dashboard, DashboardError, getDashboard } from '@/lib/dashboard-api';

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
    <section className="rounded-2xl bg-white p-5 ring-1 ring-slate-200 sm:p-6">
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
