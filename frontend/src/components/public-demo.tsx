'use client';
import { Brand } from '@/components/identity';

import { useState } from 'react';

type DemoMessage = { sender: 'Customer' | 'Support agent'; text: string };
type DemoScenario = {
  id: string;
  subject: string;
  category: string;
  sentiment: string;
  urgency: string;
  messages: DemoMessage[];
  draft: string;
};

const SCENARIOS: DemoScenario[] = [
  {
    id: 'delivery',
    subject: 'A delayed keyboard delivery',
    category: 'shipping',
    sentiment: 'negative',
    urgency: 'normal',
    messages: [
      {
        sender: 'Customer',
        text: 'I’m frustrated that my keyboard has not arrived yet. Could you check the delivery?',
      },
      {
        sender: 'Support agent',
        text: 'Thanks for letting us know. We can look into this with your order reference.',
      },
    ],
    draft:
      'Hello, I’m sorry your keyboard has not arrived as expected. Could you share your order reference so our team can check the delivery status?',
  },
  {
    id: 'refund',
    subject: 'Checking on a return refund',
    category: 'refund',
    sentiment: 'neutral',
    urgency: 'normal',
    messages: [
      {
        sender: 'Customer',
        text: 'I returned a pair of headphones last week. When should I expect an update?',
      },
    ],
    draft:
      'Hello, thanks for contacting us. Could you share your order reference so a support agent can check the return and refund status?',
  },
  {
    id: 'compatibility',
    subject: 'Keyboard compatibility question',
    category: 'product',
    sentiment: 'positive',
    urgency: 'low',
    messages: [
      {
        sender: 'Customer',
        text: 'Your product range looks great. Does the wireless keyboard work with Linux?',
      },
      {
        sender: 'Support agent',
        text: 'Thanks for your interest. Compatibility can depend on the exact model.',
      },
    ],
    draft:
      'Hello, thank you for your interest. Could you tell us which keyboard model you are considering? We can then check its compatibility information.',
  },
];

type DraftState = {
  scenarioId: string;
  text: string;
  savedText: string;
  review: 'pending' | 'approved' | 'rejected';
};

function initialDraft(scenario: DemoScenario): DraftState {
  return {
    scenarioId: scenario.id,
    text: scenario.draft,
    savedText: scenario.draft,
    review: 'pending',
  };
}

export function PublicDemo() {
  const [selectedId, setSelectedId] = useState(SCENARIOS[0].id);
  const [draft, setDraft] = useState(() => initialDraft(SCENARIOS[0]));
  const [notice, setNotice] = useState('');
  const selected = SCENARIOS.find((scenario) => scenario.id === selectedId) ?? SCENARIOS[0];
  const dirty = draft.scenarioId !== selected.id || draft.text !== draft.savedText;
  const canReview = !dirty && draft.text.trim().length > 0 && draft.review === 'pending';

  function chooseScenario(scenario: DemoScenario) {
    if (scenario.id === selectedId) return;
    setSelectedId(scenario.id);
    setDraft(initialDraft(scenario));
    setNotice('');
  }

  function saveDraft() {
    if (!draft.text.trim() || draft.review !== 'pending') return;
    setDraft((current) => ({ ...current, savedText: current.text }));
    setNotice('Demo draft saved in this page only.');
  }

  function discardDraft() {
    setDraft((current) => ({ ...current, text: current.savedText }));
    setNotice('Unsaved demo edits discarded.');
  }

  function decide(review: 'approved' | 'rejected') {
    if (!canReview) return;
    setDraft((current) => ({ ...current, review }));
    setNotice(
      review === 'approved'
        ? 'Demo approval recorded in this page only.'
        : 'Demo rejection recorded in this page only.',
    );
  }

  return (
    <main className="demo mx-auto min-h-screen max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      <header className="max-w-3xl">
        <Brand />
        <h1 className="mt-2 text-3xl font-semibold tracking-tight sm:text-4xl">
          Support workflow demo
        </h1>
        <div className="mt-5 rounded-xl border-2 border-amber-500 bg-amber-50 p-4 text-amber-950">
          <p className="font-semibold">Interactive demo — all AI results are simulated.</p>
          <p className="mt-1 text-sm">
            This page uses fictional examples and makes no AI or backend requests. Changes reset
            when you reload. Nothing is saved to a database and no customer message is sent.
          </p>
        </div>
      </header>

      <div className="mt-8 grid gap-6 lg:grid-cols-[minmax(16rem,0.8fr)_minmax(0,1.6fr)]">
        <nav
          aria-labelledby="demo-list-heading"
          className="rounded-2xl bg-white p-5 shadow-sm ring-1 ring-slate-200"
        >
          <h2 id="demo-list-heading" className="text-xl font-semibold">
            Fictional conversations
          </h2>
          <ul className="mt-4 space-y-2">
            {SCENARIOS.map((scenario) => (
              <li key={scenario.id}>
                <button
                  aria-current={scenario.id === selected.id ? 'true' : undefined}
                  className="w-full rounded-lg border border-slate-500 p-3 text-left hover:border-teal-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 aria-current:border-teal-800 aria-current:bg-teal-50"
                  onClick={() => chooseScenario(scenario)}
                  type="button"
                >
                  <span className="block font-medium">{scenario.subject}</span>
                  <span className="mt-1 block text-sm capitalize text-slate-600">
                    {scenario.category}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </nav>

        <section aria-labelledby="conversation-heading" className="min-w-0 space-y-6">
          <div className="rounded-2xl bg-white p-5 shadow-sm ring-1 ring-slate-200 sm:p-7">
            <h2 id="conversation-heading" className="text-2xl font-semibold">
              {selected.subject}
            </h2>
            <ol aria-label="Fictional message history" className="mt-5 space-y-4">
              {selected.messages.map((message, index) => (
                <li className="rounded-lg bg-slate-50 p-4" key={`${selected.id}-${index}`}>
                  <p className="text-sm font-semibold text-slate-700">
                    {message.sender} · fictional
                  </p>
                  <p className="mt-1 whitespace-pre-wrap break-words">{message.text}</p>
                </li>
              ))}
            </ol>
          </div>

          <section
            aria-labelledby="analysis-heading"
            className="rounded-2xl border border-sky-200 bg-sky-50 p-5 sm:p-7"
          >
            <h2 id="analysis-heading" className="text-xl font-semibold">
              Simulated AI analysis
            </h2>
            <p className="mt-1 text-sm text-slate-700">
              Illustrative labels only; they were not generated by a model.
            </p>
            <dl className="mt-4 grid gap-3 sm:grid-cols-3">
              {[
                ['Category', selected.category],
                ['Sentiment', selected.sentiment],
                ['Urgency', selected.urgency],
              ].map(([label, value]) => (
                <div className="rounded-lg bg-white p-3" key={label}>
                  <dt className="text-sm text-slate-600">{label}</dt>
                  <dd className="mt-1 font-semibold capitalize">{value}</dd>
                </div>
              ))}
            </dl>
          </section>

          <section
            aria-labelledby="draft-heading"
            className="rounded-2xl bg-white p-5 shadow-sm ring-1 ring-slate-200 sm:p-7"
          >
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 id="draft-heading" className="text-xl font-semibold">
                  Simulated response draft
                </h2>
                <p className="mt-1 text-sm text-slate-600">
                  Review state: <span className="font-semibold capitalize">{draft.review}</span> ·
                  demo only
                </p>
              </div>
              <span className="rounded-full bg-amber-100 px-3 py-1 text-sm font-semibold text-amber-950">
                Not sent
              </span>
            </div>
            <label className="mt-4 block text-sm font-medium" htmlFor="demo-draft">
              Edit the fictional draft
            </label>
            <textarea
              className="mt-1 min-h-32 w-full rounded-lg border border-slate-500 px-3 py-2 leading-relaxed focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 disabled:bg-slate-100"
              disabled={draft.review !== 'pending'}
              id="demo-draft"
              onChange={(event) =>
                setDraft((current) => ({ ...current, text: event.target.value }))
              }
              value={draft.text}
            />
            <div className="mt-3 flex flex-wrap gap-2">
              <button
                className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 disabled:cursor-not-allowed disabled:opacity-50"
                disabled={!dirty || !draft.text.trim() || draft.review !== 'pending'}
                onClick={saveDraft}
                type="button"
              >
                Save demo edit
              </button>
              <button
                className="rounded-lg border border-slate-500 px-4 py-2 text-sm font-medium hover:bg-slate-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 disabled:cursor-not-allowed disabled:opacity-50"
                disabled={!dirty || draft.review !== 'pending'}
                onClick={discardDraft}
                type="button"
              >
                Discard edit
              </button>
              <button
                className="rounded-lg bg-emerald-800 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 disabled:cursor-not-allowed disabled:opacity-50"
                disabled={!canReview}
                onClick={() => decide('approved')}
                type="button"
              >
                Simulate approval
              </button>
              <button
                className="rounded-lg bg-rose-800 px-4 py-2 text-sm font-medium text-white hover:bg-rose-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 disabled:cursor-not-allowed disabled:opacity-50"
                disabled={!canReview}
                onClick={() => decide('rejected')}
                type="button"
              >
                Simulate rejection
              </button>
            </div>
            {dirty && (
              <p className="mt-3 text-sm text-amber-900" role="status">
                Save or discard your unsaved edit before reviewing this draft.
              </p>
            )}
            {notice && (
              <p className="mt-3 text-sm text-slate-700" role="status">
                {notice}
              </p>
            )}
            <p className="mt-4 border-t border-slate-200 pt-4 text-sm text-slate-600">
              All actions are temporary demonstrations. A real support agent must review real
              drafts; this demo cannot approve a production response or contact a customer.
            </p>
          </section>
        </section>
      </div>
    </main>
  );
}
