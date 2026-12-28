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
  const french = {
    'Chat with support': 'Discuter avec le support',
    'Support chat': 'Assistance par chat',
    'Chat messages': 'Messages du chat',
    Close: 'Fermer',
    Connect: 'Se connecter',
    'Refresh messages': 'Actualiser les messages',
    'End chat': 'Terminer le chat',
    Send: 'Envoyer',
    'Retry send': 'Réessayer l’envoi',
    'Verification code': 'Code de vérification',
    Verify: 'Vérifier',
    'Verify your identity': 'Vérifier votre identité',
    'Chat reference': 'Référence du chat',
    'Identity verified.': 'Identité vérifiée.',
    'Message sent.': 'Message envoyé.',
    'Chat ended.': 'Chat terminé.',
    You: 'Vous',
    Support: 'Assistance',
    Sources: 'Sources',
    Language: 'Langue',
    'During support hours': 'Pendant les heures d’assistance',
    'Outside support hours': 'En dehors des heures d’assistance',
    'Your chat session expired. Connect to start a new chat.':
      'Votre session a expiré. Reconnectez-vous pour démarrer un nouveau chat.',
    'Chat is unavailable on this site.': 'Le chat est indisponible sur ce site.',
    'Chat has reached its limit. Try again later.':
      'La limite du chat est atteinte. Réessayez plus tard.',
    'This verification code is invalid or expired.':
      'Ce code de vérification est invalide ou expiré.',
    'The chat request could not be completed.': 'La demande de chat n’a pas abouti.',
    'Messages could not be read. Refresh to try again.':
      'Impossible de lire les messages. Actualisez pour réessayer.',
    'Chat could not connect.': 'Impossible de connecter le chat.',
    'Could not connect. Check your connection and try again.':
      'Vérifiez votre connexion et réessayez.',
    'Could not refresh messages.': 'Impossible d’actualiser les messages.',
    'Could not end the session. Try again.': 'Impossible de terminer la session. Réessayez.',
    'Send could not be confirmed. Retry to check the same message.':
      'Envoi non confirmé. Réessayez pour vérifier le même message.',
    'Could not verify your identity. Try again.':
      'Impossible de vérifier votre identité. Réessayez.',
    'Could not change language. Try again.': 'Impossible de changer la langue. Réessayez.',
    'Talk to an agent': 'Parler à un agent',
    'Waiting for an agent.': 'En attente d’un agent.',
    'An agent is handling this chat.': 'Un agent traite cette conversation.',
    'This chat is closed.': 'Cette conversation est terminée.',
    'An agent is unavailable right now.': 'Aucun agent n’est disponible pour le moment.',
    'Live updates are retrying.': 'Reconnexion pour actualiser les messages.',
    'How satisfied were you with your support?':
      'Dans quelle mesure êtes-vous satisfait de l’assistance ?',
    'Select a rating': 'Choisissez une note',
    '1 · Very dissatisfied': '1 · Très insatisfait',
    '2 · Dissatisfied': '2 · Insatisfait',
    '3 · Neutral': '3 · Neutre',
    '4 · Satisfied': '4 · Satisfait',
    '5 · Very satisfied': '5 · Très satisfait',
    'Comment (optional)': 'Commentaire (facultatif)',
    'Send feedback': 'Envoyer mon avis',
    'Thank you for sharing your feedback.': 'Merci pour votre avis.',
    'Could not confirm your feedback. Please try again.':
      'Impossible de confirmer votre avis. Veuillez réessayer.',
    'This feedback invitation is no longer available.':
      'Cette invitation à donner votre avis n’est plus disponible.',
  };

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
    const welcome = element('p', '', { class: 'welcome' });
    const office = element('p', '', { class: 'office' });
    const languageLabel = element('label', 'Language', { for: 'chat-language' });
    const languageSelect = element('select', '', { id: 'chat-language' });
    languageLabel.hidden = languageSelect.hidden = true;

    const messageLog = element('div', '', {
      'aria-label': 'Chat messages',
      role: 'log',
      'aria-live': 'polite',
    });
    const transcript = element('ol', '', { tabindex: '0' });
    messageLog.append(transcript);
    const status = element('p', '', { class: 'status', role: 'status' });
    const identity = element('p', '', { class: 'identity', role: 'status' });
    const handoffNotice = element('p', '', { class: 'handoff-status', role: 'status' });
    const actions = element('div', '', { class: 'actions' });
    const connect = element('button', 'Connect', { type: 'button' });
    const refresh = element('button', 'Refresh messages', { type: 'button' });
    const end = element('button', 'End chat', { type: 'button' });
    const handoff = element('button', 'Talk to an agent', { type: 'button' });
    actions.append(connect, refresh, end, handoff);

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
    const feedbackForm = element('form', '', {
      class: 'feedback',
      'aria-label': 'Customer feedback',
    });
    const ratingLabel = element('label', '', { for: 'chat-rating' });
    const rating = element('select', '', { id: 'chat-rating', required: '' });
    const commentLabel = element('label', '', { for: 'chat-comment' });
    const comment = element('textarea', '', { id: 'chat-comment', maxlength: '1000', rows: '2' });
    const sendFeedback = element('button', '', { type: 'submit' });
    const feedbackNotice = element('p', '', { role: 'status' });
    feedbackForm.append(ratingLabel, rating, commentLabel, comment, sendFeedback);
    panel.append(
      top,
      welcome,
      office,
      messageLog,
      status,
      actions,
      languageLabel,
      languageSelect,
      form,
      identity,
      handoffNotice,
      verification,
      feedbackForm,
      feedbackNotice,
    );
    shadow.append(style, launch, panel);

    let token = '';
    let cursor = '0';
    let pending = null;
    let busy = false;
    let verified = false;
    let language = 'en';
    let config = {};
    let delivery = { state: 'bot', available: false };
    let deliveryRevision = 0;
    let historyRequest;
    let pollTimer;
    let pollDelay = 2500;
    let retryDeadline = 0;
    let feedbackAvailable = false;
    let feedbackSubmitted = false;
    let feedbackProof;
    let feedbackRequest;
    const shownIds = new Set();
    const t = (value) => (language === 'fr' ? (french[value] ?? value) : value);

    function applyLanguage() {
      host.lang = language;
      launch.textContent = config.title || t('Chat with support');
      title.textContent = config.title || t('Support chat');
      close.textContent = t('Close');
      messageLog.setAttribute('aria-label', t('Chat messages'));
      connect.textContent = t('Connect');
      refresh.textContent = t('Refresh messages');
      end.textContent = t('End chat');
      handoff.textContent = t('Talk to an agent');
      languageLabel.textContent = t('Language');
      languageSelect.value = language;
      office.textContent = config.has_office_hours
        ? t(config.office_open ? 'During support hours' : 'Outside support hours')
        : '';
      verification.querySelector('summary').textContent = t('Verify your identity');
      proofForm.querySelector('label').textContent = t('Verification code');
      proofForm.querySelector('button').textContent = t('Verify');
      identity.textContent = verified ? t('Identity verified.') : '';
      ratingLabel.textContent = t('How satisfied were you with your support?');
      commentLabel.textContent = t('Comment (optional)');
      sendFeedback.textContent = t('Send feedback');
      const selectedRating = rating.value;
      rating.replaceChildren(
        ...[
          'Select a rating',
          '1 · Very dissatisfied',
          '2 · Dissatisfied',
          '3 · Neutral',
          '4 · Satisfied',
          '5 · Very satisfied',
        ].map((text, index) => element('option', t(text), { value: index ? String(index) : '' })),
      );
      rating.value = selectedRating;
    }

    function applyConfig(value) {
      if (!value || !Array.isArray(value.supported_languages)) return;
      config = value;
      languageSelect.replaceChildren();
      for (const code of value.supported_languages) {
        if (code === 'en' || code === 'fr') {
          languageSelect.append(
            element('option', code === 'fr' ? 'Français' : 'English', { value: code }),
          );
        }
      }
      languageLabel.hidden = languageSelect.hidden = languageSelect.options.length < 2;
      language = value.default_language === 'fr' ? 'fr' : 'en';
      welcome.textContent = typeof value.welcome_text === 'string' ? value.welcome_text : '';
      if (/^#[0-9a-f]{6}$/i.test(value.accent_color)) {
        const colors = value.accent_color
          .slice(1)
          .match(/../g)
          .map((part) => parseInt(part, 16) / 255)
          .map((part) => (part <= 0.04045 ? part / 12.92 : ((part + 0.055) / 1.055) ** 2.4));
        const luminance = 0.2126 * colors[0] + 0.7152 * colors[1] + 0.0722 * colors[2];
        host.style.setProperty('--chat-accent', value.accent_color);
        host.style.setProperty('--chat-accent-text', luminance > 0.179 ? '#000' : '#fff');
      }
      applyLanguage();
      controls();
    }

    function controls() {
      const connected = Boolean(token);
      connect.hidden = connected;
      refresh.hidden = end.hidden = !connected;
      form.hidden = !connected || delivery.state === 'closed';
      handoff.hidden = !connected || !delivery.available;
      feedbackForm.hidden = !connected || !feedbackAvailable || feedbackSubmitted;
      if (feedbackSubmitted) feedbackNotice.textContent = t('Thank you for sharing your feedback.');
      const notice = t(
        {
          waiting: 'Waiting for an agent.',
          human: 'An agent is handling this chat.',
          closed: 'This chat is closed.',
        }[delivery.state] || '',
      );
      if (handoffNotice.textContent !== notice) handoffNotice.textContent = notice;
      verification.hidden = !connected || verified;
      panel.setAttribute('aria-busy', String(busy));
      for (const control of [
        connect,
        refresh,
        end,
        handoff,
        text,
        send,
        proof,
        languageSelect,
        rating,
        comment,
        sendFeedback,
        ...proofForm.querySelectorAll('button'),
      ]) {
        control.disabled = busy;
      }
      text.readOnly = pending !== null;
      send.textContent = t(pending ? 'Retry send' : 'Send');
    }

    function reset() {
      token = '';
      clearTimeout(pollTimer);
      cursor = '0';
      pending = null;
      verified = false;
      delivery = { state: 'bot', available: false };
      deliveryRevision += 1;
      retryDeadline = 0;
      identity.textContent = '';
      feedbackNotice.textContent = '';
      comment.value = '';
      rating.value = '';
      feedbackAvailable = feedbackSubmitted = false;
      feedbackProof = feedbackRequest = undefined;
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
        if (response.status === 429) {
          const seconds = Number(response.headers.get('Retry-After'));
          if (seconds > 0 && seconds <= 60) retryDeadline = Date.now() + seconds * 1000;
          throw new Error('Chat has reached its limit. Try again later.');
        }
        if (response.status === 400 && path === 'verify/')
          throw new Error('This verification code is invalid or expired.');
        if (response.status === 409 && path === 'handoff/')
          throw new Error('An agent is unavailable right now.');
        if (response.status === 404 && path === 'feedback/') {
          feedbackProof = undefined;
          throw new Error('This feedback invitation is no longer available.');
        }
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
      row.dataset.sender = message.sender === 'customer' ? 'customer' : 'support';
      if (message.private === true) row.dataset.privateMessage = message.id;
      row.append(
        element('strong', t(message.sender === 'customer' ? 'You' : 'Support')),
        element('p', message.content),
      );
      if (Array.isArray(message.sources)) {
        const sources = message.sources.filter((source) => typeof source === 'string').slice(0, 3);
        if (sources.length)
          row.append(element('p', `${t('Sources')} · ${sources.join(', ')}`, { class: 'sources' }));
      }
      transcript.append(row);
      transcript.scrollTop = transcript.scrollHeight;
    }

    function updateHandoff(data) {
      if (data && ['bot', 'waiting', 'human', 'closed'].includes(data.state)) {
        delivery = { state: data.state, available: data.available === true };
        deliveryRevision += 1;
        controls();
      }
    }

    function ensureFeedbackToken() {
      if (feedbackProof) return Promise.resolve(feedbackProof);
      if (feedbackRequest) return feedbackRequest;
      const expectedToken = token;
      const pendingRequest = request('feedback-token/', 'POST', {})
        .then((result) => {
          if (
            token !== expectedToken ||
            !feedbackAvailable ||
            !/^[\w-]{43}$/.test(result?.proof ?? '')
          )
            throw new Error('Could not confirm your feedback. Please try again.');
          feedbackProof = result.proof;
          return feedbackProof;
        })
        .finally(() => {
          if (feedbackRequest === pendingRequest) feedbackRequest = undefined;
        });
      feedbackRequest = pendingRequest;
      return pendingRequest;
    }

    function updateFeedback(data) {
      const available = data?.available === true;
      const firstOffer = available && !feedbackAvailable;
      feedbackAvailable = available;
      feedbackSubmitted = data?.submitted === true || feedbackSubmitted;
      if (!available) feedbackProof = undefined;
      if (firstOffer && !feedbackSubmitted) void ensureFeedbackToken().catch(() => {});
      controls();
    }

    async function readHistory(expectedToken) {
      for (let page = 0; page < 10; page += 1) {
        const observedRevision = deliveryRevision;
        const result = await request(`messages/?after=${cursor}`);
        if (token !== expectedToken) return;
        if (!Array.isArray(result?.results) || !/^\d{1,19}$/.test(result.cursor))
          throw new Error('Messages could not be read. Refresh to try again.');
        if (deliveryRevision === observedRevision) updateHandoff(result.handoff);
        updateFeedback(result.feedback);
        if (typeof result.verified === 'boolean' && result.verified !== verified) {
          verified = result.verified;
          applyLanguage();
        }
        if (result.verified === false) {
          for (const row of transcript.querySelectorAll('[data-private-message]')) {
            shownIds.delete(row.dataset.privateMessage);
            row.remove();
          }
        }
        result.results.forEach(appendMessage);
        const previous = cursor;
        cursor = result.cursor;
        if (!result.has_more || previous === cursor) return;
      }
    }

    function loadHistory() {
      if (historyRequest?.token === token) return historyRequest.result;
      const request = { token, result: readHistory(token) };
      historyRequest = request;
      request.result = request.result.finally(() => {
        if (historyRequest === request) historyRequest = undefined;
      });
      return request.result;
    }

    function schedulePoll() {
      clearTimeout(pollTimer);
      if (!host.isConnected || !token || panel.hidden || document.hidden) return;
      pollTimer = setTimeout(
        async () => {
          if (!host.isConnected || !token || panel.hidden || document.hidden) return;
          if (!busy) {
            try {
              await loadHistory();
              if (pollDelay !== 2500) status.textContent = '';
              pollDelay = 2500;
            } catch (error) {
              status.textContent = token ? t('Live updates are retrying.') : t(error.message);
              pollDelay = Math.min(pollDelay * 2, 20000);
              controls();
            }
          }
          schedulePoll();
        },
        Math.max(delivery.state === 'closed' ? 10000 : pollDelay, retryDeadline - Date.now()),
      );
    }

    async function perform(action, fallback) {
      if (busy) return;
      busy = true;
      status.textContent = '';
      controls();
      try {
        await action();
      } catch (error) {
        status.textContent = t(
          error instanceof Error && error.name === 'Error' ? error.message : fallback,
        );
      } finally {
        busy = false;
        controls();
        schedulePoll();
      }
    }

    function openSession() {
      return perform(async () => {
        await configRequest;
        const result = await request('sessions/', 'POST', {});
        if (!/^[\w-]{43}$/.test(result?.token ?? '')) throw new Error('Chat could not connect.');
        token = result.token;
        if (result.language === 'en' || result.language === 'fr') language = result.language;
        applyLanguage();
        if (typeof result.id === 'string')
          reference.textContent = `${t('Chat reference')} ${result.id}`;
        await loadHistory();
      }, 'Could not connect. Check your connection and try again.');
    }

    function closePanel() {
      panel.hidden = true;
      clearTimeout(pollTimer);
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
      else schedulePoll();
    });
    close.addEventListener('click', closePanel);
    panel.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') {
        event.stopPropagation();
        closePanel();
      }
    });
    connect.addEventListener('click', openSession);
    document.addEventListener('visibilitychange', schedulePoll);
    handoff.addEventListener(
      'click',
      () =>
        void perform(async () => {
          updateHandoff(await request('handoff/', 'POST', {}));
        }, 'An agent is unavailable right now.'),
    );
    languageSelect.addEventListener('change', () => {
      const selected = languageSelect.value;
      if (!token) {
        languageSelect.value = language;
        return;
      }
      void perform(async () => {
        const result = await request('session/', 'PATCH', { language: selected });
        if (result.language === 'en' || result.language === 'fr') language = result.language;
        applyLanguage();
      }, 'Could not change language. Try again.').finally(() => {
        languageSelect.value = language;
      });
    });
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
          status.textContent = t('Chat ended.');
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
        status.textContent = t('Message sent.');
        void loadHistory().catch(() => {});
      }, 'Send could not be confirmed. Retry to check the same message.');
    });
    proofForm.addEventListener('submit', (event) => {
      event.preventDefault();
      if (!token || busy) return;
      void perform(async () => {
        const result = await request('verify/', 'POST', { proof: proof.value.trim() });
        proof.value = '';
        verified = result?.verified === true;
        if (verified) identity.textContent = t('Identity verified.');
      }, 'Could not verify your identity. Try again.');
    });
    controls();
    feedbackForm.addEventListener('submit', (event) => {
      event.preventDefault();
      if (!feedbackAvailable || feedbackSubmitted || !rating.value || busy) return;
      void perform(async () => {
        const proof = await ensureFeedbackToken();
        await request('feedback/', 'POST', {
          proof,
          rating: Number(rating.value),
          comment: comment.value,
        });
        feedbackProof = undefined;
        feedbackSubmitted = true;
        comment.value = '';
      }, 'Could not confirm your feedback. Please try again.');
    });
    applyLanguage();
    const configRequest = request('config/')
      .then(applyConfig)
      .catch(() => {});
  }

  if (document.body) mount();
  else document.addEventListener('DOMContentLoaded', mount, { once: true });
})();
