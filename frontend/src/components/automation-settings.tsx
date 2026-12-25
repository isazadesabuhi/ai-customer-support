'use client';

import { useEffect, useState } from 'react';
import {
  type AutomationSettings,
  automationSettings,
  routingCategories,
} from '@/lib/automation-api';

const toggles = [
  ['analyze_inbound', 'Analyze new email from enabled mailboxes'],
  ['draft_automatically', 'Generate drafts during automatic analysis'],
  ['escalate_high_urgency', 'Escalate tickets classified as high urgency'],
  ['require_distinct_sender', 'Require different people to approve and send an email'],
] as const;

export function AutomationSettingsPanel() {
  const [values, setValues] = useState<AutomationSettings>();
  const [busy, setBusy] = useState(true);
  const [status, setStatus] = useState('');
  const [error, setError] = useState('');

  async function load(save?: AutomationSettings) {
    setBusy(true);
    setStatus('');
    setError('');
    try {
      setValues(await automationSettings(save));
      if (save) setStatus('Automation settings saved.');
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Could not load automation settings.');
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    const timer = setTimeout(() => void load(), 0);
    return () => clearTimeout(timer);
  }, []);

  return (
    <section
      aria-label="Workspace automation settings"
      className="rounded-2xl bg-white p-6 shadow-sm ring-1 ring-slate-200"
    >
      {status && (
        <p role="status" className="mb-4 text-sm text-teal-900">
          {status}
        </p>
      )}
      {error && (
        <p role="alert" className="mb-4 text-sm text-rose-900">
          {error}
        </p>
      )}
      {!values && !error && <p role="status">Loading automation settings…</p>}
      {values && (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            if (!busy) void load(values);
          }}
          aria-busy={busy}
        >
          <fieldset disabled={busy} className="space-y-3">
            <legend className="mb-3 text-lg font-semibold">Analysis and approval</legend>
            {toggles.map(([key, label]) => (
              <label key={key} className="flex items-start gap-3 text-sm">
                <input
                  type="checkbox"
                  className="mt-0.5 size-4 accent-teal-800"
                  checked={values[key]}
                  onChange={(event) => setValues({ ...values, [key]: event.target.checked })}
                />
                {label}
              </label>
            ))}
            <p className="text-sm text-slate-600">
              Email replies always require an approved draft and an explicit send.
            </p>
          </fieldset>
          <fieldset disabled={busy} className="mt-6 space-y-3">
            <legend className="mb-3 text-lg font-semibold">Route unassigned tickets</legend>
            <label className="block text-sm">
              Category
              <select
                value={values.route_category}
                className="mt-1 block rounded-md border border-slate-400 px-3 py-2"
                onChange={(event) => {
                  const category = event.target.value as AutomationSettings['route_category'];
                  setValues({
                    ...values,
                    route_category: category,
                    route_assignee: category ? values.route_assignee : '',
                  });
                }}
              >
                <option value="">Routing disabled</option>
                {Object.entries(routingCategories).map(([key, label]) => (
                  <option key={key} value={key}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            {values.route_category && (
              <label className="block text-sm">
                Support username
                <input
                  required
                  maxLength={150}
                  value={values.route_assignee}
                  onChange={(event) => setValues({ ...values, route_assignee: event.target.value })}
                  className="mt-1 block w-full max-w-sm rounded-md border border-slate-400 px-3 py-2"
                />
              </label>
            )}
          </fieldset>
          <button
            type="submit"
            disabled={busy}
            className="mt-6 min-h-11 rounded-md bg-teal-800 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            Save automation settings
          </button>
        </form>
      )}
      {error && (
        <button
          type="button"
          disabled={busy}
          onClick={() => void load()}
          className="mt-3 min-h-11 rounded-md border border-slate-400 px-4 py-2 text-sm"
        >
          Reload settings
        </button>
      )}
    </section>
  );
}
