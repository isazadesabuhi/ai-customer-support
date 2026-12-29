'use client';

import { useEffect, useState } from 'react';
import {
  createChatWidget,
  listChatWidgets,
  readChatWidget,
  updateChatWidget,
  type WidgetSettings,
} from '@/lib/chat-settings-api';
import type { DraftLanguage } from '@/lib/support-languages';

const languages = { en: 'English', fr: 'French' } as const;
const days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const entry = 'mt-1 block w-full rounded-md border border-slate-400 px-3 py-2';
const button =
  'min-h-11 rounded-md border border-teal-800 px-3 py-2 font-medium disabled:opacity-50';

export function ChatWidgetSettings() {
  const [widgets, setWidgets] = useState<WidgetSettings[]>([]);
  const [selected, setSelected] = useState<WidgetSettings>();
  const [origins, setOrigins] = useState('');
  const [busy, setBusy] = useState(true);
  const [page, setPage] = useState(1);
  const [hasNext, setHasNext] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  async function perform(action: () => Promise<void>) {
    setBusy(true);
    setMessage('');
    setError('');
    try {
      await action();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Widget settings are unavailable.');
    } finally {
      setBusy(false);
    }
  }

  async function loadList(nextPage: number) {
    const result = await listChatWidgets(nextPage);
    setWidgets(result.results);
    setPage(nextPage);
    setHasNext(Boolean(result.next));
  }

  function edit(widget: WidgetSettings) {
    setSelected(widget);
    setOrigins(widget.allowed_origins.join('\n'));
  }

  useEffect(() => {
    const timer = setTimeout(() => void perform(() => loadList(1)), 0);
    return () => clearTimeout(timer);
  }, []);

  function save() {
    if (!selected || busy) return;
    void perform(async () => {
      const result = await updateChatWidget({
        ...selected,
        allowed_origins: origins
          .split(/\r?\n/)
          .map((value) => value.trim())
          .filter(Boolean),
      });
      edit(result);
      setWidgets((items) => items.map((item) => (item.id === result.id ? result : item)));
      setMessage('Widget settings saved.');
    });
  }

  return (
    <section
      aria-label="Chatbot settings"
      className="space-y-4 rounded-2xl bg-white p-6 shadow-sm ring-1 ring-slate-200"
      aria-busy={busy}
    >
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          className={button}
          disabled={busy}
          onClick={() =>
            void perform(async () => {
              const widget = await createChatWidget();
              edit(widget);
              await loadList(page);
              setMessage('Widget created.');
            })
          }
        >
          New widget
        </button>
        <button
          type="button"
          className={button}
          disabled={busy}
          onClick={() =>
            void perform(async () => {
              await loadList(page);
              if (selected) edit(await readChatWidget(selected.id));
            })
          }
        >
          Reload settings
        </button>
      </div>
      {message && <p role="status">{message}</p>}
      {error && (
        <p role="alert" className="text-sm text-rose-900">
          {error}
        </p>
      )}
      {widgets.length > 0 && (
        <label className="block text-sm">
          Existing widgets
          <select
            className={entry}
            value={widgets.some(({ id }) => id === selected?.id) ? selected?.id : ''}
            disabled={busy}
            onChange={(event) => {
              const widget = widgets.find(({ id }) => id === event.target.value);
              if (widget) edit(widget);
            }}
          >
            <option value="">Select a widget</option>
            {widgets.map((widget) => (
              <option key={widget.id} value={widget.id}>
                {widget.title || widget.id}
              </option>
            ))}
          </select>
        </label>
      )}
      {(page > 1 || hasNext) && (
        <div className="flex gap-2">
          <button
            type="button"
            className={button}
            disabled={busy || page === 1}
            onClick={() => void perform(() => loadList(page - 1))}
          >
            Previous widgets
          </button>
          <button
            type="button"
            className={button}
            disabled={busy || !hasNext}
            onClick={() => void perform(() => loadList(page + 1))}
          >
            Next widgets
          </button>
        </div>
      )}
      {selected && (
        <div className="widget-layout">
          <aside className="preview" aria-label="Widget preview">
            <p className="eyebrow">Welcome preview</p>
            <div>
              <strong
                style={{
                  borderColor: /^#[0-9a-f]{6}$/i.test(selected.accent_color)
                    ? selected.accent_color
                    : undefined,
                }}
              >
                {selected.title || 'Support chat'}
              </strong>
              {selected.welcome_text && <p>{selected.welcome_text}</p>}
            </div>
          </aside>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              save();
            }}
          >
            <fieldset disabled={busy} className="grid gap-4 sm:grid-cols-2">
              <p className="break-all text-sm sm:col-span-2">
                Widget ID <code>{selected.id}</code>
              </p>
              <label className="text-sm">
                <input
                  type="checkbox"
                  className="mr-2"
                  checked={selected.enabled}
                  onChange={(event) => setSelected({ ...selected, enabled: event.target.checked })}
                />
                Enable widget
              </label>
              <label className="text-sm">
                <input
                  type="checkbox"
                  className="mr-2"
                  checked={selected.handoff_enabled}
                  onChange={(event) =>
                    setSelected({ ...selected, handoff_enabled: event.target.checked })
                  }
                />
                Allow human handoff
              </label>
              <label className="text-sm sm:col-span-2">
                <input
                  type="checkbox"
                  className="mr-2"
                  checked={selected.automated_replies}
                  onChange={(event) =>
                    setSelected({ ...selected, automated_replies: event.target.checked })
                  }
                />
                Allow automatic replies from approved knowledge
              </label>
              <label className="text-sm">
                Title
                <input
                  className={entry}
                  maxLength={60}
                  value={selected.title}
                  onChange={(event) => setSelected({ ...selected, title: event.target.value })}
                />
              </label>
              <label className="text-sm">
                Accent color
                <input
                  className={entry}
                  type="color"
                  value={selected.accent_color}
                  onChange={(event) =>
                    setSelected({ ...selected, accent_color: event.target.value })
                  }
                />
              </label>
              <label className="text-sm">
                Welcome message
                <textarea
                  className={entry}
                  maxLength={300}
                  value={selected.welcome_text}
                  onChange={(event) =>
                    setSelected({ ...selected, welcome_text: event.target.value })
                  }
                />
              </label>
              <label className="text-sm">
                Approved origins, one per line
                <textarea
                  className={entry}
                  value={origins}
                  onChange={(event) => setOrigins(event.target.value)}
                />
              </label>
              <label className="text-sm">
                Default language
                <select
                  className={entry}
                  value={selected.default_language}
                  onChange={(event) =>
                    setSelected({
                      ...selected,
                      default_language: event.target.value as DraftLanguage,
                    })
                  }
                >
                  {selected.supported_languages.map((code) => (
                    <option key={code} value={code}>
                      {languages[code]}
                    </option>
                  ))}
                </select>
              </label>
              <fieldset className="flex flex-wrap gap-3 text-sm">
                <legend>Available languages</legend>
                {Object.entries(languages).map(([code, name]) => (
                  <label key={code}>
                    <input
                      type="checkbox"
                      className="mr-1"
                      checked={selected.supported_languages.includes(code as DraftLanguage)}
                      disabled={code === selected.default_language}
                      onChange={(event) =>
                        setSelected({
                          ...selected,
                          supported_languages: event.target.checked
                            ? [...selected.supported_languages, code as DraftLanguage]
                            : selected.supported_languages.filter((language) => language !== code),
                        })
                      }
                    />
                    {name}
                  </label>
                ))}
              </fieldset>
              <fieldset className="flex flex-wrap gap-3 text-sm sm:col-span-2">
                <legend>Office days, leave empty for all hours</legend>
                {days.map((day, index) => (
                  <label key={day}>
                    <input
                      type="checkbox"
                      className="mr-1"
                      checked={selected.office_days.includes(index)}
                      onChange={(event) =>
                        setSelected({
                          ...selected,
                          office_days: event.target.checked
                            ? [...selected.office_days, index]
                            : selected.office_days.filter((value) => value !== index),
                        })
                      }
                    />
                    {day}
                  </label>
                ))}
              </fieldset>
              <label className="text-sm sm:col-span-2">
                Office timezone
                <input
                  className={entry}
                  required
                  maxLength={64}
                  value={selected.office_timezone}
                  onChange={(event) =>
                    setSelected({ ...selected, office_timezone: event.target.value })
                  }
                />
              </label>
              <label className="text-sm">
                Opens
                <input
                  className={entry}
                  type="time"
                  required
                  value={selected.office_start}
                  onChange={(event) =>
                    setSelected({ ...selected, office_start: event.target.value })
                  }
                />
              </label>
              <label className="text-sm">
                Closes
                <input
                  className={entry}
                  type="time"
                  required
                  value={selected.office_end}
                  onChange={(event) => setSelected({ ...selected, office_end: event.target.value })}
                />
              </label>
            </fieldset>
            <button
              type="submit"
              className={`${button} mt-5 bg-teal-800 text-white`}
              disabled={busy}
            >
              Save widget settings
            </button>
          </form>
        </div>
      )}
    </section>
  );
}
