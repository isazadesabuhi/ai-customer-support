import AxeBuilder from '@axe-core/playwright';
import { expect, Page, test } from '@playwright/test';

const api = '/api';
const conversationId = '27a8754e-3156-46c9-b205-21e18fe8a42a';
const customerId = '8725e411-b684-49a2-82bf-c6f8228d5cd2';
const messageId = '37a8754e-3156-46c9-b205-21e18fe8a42a';
const jobId = '57a8754e-3156-46c9-b205-21e18fe8a42a';
const analysisId = '67a8754e-3156-46c9-b205-21e18fe8a42a';
const draftId = '47a8754e-3156-46c9-b205-21e18fe8a42a';
const timestamp = '2026-03-01T10:00:00Z';
const longSubject = 'CompatibilityQuestion'.repeat(12);

type MockState = {
  session: boolean;
  loginFailure: boolean;
  analysisSubmissions: number;
  draft: Record<string, unknown> | null;
  conversationFailure: boolean;
};

function json(body: unknown, status = 200) {
  return { status, contentType: 'application/json', body: JSON.stringify(body) };
}

async function installApi(page: Page, state: MockState) {
  await page.route('**/api/**', async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname;
    const method = request.method();

    if (path === `${api}/auth/csrf/` && method === 'GET') {
      await route.fulfill(json({ csrfToken: 'synthetic-csrf-token' }));
    } else if (path === `${api}/auth/login/` && method === 'POST') {
      if (state.loginFailure) {
        await route.fulfill(json({ detail: 'Invalid username or password.' }, 400));
      } else {
        state.session = true;
        await route.fulfill(
          json({
            id: 7,
            username: 'synthetic-agent',
            role: 'support_agent',
            is_authenticated: true,
          }),
        );
      }
    } else if (path === `${api}/auth/me/` && method === 'GET') {
      await route.fulfill(
        state.session
          ? json({
              id: 7,
              username: 'synthetic-agent',
              role: 'support_agent',
              permissions: [
                'support.view_conversation',
                'support.view_draftresponse',
                'support.change_draftresponse',
                'support.review_draftresponse',
              ],
            })
          : json({ detail: 'Unauthenticated.' }, 403),
      );
    } else if (path === `${api}/auth/logout/` && method === 'POST') {
      state.session = false;
      await route.fulfill({ status: 204, body: '' });
    } else if (path === `${api}/conversations/` && method === 'GET') {
      const pageNumber = Number(url.searchParams.get('page') ?? '1');
      await route.fulfill(
        json({
          count: 21,
          next: pageNumber === 1 ? `${api}/conversations/?page=2` : null,
          previous: pageNumber > 1 ? `${api}/conversations/?page=1` : null,
          results: [
            {
              id: conversationId,
              subject: longSubject,
              status: 'open',
              customer: { id: customerId, name: 'Fictional Customer', email: 'demo@example.test' },
              created_at: timestamp,
              updated_at: timestamp,
            },
          ],
        }),
      );
    } else if (path === `${api}/conversations/${conversationId}/` && method === 'GET') {
      if (state.conversationFailure) {
        await route.fulfill(json({ detail: 'Synthetic unavailable response.' }, 503));
      } else {
        await route.fulfill(
          json({
            id: conversationId,
            subject: longSubject,
            status: 'open',
            customer: { id: customerId, name: 'Fictional Customer', email: 'demo@example.test' },
            created_at: timestamp,
            updated_at: timestamp,
          }),
        );
      }
    } else if (path === `${api}/conversations/${conversationId}/messages/` && method === 'GET') {
      await route.fulfill(
        json({
          count: 1,
          next: null,
          previous: null,
          results: [
            {
              id: messageId,
              sender: 'customer',
              content: `My package has not arrived. Please check this before tomorrow. ${'Order details '.repeat(16)}`,
              created_at: timestamp,
            },
          ],
        }),
      );
    } else if (
      path === `${api}/conversations/${conversationId}/messages/${messageId}/drafts/` &&
      method === 'GET'
    ) {
      await route.fulfill(
        json({
          count: state.draft ? 1 : 0,
          next: null,
          previous: null,
          results: state.draft ? [state.draft] : [],
        }),
      );
    } else if (
      path === `${api}/conversations/${conversationId}/messages/${messageId}/analysis/` &&
      method === 'POST'
    ) {
      state.analysisSubmissions += 1;
      await route.fulfill(
        json(
          {
            id: jobId,
            status: 'queued',
            created_at: timestamp,
            started_at: null,
            finished_at: null,
            error_code: null,
            analysis: null,
            draft: null,
          },
          202,
        ),
      );
    } else if (
      path ===
        `${api}/conversations/${conversationId}/messages/${messageId}/analysis/jobs/${jobId}/` &&
      method === 'GET'
    ) {
      state.draft ??= {
        id: draftId,
        message_id: messageId,
        text: 'Hello, could you share your order reference so we can investigate?',
        status: 'pending',
        requires_human_review: true,
        created_at: timestamp,
        updated_at: timestamp,
        reviewed_by_id: null,
        reviewed_at: null,
      };
      await route.fulfill(
        json({
          id: jobId,
          status: 'succeeded',
          created_at: timestamp,
          started_at: timestamp,
          finished_at: timestamp,
          error_code: null,
          analysis: {
            id: analysisId,
            message_id: messageId,
            category: 'shipping',
            sentiment: 'neutral',
            urgency: 'high',
            confidence: null,
          },
          draft: {
            id: draftId,
            text: state.draft.text,
            status: 'pending',
            requires_human_review: true,
          },
        }),
      );
    } else if (
      path === `${api}/conversations/${conversationId}/messages/${messageId}/drafts/${draftId}/` &&
      method === 'PATCH'
    ) {
      const body = request.postDataJSON() as { text: string };
      state.draft = { ...state.draft, text: body.text, updated_at: '2026-03-01T10:01:00Z' };
      await route.fulfill(json(state.draft));
    } else if (
      path ===
        `${api}/conversations/${conversationId}/messages/${messageId}/drafts/${draftId}/review/` &&
      method === 'POST'
    ) {
      const body = request.postDataJSON() as { decision: 'approved' | 'rejected' };
      state.draft = {
        ...state.draft,
        status: body.decision,
        requires_human_review: false,
        reviewed_by_id: 7,
        reviewed_at: '2026-03-01T10:02:00Z',
        updated_at: '2026-03-01T10:02:00Z',
      };
      await route.fulfill(json(state.draft));
    } else {
      await route.fulfill(json({ detail: 'Unexpected synthetic API request.' }, 404));
    }
  });
}

function newState(overrides: Partial<MockState> = {}): MockState {
  return {
    session: false,
    loginFailure: false,
    analysisSubmissions: 0,
    draft: null,
    conversationFailure: false,
    ...overrides,
  };
}

async function signInWithKeyboard(page: Page) {
  await expect(page.getByLabel('Username')).toBeVisible();
  await page.keyboard.press('Tab');
  await expect(page.getByLabel('Username')).toBeFocused();
  await page.keyboard.type('synthetic-agent');
  await page.keyboard.press('Tab');
  await expect(page.getByLabel('Password')).toBeFocused();
  await page.keyboard.type('synthetic-password');
  await page.keyboard.press('Tab');
  await expect(page.getByRole('button', { name: 'Sign in' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { name: 'Conversations' })).toBeVisible();
}

async function axeScan(page: Page, name: string) {
  const results = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'])
    .analyze();
  console.info(`${name}: axe found ${results.violations.length} violations.`);
  expect(
    results.violations,
    `${name}: ${JSON.stringify(
      results.violations.map(({ id, impact, nodes }) => ({
        id,
        impact,
        nodes: nodes.map((node) => ({ target: node.target, summary: node.failureSummary })),
      })),
      null,
      2,
    )}`,
  ).toEqual([]);
}

test('axe scans sign-in, inbox, detail, draft review, and the simulated demo', async ({ page }) => {
  const state = newState();
  await installApi(page, state);
  await page.goto('/');
  await expect(page.getByLabel('Username')).toBeVisible();
  await axeScan(page, 'sign-in');
  await signInWithKeyboard(page);
  await axeScan(page, 'inbox');

  await page.getByLabel('Filter by status').selectOption('open');
  await page.getByRole('link', { name: longSubject }).click();
  await expect(page.getByRole('heading', { name: longSubject })).toBeVisible();
  await axeScan(page, 'conversation detail');
  await page.getByRole('button', { name: 'Analyze message 1' }).click();
  await expect(
    page.getByText('Analysis complete. A draft is available for human review.'),
  ).toBeVisible({ timeout: 10_000 });
  await expect(page.getByRole('textbox', { name: 'Draft text' })).toBeVisible();
  await axeScan(page, 'analysis and draft review');

  await page.goto('/demo');
  await expect(page.getByRole('heading', { name: 'Support workflow demo' })).toBeVisible();
  await axeScan(page, 'simulated demo');
});

test('completes sign-in, filtering, pagination, analysis, draft edit/save/discard/review, and logout by keyboard', async ({
  page,
}) => {
  const state = newState();
  await installApi(page, state);
  await page.goto('/');
  await signInWithKeyboard(page);

  await page.keyboard.press('Tab');
  await expect(page.getByLabel('Filter by status')).toBeFocused();
  await page.keyboard.press('ArrowDown');
  await expect(page.getByLabel('Filter by status')).toHaveValue('open');
  await expect(page.getByRole('link', { name: longSubject })).toBeVisible();

  await expect(page.getByLabel('Filter by status')).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(page.getByRole('link', { name: longSubject })).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(page.getByRole('button', { name: 'Next page' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.getByText('Page 2')).toBeVisible();
  await expect(page.getByText('Showing 21–21 of 21')).toBeFocused();
  await page.keyboard.press('Shift+Tab');
  await expect(page.getByRole('link', { name: longSubject })).toBeFocused();
  await page.keyboard.press('Enter');

  await expect(page.getByRole('heading', { name: longSubject })).toBeVisible();
  await expect(page.getByRole('heading', { name: longSubject })).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(page.getByRole('link', { name: 'Return to conversations' }).nth(1)).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(page.getByRole('button', { name: 'Analyze message 1' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.getByText('Analysis is processing…')).toBeVisible();
  await expect(
    page.getByRole('region', { name: 'AI analysis for customer message 1' }),
  ).toHaveAttribute('aria-busy', 'true');
  const completion = page.getByText('Analysis complete. A draft is available for human review.');
  await expect(completion).toBeVisible({ timeout: 10_000 });
  await expect(completion).toBeFocused();
  await expect(page.getByRole('textbox', { name: 'Draft text' })).toBeVisible();
  expect(state.analysisSubmissions).toBe(1);

  await page.keyboard.press('Tab');
  await expect(page.getByRole('textbox', { name: 'Draft text' })).toBeFocused();
  await page.keyboard.press('Control+A');
  await page.keyboard.type('Edited and saved draft.');
  await page.keyboard.press('Tab');
  await expect(page.getByRole('button', { name: 'Save draft' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('status').filter({ hasText: 'Draft saved.' })).toBeVisible();

  await page.keyboard.press('Shift+Tab');
  await expect(page.getByRole('textbox', { name: 'Draft text' })).toBeFocused();
  await page.keyboard.press('Control+A');
  await page.keyboard.type('Unsaved version that must be discarded.');
  await page.keyboard.press('Tab');
  await page.keyboard.press('Tab');
  await expect(page.getByRole('button', { name: 'Discard edits' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('textbox', { name: 'Draft text' })).toHaveValue(
    'Edited and saved draft.',
  );

  for (let attempt = 0; attempt < 16; attempt += 1) {
    if (
      await page
        .getByRole('button', { name: 'Approve draft' })
        .evaluate((element) => element === document.activeElement)
    )
      break;
    await page.keyboard.press('Tab');
  }
  await expect(page.getByRole('button', { name: 'Approve draft' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(
    page.getByRole('status').filter({ hasText: 'Draft approved. No message was sent.' }),
  ).toBeVisible();
  expect(state.draft?.status).toBe('approved');
  expect(state.analysisSubmissions).toBe(1);

  for (let attempt = 0; attempt < 16; attempt += 1) {
    if (
      await page
        .getByRole('button', { name: 'Sign out' })
        .evaluate((element) => element === document.activeElement)
    )
      break;
    await page.keyboard.press('Tab');
  }
  await expect(page.getByRole('button', { name: 'Sign out' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('button', { name: 'Sign in' })).toBeVisible();
  await expect(page.getByLabel('Username')).toBeFocused();
});

test('associates sign-in errors with the credential fields', async ({ page }) => {
  await installApi(page, newState({ loginFailure: true }));
  await page.goto('/');
  await expect(page.getByLabel('Username')).toBeVisible();
  await page.keyboard.press('Tab');
  await page.keyboard.type('synthetic-agent');
  await page.keyboard.press('Tab');
  await page.keyboard.type('synthetic-password');
  await page.keyboard.press('Tab');
  await page.keyboard.press('Enter');
  await expect(
    page.getByText('The username or password could not be accepted.', { exact: true }),
  ).toBeVisible();
  await expect(page.getByLabel('Username')).toHaveAttribute('aria-describedby', 'auth-message');
  await expect(page.getByLabel('Password')).toHaveAttribute('aria-describedby', 'auth-message');
  await axeScan(page, 'sign-in error');
});

test('reflows without horizontal page scrolling at supported narrow and desktop viewports', async ({
  page,
}) => {
  const state = newState();
  await installApi(page, state);
  await page.goto('/');
  await signInWithKeyboard(page);
  await page.getByRole('link', { name: longSubject }).click();
  await expect(page.getByRole('heading', { name: longSubject })).toBeVisible();

  for (const width of [320, 375, 768, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    const overflow = await page.evaluate(() => ({
      viewport: document.documentElement.clientWidth,
      document: document.documentElement.scrollWidth,
      body: document.body.scrollWidth,
    }));
    expect(
      overflow.document,
      `document overflow at ${width}px: ${JSON.stringify(overflow)}`,
    ).toBeLessThanOrEqual(width);
    expect(
      overflow.body,
      `body overflow at ${width}px: ${JSON.stringify(overflow)}`,
    ).toBeLessThanOrEqual(width);
  }

  await page.goto('/demo');
  for (const width of [320, 375, 768, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    const overflow = await page.evaluate(() => ({
      viewport: document.documentElement.clientWidth,
      document: document.documentElement.scrollWidth,
      body: document.body.scrollWidth,
    }));
    expect(
      overflow.document,
      `demo document overflow at ${width}px: ${JSON.stringify(overflow)}`,
    ).toBeLessThanOrEqual(width);
    expect(
      overflow.body,
      `demo body overflow at ${width}px: ${JSON.stringify(overflow)}`,
    ).toBeLessThanOrEqual(width);
  }
});

test('announces and exposes conversation loading failures with a keyboard retry', async ({
  page,
}) => {
  const state = newState({ session: true, conversationFailure: true });
  await installApi(page, state);
  await page.goto(`/conversations/${conversationId}/`);
  await expect(page.getByText('Could not load conversation')).toBeVisible();
  await axeScan(page, 'conversation load failure');
  const retry = page.getByRole('button', { name: 'Retry loading conversation' });
  await retry.focus();
  await expect(retry).toBeFocused();
  expect(await retry.evaluate((element) => getComputedStyle(element).outlineStyle)).not.toBe(
    'none',
  );
});

test('measures rendered control-border and focus-indicator contrast', async ({ page }) => {
  await page.goto('/demo');
  const measurements = await page.evaluate(() => {
    const canvas = document.createElement('canvas');
    const canvasContext = canvas.getContext('2d', { willReadFrequently: true });
    if (!canvasContext) throw new Error('Canvas color conversion is unavailable');
    const context = canvasContext;

    function rgb(value: string) {
      context.clearRect(0, 0, 1, 1);
      context.fillStyle = value;
      context.fillRect(0, 0, 1, 1);
      const channels = context.getImageData(0, 0, 1, 1).data.slice(0, 3);
      return [...channels].map((channel) => {
        const normalized = channel / 255;
        return normalized <= 0.04045 ? normalized / 12.92 : ((normalized + 0.055) / 1.055) ** 2.4;
      });
    }

    function background(element: Element): string {
      let current: Element | null = element;
      while (current) {
        const color = getComputedStyle(current).backgroundColor;
        if (!color.endsWith(', 0)') && color !== 'transparent') return color;
        current = current.parentElement;
      }
      return 'rgb(255, 255, 255)';
    }

    function ratio(first: string, second: string) {
      const luminance = (color: string) => {
        const [red, green, blue] = rgb(color);
        return 0.2126 * red + 0.7152 * green + 0.0722 * blue;
      };
      const values = [luminance(first), luminance(second)].sort((a, b) => b - a);
      return (values[0] + 0.05) / (values[1] + 0.05);
    }

    const borders = [...document.querySelectorAll('input, textarea, select, button')]
      .filter((element) => {
        const style = getComputedStyle(element);
        return (
          !element.matches(':disabled') &&
          style.borderStyle !== 'none' &&
          parseFloat(style.borderWidth) > 0
        );
      })
      .map((element) => {
        const style = getComputedStyle(element);
        const bg = background(element);
        return {
          name:
            element.getAttribute('aria-label') ?? element.textContent?.trim() ?? element.tagName,
          foreground: style.borderTopColor,
          background: bg,
          ratio: ratio(style.borderTopColor, bg),
        };
      });

    const textarea = document.querySelector('textarea');
    if (!textarea) throw new Error('Demo textarea was not rendered');
    textarea.focus();
    const focusStyle = getComputedStyle(textarea);
    const focus = {
      foreground: focusStyle.outlineColor,
      background: background(textarea),
      ratio: ratio(focusStyle.outlineColor, background(textarea)),
      width: focusStyle.outlineWidth,
      style: focusStyle.outlineStyle,
    };
    return { borders, focus };
  });

  expect(measurements.borders.length).toBeGreaterThan(0);
  console.info(
    `Rendered boundary contrast minimum: ${Math.min(...measurements.borders.map((item) => item.ratio).filter(Number.isFinite)).toFixed(2)}:1; focused textarea outline: ${measurements.focus.ratio.toFixed(2)}:1 (${measurements.focus.width}).`,
  );
  expect(
    measurements.borders.every((item) => item.ratio >= 3),
    JSON.stringify(measurements.borders),
  ).toBe(true);
  expect(measurements.focus.style).not.toBe('none');
  expect(parseFloat(measurements.focus.width)).toBeGreaterThanOrEqual(2);
  expect(measurements.focus.ratio, JSON.stringify(measurements.focus)).toBeGreaterThanOrEqual(3);
});
