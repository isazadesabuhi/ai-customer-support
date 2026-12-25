(() => {
  'use strict';

  const script = document.currentScript;
  const widgetId = script?.dataset.widget;
  if (!widgetId || !/^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i.test(widgetId)) return;
  const assetUrl = new URL(script.src);
  if (
    assetUrl.protocol !== 'https:' &&
    !(assetUrl.protocol === 'http:' && ['localhost', '127.0.0.1'].includes(assetUrl.hostname))
  )
    return;
  const api = new URL(`/api/chat/v1/${widgetId.toLowerCase()}/`, assetUrl);
  const hostId = `support-chat-${widgetId.toLowerCase()}`;

  function mount() {
    if (document.getElementById(hostId)) return;
    const host = document.createElement('div');
    host.id = hostId;
    const shadow = host.attachShadow({ mode: 'open' });
    document.body.append(host);

    function element(tag, text, attributes = {}) {
      const node = document.createElement(tag);
      if (text) node.textContent = text;
      for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
      return node;
    }

    const style = element('link', '', {
      rel: 'stylesheet',
      href: new URL('support-chat.css', assetUrl).href,
    });
    const launch = element('button', 'Chat with support', {
      class: 'launcher',
      type: 'button',
      'aria-expanded': 'false',
      'aria-controls': 'chat',
    });
    const panel = element('section', '', { id: 'chat', 'aria-labelledby': 'chat-title' });
    panel.hidden = true;
    const top = element('header');
    const title = element('h2', 'Support chat', { id: 'chat-title' });
    const close = element('button', 'Close', { type: 'button' });
    top.append(title, close);

    const transcript = element('ol', '', {
      'aria-label': 'Chat messages',
      role: 'log',
      'aria-live': 'polite',
      tabindex: '0',
    });
    const status = element('p', '', { class: 'status', role: 'status' });
    const identity = element('p', '', { class: 'identity', role: 'status' });
    const actions = element('div', '', { class: 'actions' });
    const connect = element('button', 'Connect', { type: 'button' });
    const refresh = element('button', 'Refresh messages', { type: 'button' });
    const end = element('button', 'End chat', { type: 'button' });
    actions.append(connect, refresh, end);

    const form = element('form');
    const label = element('label', 'Message', { for: 'chat-message' });
    const text = element('textarea', '', { id: 'chat-message', maxlength: '2000', required: '' });
    const send = element('button', 'Send', { type: 'submit' });
    form.append(label, text, send);

    const verification = element('details');
    const reference = element('p', '', { class: 'reference' });
    const proofForm = element('form');
    const proof = element('input', '', {
      id: 'chat-proof',
      type: 'password',
      autocomplete: 'off',
      maxlength: '43',
      required: '',
    });
    proofForm.append(
      element('label', 'Verification code', { for: 'chat-proof' }),
      proof,
      element('button', 'Verify', { type: 'submit' }),
    );
    verification.append(element('summary', 'Verify your identity'), reference, proofForm);
    panel.append(top, transcript, status, actions, form, identity, verification);
    shadow.append(style, launch, panel);

    let token = '';
    let cursor = '0';
    let pending = null;
    let busy = false;
    let verified = false;
    const shownIds = new Set();

    function controls() {
      const connected = Boolean(token);
      connect.hidden = connected;
      refresh.hidden = end.hidden = form.hidden = !connected;
      verification.hidden = !connected || verified;
      panel.setAttribute('aria-busy', String(busy));
      for (const control of [
        connect,
        refresh,
        end,
        text,
        send,
        proof,
        ...proofForm.querySelectorAll('button'),
      ]) {
        control.disabled = busy;
      }
      text.readOnly = pending !== null;
      send.textContent = pending ? 'Retry send' : 'Send';
    }

    function reset() {
      token = '';
      cursor = '0';
      pending = null;
      verified = false;
      identity.textContent = '';
      reference.textContent = '';
      text.value = proof.value = '';
      transcript.replaceChildren();
      shownIds.clear();
    }

    async function request(path, method = 'GET', data) {
      const headers = {};
      if (token) headers.Authorization = `Bearer ${token}`;
      if (data !== undefined) headers['Content-Type'] = 'application/json';
      const controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 12000);
      try {
        const response = await fetch(new URL(path, api), {
          method,
          headers,
          credentials: 'omit',
          cache: 'no-store',
          signal: controller.signal,
          body: data === undefined ? undefined : JSON.stringify(data),
        });
        if (response.status === 401) {
          reset();
          throw new Error('Your chat session expired. Connect to start a new chat.');
        }
        if (path === 'sessions/' && response.status === 404)
          throw new Error('Chat is unavailable on this site.');
        if (response.status === 429)
          throw new Error('Chat has reached its limit. Try again later.');
        if (response.status === 400 && path === 'verify/')
          throw new Error('This verification code is invalid or expired.');
        if (!response.ok) throw new Error('The chat request could not be completed.');
        return response.status === 204 ? null : await response.json();
      } finally {
        clearTimeout(timeout);
      }
    }

    function appendMessage(message) {
      if (typeof message?.content !== 'string' || typeof message.id !== 'string') return;
      if (shownIds.has(message.id)) return;
      shownIds.add(message.id);
      const row = element('li');
      row.append(
        element('strong', message.sender === 'customer' ? 'You' : 'Support'),
        element('p', message.content),
      );
      transcript.append(row);
      transcript.scrollTop = transcript.scrollHeight;
    }

    async function loadHistory() {
      for (let page = 0; page < 10; page += 1) {
        const result = await request(`messages/?after=${cursor}`);
        if (!Array.isArray(result?.results) || !/^\d{1,19}$/.test(result.cursor))
          throw new Error('Messages could not be read. Refresh to try again.');
        result.results.forEach(appendMessage);
        const previous = cursor;
        cursor = result.cursor;
        if (!result.has_more || previous === cursor) return;
      }
    }

    async function perform(action, fallback) {
      if (busy) return;
      busy = true;
      status.textContent = '';
      controls();
      try {
        await action();
      } catch (error) {
        status.textContent =
          error instanceof Error && error.name === 'Error' ? error.message : fallback;
      } finally {
        busy = false;
        controls();
      }
    }

    function openSession() {
      return perform(async () => {
        const result = await request('sessions/', 'POST', {});
        if (!/^[\w-]{43}$/.test(result?.token ?? '')) throw new Error('Chat could not connect.');
        token = result.token;
        if (typeof result.id === 'string') reference.textContent = `Chat reference ${result.id}`;
        await loadHistory();
      }, 'Could not connect. Check your connection and try again.');
    }

    function closePanel() {
      panel.hidden = true;
      launch.setAttribute('aria-expanded', 'false');
      launch.focus();
    }

    launch.addEventListener('click', () => {
      if (!panel.hidden) {
        closePanel();
        return;
      }
      panel.hidden = false;
      launch.setAttribute('aria-expanded', 'true');
      close.focus();
      if (!token) void openSession();
    });
    close.addEventListener('click', closePanel);
    panel.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') {
        event.stopPropagation();
        closePanel();
      }
    });
    connect.addEventListener('click', openSession);
    refresh.addEventListener(
      'click',
      () => void perform(loadHistory, 'Could not refresh messages.'),
    );
    end.addEventListener(
      'click',
      () =>
        void perform(async () => {
          await request('session/', 'DELETE');
          reset();
          status.textContent = 'Chat ended.';
        }, 'Could not end the session. Try again.'),
    );
    form.addEventListener('submit', (event) => {
      event.preventDefault();
      if (!token || busy || !text.value.trim()) return;
      void perform(async () => {
        pending ??= { client_id: globalThis.crypto.randomUUID(), text: text.value.trim() };
        const message = await request('messages/', 'POST', pending);
        appendMessage(message);
        pending = null;
        text.value = '';
        status.textContent = 'Message sent.';
      }, 'Send could not be confirmed. Retry to check the same message.');
    });
    proofForm.addEventListener('submit', (event) => {
      event.preventDefault();
      if (!token || busy) return;
      void perform(async () => {
        const result = await request('verify/', 'POST', { proof: proof.value.trim() });
        proof.value = '';
        verified = result?.verified === true;
        if (verified) identity.textContent = 'Identity verified.';
      }, 'Could not verify your identity. Try again.');
    });
    controls();
  }

  if (document.body) mount();
  else document.addEventListener('DOMContentLoaded', mount, { once: true });
})();
