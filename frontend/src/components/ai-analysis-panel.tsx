'use client';

import { useEffect, useRef, useState } from 'react';
import { AuthenticationError, getCurrentUser } from '@/lib/auth-api';
import {
  AnalysisApiError,
  AnalysisJob,
  AnalysisLabels,
  getAnalysisJob,
  submitMessageAnalysis,
} from '@/lib/analysis-api';
import type { AutomaticAnalysis } from '@/lib/conversations-api';
import { DraftLanguage, draftLanguageLabel, isDraftLanguage } from '@/lib/support-languages';

type Props = {
  conversationId: string;
  messageId: string;
  messageOrdinal?: number;
  onSessionExpired: () => void;
  onAnalysisReady?: () => void;
  automatic?: AutomaticAnalysis;
};
type Phase =
  | 'idle'
  | 'submitting'
  | 'polling'
  | 'complete'
  | 'failed'
  | 'error'
  | 'expired'
  | 'denied'
  | 'existing';

const POLL_INTERVAL_MS = 1500;
const MAX_POLLS = 40;

function messageFor(code: string | null): string {
  if (code === 'draft_withheld')
    return 'Analysis completed, but a draft was withheld after safety review.';
  if (code === 'provider_unavailable' || code === 'timeout' || code === 'worker_timeout') {
    return 'Analysis could not be completed because the service is temporarily unavailable.';
  }
  return 'Analysis could not be completed. You can retry when the message is eligible.';
}

function Labels({
  analysis,
  draftLanguage,
}: {
  analysis: AnalysisLabels;
  draftLanguage?: DraftLanguage | null;
}) {
  return (
    <dl className="mt-3 grid gap-2 text-sm sm:grid-cols-3">
      <div>
        <dt className="font-medium text-slate-600">Category</dt>
        <dd>{analysis.category}</dd>
      </div>
      <div>
        <dt className="font-medium text-slate-600">Sentiment</dt>
        <dd>{analysis.sentiment}</dd>
      </div>
      <div>
        <dt className="font-medium text-slate-600">Urgency</dt>
        <dd>{analysis.urgency}</dd>
      </div>
      <div>
        <dt className="font-medium text-slate-600">Detected language</dt>
        <dd>
          {analysis.detected_language === 'und'
            ? 'Unknown'
            : draftLanguageLabel(analysis.detected_language)}
        </dd>
      </div>
      {draftLanguage !== undefined && (
        <div>
          <dt className="font-medium text-slate-600">Draft language</dt>
          <dd>{draftLanguageLabel(draftLanguage)}</dd>
        </div>
      )}
    </dl>
  );
}

export function AiAnalysisPanel({
  conversationId,
  messageId,
  messageOrdinal,
  onSessionExpired,
  onAnalysisReady,
  automatic,
}: Props) {
  const automaticJobId = automatic && 'job_id' in automatic ? automatic.job_id : undefined;
  const skipReason = automatic && 'reason' in automatic ? automatic.reason : undefined;
  const [phase, setPhase] = useState<Phase>(automaticJobId ? 'polling' : 'idle');
  const [followingAutomatic, setFollowingAutomatic] = useState(Boolean(automaticJobId));
  const [job, setJob] = useState<AnalysisJob | null>(null);
  const [existing, setExisting] = useState<AnalysisLabels | null>(null);
  const [error, setError] = useState('');
  const [pollAttempt, setPollAttempt] = useState(0);
  const [language, setLanguage] = useState<DraftLanguage | undefined>();
  const requestLock = useRef(false);
  const submissionController = useRef<AbortController | null>(null);
  const pollingJobId = job?.id ?? (followingAutomatic ? automaticJobId : undefined);
  const canRetryJob =
    phase === 'failed' &&
    (followingAutomatic ||
      ['provider_unavailable', 'timeout', 'worker_timeout', 'internal'].includes(
        job?.error_code ?? '',
      ));

  useEffect(() => {
    return () => {
      submissionController.current?.abort();
      submissionController.current = null;
      requestLock.current = false;
    };
  }, [conversationId, messageId]);

  useEffect(() => {
    if (phase !== 'polling' || !pollingJobId) return;
    const controller = new AbortController();
    let active = true;
    let attempts = 0;
    let timer: ReturnType<typeof setTimeout>;
    const poll = async () => {
      if (!active) return;
      if (attempts >= MAX_POLLS) {
        setError('Analysis is still processing. Retry checking its status.');
        setPhase('error');
        return;
      }
      attempts += 1;
      try {
        const next = await getAnalysisJob(
          conversationId,
          messageId,
          pollingJobId,
          controller.signal,
        );
        if (!active) return;
        setJob(next);
        if (next.status === 'succeeded') {
          setPhase('complete');
          onAnalysisReady?.();
        } else if (next.status === 'failed') setPhase('failed');
        else timer = setTimeout(poll, POLL_INTERVAL_MS);
      } catch (cause) {
        if (!active || (cause instanceof DOMException && cause.name === 'AbortError')) return;
        if (cause instanceof AnalysisApiError && cause.code === 'forbidden') {
          try {
            await getCurrentUser();
            if (active) setPhase('denied');
          } catch (sessionError) {
            if (!active) return;
            if (
              sessionError instanceof AuthenticationError &&
              sessionError.code === 'unauthenticated'
            ) {
              setPhase('expired');
              onSessionExpired();
            } else {
              setError('Could not verify access to this analysis. Retry checking its status.');
              setPhase('error');
            }
          }
          return;
        }
        setError(
          cause instanceof AnalysisApiError
            ? cause.message
            : 'Could not check analysis status. Retry.',
        );
        setPhase('error');
      }
    };
    timer = setTimeout(poll, POLL_INTERVAL_MS);
    return () => {
      active = false;
      controller.abort();
      clearTimeout(timer);
    };
  }, [
    conversationId,
    messageId,
    onAnalysisReady,
    onSessionExpired,
    phase,
    pollAttempt,
    pollingJobId,
  ]);

  async function startAnalysis() {
    if (requestLock.current) return;
    requestLock.current = true;
    const controller = new AbortController();
    submissionController.current = controller;
    setFollowingAutomatic(false);
    setPhase('submitting');
    setError('');
    setJob(null);
    setExisting(null);
    try {
      const result = await submitMessageAnalysis(
        conversationId,
        messageId,
        controller.signal,
        language,
      );
      if (controller.signal.aborted) return;
      if (result.kind === 'existing') {
        setExisting(result.analysis);
        setPhase('existing');
      } else {
        setJob(result.job);
        setPhase(
          result.job.status === 'failed'
            ? 'failed'
            : result.job.status === 'succeeded'
              ? 'complete'
              : 'polling',
        );
        if (result.job.status === 'succeeded') onAnalysisReady?.();
      }
    } catch (cause) {
      if (
        controller.signal.aborted ||
        (cause instanceof DOMException && cause.name === 'AbortError')
      )
        return;
      if (cause instanceof AnalysisApiError && cause.code === 'forbidden') {
        try {
          await getCurrentUser();
          if (controller.signal.aborted) return;
          setPhase('denied');
        } catch (sessionError) {
          if (controller.signal.aborted) return;
          if (
            sessionError instanceof AuthenticationError &&
            sessionError.code === 'unauthenticated'
          ) {
            setPhase('expired');
            onSessionExpired();
          } else {
            setError('Could not verify access. Retry the request.');
            setPhase('error');
          }
        }
      } else {
        setError(
          cause instanceof AnalysisApiError
            ? cause.message
            : 'Analysis could not be started. Retry explicitly.',
        );
        setPhase('error');
      }
    } finally {
      if (submissionController.current === controller) {
        submissionController.current = null;
        requestLock.current = false;
      }
    }
  }

  async function retryStatus() {
    if (pollingJobId) {
      setPhase('polling');
      setPollAttempt((value) => value + 1);
      setError('');
    } else await startAnalysis();
  }

  return (
    <section
      className="mt-4 rounded-lg border border-slate-200 bg-slate-50 p-4"
      aria-label={
        messageOrdinal
          ? `AI analysis for customer message ${messageOrdinal}`
          : 'AI message analysis'
      }
      aria-busy={phase === 'submitting' || phase === 'polling'}
    >
      <h4 className="font-semibold text-slate-900">AI analysis</h4>
      {phase === 'idle' && skipReason && (
        <p role="status" className="mt-2 text-sm">
          {
            {
              quota:
                'Automatic analysis reached its quota. Try manually when capacity is available.',
              unavailable: 'Automatic analysis was unavailable. You can try analyzing manually.',
              policy:
                'Automatic analysis is disabled by workspace settings. You can analyze manually.',
            }[skipReason]
          }
        </p>
      )}
      {(phase === 'idle' || canRetryJob || (phase === 'error' && !pollingJobId)) && (
        <label className="mt-2 flex w-fit flex-col text-sm font-medium text-slate-700">
          Reply language
          <select
            value={language ?? ''}
            onChange={(event) => {
              const value = event.target.value;
              setLanguage(isDraftLanguage(value) ? value : undefined);
            }}
            className="mt-1 min-h-11 rounded-md border border-slate-400 bg-white px-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
          >
            <option value="">Automatic</option>
            <option value="en">English</option>
            <option value="fr">French</option>
          </select>
        </label>
      )}
      {phase === 'idle' && (
        <button
          type="button"
          onClick={startAnalysis}
          aria-label={
            messageOrdinal ? `Analyze customer message ${messageOrdinal}` : 'Analyze message'
          }
          className="mt-2 min-h-11 rounded-md bg-teal-800 px-3 py-2 text-sm font-medium text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
        >
          Analyze message
        </button>
      )}
      {(phase === 'submitting' || phase === 'polling') && (
        <p role="status" className="mt-2 text-sm">
          {phase === 'submitting' ? 'Submitting analysis…' : 'Analysis is processing…'}
        </p>
      )}
      {phase === 'complete' && job?.analysis && (
        <>
          <p role="status" className="mt-2 text-sm">
            Analysis complete.{' '}
            {job.draft ? 'A draft is available for human review.' : 'No draft is available.'}
          </p>
          <Labels
            analysis={job.analysis}
            draftLanguage={job.draft ? (job.draft.language ?? null) : undefined}
          />
        </>
      )}
      {phase === 'existing' && existing && (
        <>
          <p role="status" className="mt-2 text-sm">
            Previously saved analysis. No new draft is available.
          </p>
          <Labels analysis={existing} />
        </>
      )}
      {phase === 'failed' && (
        <div role="alert" className="mt-2 text-sm text-rose-900">
          <p>{messageFor(job?.error_code ?? null)}</p>
          {canRetryJob && (
            <button
              type="button"
              onClick={startAnalysis}
              className="mt-2 rounded-md border border-rose-800 px-3 py-2 font-medium focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
            >
              Start a new analysis attempt
            </button>
          )}
        </div>
      )}
      {phase === 'expired' && (
        <p role="alert" className="mt-2 text-sm">
          Your session has expired. Sign in again.
        </p>
      )}
      {phase === 'denied' && (
        <p role="alert" className="mt-2 text-sm">
          Your account does not have access to this analysis.
        </p>
      )}
      {phase === 'error' && (
        <div role="alert" className="mt-2 text-sm">
          <p>{error}</p>
          <button
            type="button"
            onClick={retryStatus}
            className="mt-2 rounded-md border border-slate-400 px-3 py-2 font-medium focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
          >
            {pollingJobId ? 'Retry status check' : 'Retry analysis request'}
          </button>
        </div>
      )}
    </section>
  );
}
