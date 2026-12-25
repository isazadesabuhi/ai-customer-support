import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { fireEvent, waitFor } from '@testing-library/dom';
import { afterEach, expect, test, vi } from 'vitest';

const widget = '023802f6-6b6d-40c5-bcc2-f78d7bf2daa6';
const service = 'https://support.example.test';
const token = 'w'.repeat(43);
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
    .mockResolvedValueOnce(json({ token }, 201))
    .mockResolvedValueOnce(json({ results: [], cursor: '0', has_more: false }));
  vi.stubGlobal('fetch', fetcher);
  const shadow = install();
  install();
  expect(document.querySelectorAll(`#support-chat-${widget}`)).toHaveLength(1);
  expect(fetcher).not.toHaveBeenCalled();
  const launch = shadow.querySelector<HTMLButtonElement>('.launcher')!;
  fireEvent.click(launch);
  expect(shadow.activeElement).toBe(shadow.querySelector('header button'));
  await waitFor(() => expect(shadow.querySelector('textarea')).toBeEnabled());
  expect(fetcher.mock.calls.map(([url]) => url.href)).toEqual([
    `${service}/api/chat/v1/${widget}/sessions/`,
    `${service}/api/chat/v1/${widget}/messages/?after=0`,
  ]);
  expect(fetcher.mock.calls[0][1].credentials).toBe('omit');
  expect(fetcher.mock.calls[1][1].headers.Authorization).toBe(`Bearer ${token}`);
  fireEvent.keyDown(shadow.activeElement!, { key: 'Escape' });
  expect(launch).toHaveAttribute('aria-expanded', 'false');
  expect(shadow.activeElement).toBe(launch);
});

test('retries the same message identifier and renders markup as literal text', async () => {
  const message = '<img src=x onerror=alert(1)>';
  const fetcher = vi
    .fn()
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
  await waitFor(() => expect(shadow.querySelector('ol p')).toHaveTextContent(message));
  expect(shadow.querySelector('img')).toBeNull();
  expect(fetcher.mock.calls[2][1].body).toBe(fetcher.mock.calls[3][1].body);
});

test('gives a retryable disabled message and clears expired credentials', async () => {
  const fetcher = vi
    .fn()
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
