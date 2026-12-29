import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { fireEvent, waitFor } from '@testing-library/dom';
import { afterEach, expect, test, vi } from 'vitest';

const widget = '023802f6-6b6d-40c5-bcc2-f78d7bf2daa6';
const service = 'https://support.example.test';
const token = 'w'.repeat(43);
const config = {
  title: '',
  welcome_text: '',
  supported_languages: ['en', 'fr'],
  default_language: 'en',
  accent_color: '#174e55',
};
const widgetScript = readFileSync(resolve('public', 'support-chat.js'), 'utf8');

function install() {
  const script = document.createElement('script');
  script.src = `${service}/support-chat.js`;
  script.dataset.widget = widget;
  const executing = vi.spyOn(document, 'currentScript', 'get').mockReturnValue(script);
  window.eval(widgetScript);
  executing.mockRestore();
  const shadow = document.getElementById(`support-chat-${widget}`)!.shadowRoot!;
  return shadow;
}

function json(data: unknown, status = 200) {
  return new Response(JSON.stringify(data), { status });
}

afterEach(() => {
  document.body.replaceChildren();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

test('lazy-mounts a scoped and keyboard-dismissable chat with cookie-free requests', async () => {
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(json(config))
    .mockResolvedValueOnce(json({ token }, 201))
    .mockResolvedValueOnce(json({ results: [], cursor: '0', has_more: false }));
  vi.stubGlobal('fetch', fetcher);
  const shadow = install();
  install();
  expect(document.querySelectorAll(`#support-chat-${widget}`)).toHaveLength(1);
  expect(fetcher).toHaveBeenCalledTimes(1);
  const launch = shadow.querySelector<HTMLButtonElement>('.launcher')!;
  fireEvent.click(launch);
  expect(shadow.activeElement).toBe(shadow.querySelector('header button'));
  await waitFor(() => expect(shadow.querySelector('textarea')).toBeEnabled());
  expect(fetcher.mock.calls.map(([url]) => url.href)).toEqual([
    `${service}/api/chat/v1/${widget}/config/`,
    `${service}/api/chat/v1/${widget}/sessions/`,
    `${service}/api/chat/v1/${widget}/messages/?after=0`,
  ]);
  expect(fetcher.mock.calls[1][1].credentials).toBe('omit');
  expect(fetcher.mock.calls[2][1].headers.Authorization).toBe(`Bearer ${token}`);
  fireEvent.keyDown(shadow.activeElement!, { key: 'Escape' });
  expect(launch).toHaveAttribute('aria-expanded', 'false');
  expect(shadow.activeElement).toBe(launch);
});

test('retries the same message identifier and renders markup as literal text', async () => {
  const message = '<img src=x onerror=alert(1)>';
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(json(config))
    .mockResolvedValueOnce(json({ token }, 201))
    .mockResolvedValueOnce(json({ results: [], cursor: '0', has_more: false }))
    .mockRejectedValueOnce(new TypeError('network unavailable'))
    .mockResolvedValueOnce(json({ id: 'public-message', sender: 'customer', content: message }));
  vi.stubGlobal('fetch', fetcher);
  const shadow = install();
  fireEvent.click(shadow.querySelector('.launcher')!);
  const field = shadow.querySelector('textarea')!;
  await waitFor(() => expect(field).toBeEnabled());
  fireEvent.input(field, { target: { value: message } });
  fireEvent.submit(shadow.querySelector('form')!);
  const retry = shadow.querySelector('form button')!;
  await waitFor(() => expect(retry).toHaveTextContent('Retry send'));
  expect(field).toHaveAttribute('readonly');
  fireEvent.submit(retry.closest('form')!);
  await waitFor(() =>
    expect(
      shadow.querySelector('[role="log"] ol > li[data-sender="customer"] p'),
    ).toHaveTextContent(message),
  );
  expect(shadow.querySelector('img')).toBeNull();
  expect(fetcher.mock.calls[3][1].body).toBe(fetcher.mock.calls[4][1].body);
});

test('gives a retryable disabled message and clears expired credentials', async () => {
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(json({}, 404))
    .mockResolvedValueOnce(json({}, 404))
    .mockResolvedValueOnce(json({ token }, 201))
    .mockResolvedValueOnce(json({}, 401));
  vi.stubGlobal('fetch', fetcher);
  const shadow = install();
  fireEvent.click(shadow.querySelector('.launcher')!);
  const status = shadow.querySelector('.status')!;
  await waitFor(() => expect(status).toHaveTextContent('Chat is unavailable on this site.'));
  const connect = shadow.querySelector('.actions button')!;
  fireEvent.click(connect);
  await waitFor(() => expect(status).toHaveTextContent(/session expired/));
  expect(connect).toBeEnabled();
  expect(shadow.querySelector('form')).toHaveAttribute('hidden');
});

test('removes private replies when the visitor is no longer verified', async () => {
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(json(config))
    .mockResolvedValueOnce(json({ token }, 201))
    .mockResolvedValueOnce(
      json({
        results: [{ id: 'private', sender: 'agent', content: 'Private order', private: true }],
        cursor: '1',
        has_more: false,
        verified: true,
      }),
    )
    .mockResolvedValueOnce(json({ results: [], cursor: '1', has_more: false, verified: false }));
  vi.stubGlobal('fetch', fetcher);
  const shadow = install();
  fireEvent.click(shadow.querySelector('.launcher')!);
  await waitFor(() => expect(shadow.querySelector('ol p')).toHaveTextContent('Private order'));
  fireEvent.click(shadow.querySelectorAll('.actions button')[1]);
  await waitFor(() => expect(shadow.querySelector('ol li')).toBeNull());
});

test('requests handoff and receives a staff reply through polling', async () => {
  vi.spyOn(document, 'hidden', 'get').mockReturnValue(false);
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(json(config))
    .mockResolvedValueOnce(json({ token }, 201))
    .mockResolvedValueOnce(
      json({
        results: [],
        cursor: '0',
        has_more: false,
        handoff: { state: 'bot', available: true },
      }),
    )
    .mockResolvedValueOnce(json({ state: 'waiting', available: false }))
    .mockResolvedValueOnce(
      json({
        results: [{ id: 'human-message', sender: 'agent', content: 'I can help.' }],
        cursor: '1',
        has_more: false,
        handoff: { state: 'human', available: false },
      }),
    );
  vi.stubGlobal('fetch', fetcher);
  const shadow = install();
  fireEvent.click(shadow.querySelector('.launcher')!);
  const handoff = shadow.querySelectorAll('.actions button')[3];
  await waitFor(() => expect(handoff).not.toHaveAttribute('hidden'));
  fireEvent.click(handoff);
  await waitFor(() =>
    expect(shadow.querySelector('.handoff-status')).toHaveTextContent('Waiting for an agent.'),
  );
  await waitFor(() => expect(shadow.querySelector('ol p')).toHaveTextContent('I can help.'), {
    timeout: 3500,
  });
  expect(shadow.querySelector('.handoff-status')).toHaveTextContent(
    'An agent is handling this chat.',
  );
  fireEvent.click(shadow.querySelector('header button')!);
});

test('offers and submits optional feedback after a resolved chat', async () => {
  const proof = 'p'.repeat(43);
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(json(config))
    .mockResolvedValueOnce(json({ token }, 201))
    .mockResolvedValueOnce(
      json({
        results: [],
        cursor: '0',
        has_more: false,
        handoff: { state: 'closed', available: false },
        feedback: { available: true, submitted: false },
      }),
    )
    .mockResolvedValueOnce(json({ proof }))
    .mockResolvedValueOnce(json({ submitted: true }, 201));
  vi.stubGlobal('fetch', fetcher);
  const shadow = install();
  fireEvent.click(shadow.querySelector('.launcher')!);
  const form = shadow.querySelector('.feedback')!;
  await waitFor(() => expect(form.querySelector('select')).toBeEnabled());
  expect(form).not.toHaveAttribute('hidden');
  fireEvent.change(form.querySelector('select')!, { target: { value: '4' } });
  fireEvent.submit(form);
  await waitFor(() =>
    expect(shadow.querySelector('section')).toHaveTextContent(
      'Thank you for sharing your feedback.',
    ),
  );
  expect(fetcher.mock.calls[3][0].pathname).toMatch(/feedback-token\/$/);
  expect(JSON.parse(fetcher.mock.calls[4][1].body)).toEqual({ proof, rating: 4, comment: '' });
  expect(form).toHaveAttribute('hidden');
});

test('applies plain-text branding and saves the widget language preference', async () => {
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(
      json({
        ...config,
        title: '<Store>',
        welcome_text: '<em>Bonjour</em>',
        default_language: 'fr',
        has_office_hours: true,
        office_open: false,
      }),
    )
    .mockResolvedValueOnce(json({ token, language: 'fr' }, 201))
    .mockResolvedValueOnce(json({ results: [], cursor: '0', has_more: false }))
    .mockResolvedValueOnce(json({ language: 'en' }));
  vi.stubGlobal('fetch', fetcher);
  const shadow = install();
  await waitFor(() => expect(shadow.querySelector('.launcher')).toHaveTextContent('<Store>'));
  fireEvent.click(shadow.querySelector('.launcher')!);
  await waitFor(() => expect(shadow.querySelector('form button')).toHaveTextContent('Envoyer'));
  await waitFor(() => expect(shadow.querySelector('select')).toBeEnabled());
  expect(shadow.querySelector('.welcome')).toHaveTextContent('<em>Bonjour</em>');
  expect(shadow.querySelector('em')).toBeNull();
  expect(shadow.querySelector('.office')).toHaveTextContent(/En dehors/);
  fireEvent.change(shadow.querySelector('select')!, { target: { value: 'en' } });
  await waitFor(() => expect(shadow.querySelector('form button')).toHaveTextContent('Send'));
  expect(fetcher.mock.calls[3][1].body).toBe(JSON.stringify({ language: 'en' }));
});
