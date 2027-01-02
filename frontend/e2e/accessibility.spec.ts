import AxeBuilder from '@axe-core/playwright';
import { chromium, expect, Locator, Page, test } from '@playwright/test';
import { mkdir, mkdtemp, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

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

async function tabTo(page: Page, target: Locator, key = 'Tab') {
  await expect(target).toBeVisible();
  for (let step = 0; step < 48; step += 1) {
    if (await target.evaluate((element) => element === document.activeElement)) return;
    await page.keyboard.press(key);
  }
  await expect(target).toBeFocused();
}

async function signInWithKeyboard(page: Page) {
  await expect(page.getByLabel('Username')).toBeVisible();
  await page.keyboard.press('Tab');
  await expect(page.getByLabel('Username')).toBeFocused();
  await checkControlContrast(page.getByLabel('Username'), 'input');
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
  const contrast = results.passes.find((rule) => rule.id === 'color-contrast');
  const samples = contrast?.nodes.flatMap((node) =>
    node.any
      .filter((check) => typeof check.data?.contrastRatio === 'number')
      .map((check) => ({ target: node.target, ...check.data })),
  );
  await writeFile(
    test.info().outputPath(`${name}-contrast.json`),
    JSON.stringify({
      samples,
      incomplete:
        results.incomplete.find((rule) => rule.id === 'color-contrast')?.nodes.length ?? 0,
    }),
  );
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
  await page.getByRole('button', { name: 'Analyze message for customer message 1' }).click();
  await expect(page.getByText('Analysis complete. A draft was generated.')).toBeVisible({
    timeout: 10_000,
  });
  await expect(page.getByRole('textbox', { name: 'Draft text' })).toBeVisible();
  await axeScan(page, 'analysis and draft review');

  await page.getByRole('textbox', { name: 'Draft text' }).fill('Updated synthetic draft.');
  await expect(page.getByText(/Save or discard your unsaved edits/)).toBeVisible();
  const save = page.getByRole('button', { name: 'Save draft' });
  await save.hover();
  await axeScan(page, 'unsaved draft with hovered save');
  await save.click();
  await expect(page.getByRole('status').filter({ hasText: 'Draft saved.' })).toBeVisible();
  await axeScan(page, 'saved draft');
  await page.getByRole('button', { name: 'Reject draft' }).click();
  await expect(page.getByText('Draft rejected. No message was sent.')).toBeVisible();
  await axeScan(page, 'rejected draft');

  await page.goto('/demo');
  await expect(page.getByRole('heading', { name: 'Support workflow demo' })).toBeVisible();
  await axeScan(page, 'simulated demo');
});

async function checkLayout(page: Page, state: string) {
  const layout = await page.evaluate(() => ({
    viewport: document.documentElement.clientWidth,
    width: Math.max(document.documentElement.scrollWidth, document.body.scrollWidth),
  }));
  expect(layout.width, state).toBeLessThanOrEqual(layout.viewport);
  const path = test.info().outputPath(state + '.png');
  if (page.viewportSize() === null) {
    // Capture the native Chromium viewport without clipping in CSS pixels at browser zoom.
    const session = await page.context().newCDPSession(page);
    try {
      const { data } = await session.send('Page.captureScreenshot', { format: 'png' });
      await writeFile(path, Buffer.from(data, 'base64'));
    } finally {
      await session.detach();
    }
  } else {
    await page.screenshot({ path });
  }
}

async function keyboardWorkflow(page: Page) {
  const state = newState();
  await installApi(page, state);
  await page.goto('/');
  await signInWithKeyboard(page);

  await page.keyboard.press('Tab');
  await expect(page.getByLabel('Filter by status')).toBeFocused();
  await checkControlContrast(page.getByLabel('Filter by status'), 'select');
  await checkLayout(page, 'inbox-filter');
  await page.keyboard.press('ArrowDown');
  await expect(page.getByLabel('Filter by status')).toHaveValue('open');
  await expect(page.getByRole('link', { name: longSubject })).toBeVisible();

  await expect(page.getByLabel('Filter by status')).toBeFocused();
  await tabTo(page, page.getByRole('link', { name: longSubject }));
  await page.keyboard.press('Tab');
  await expect(page.getByRole('button', { name: 'Next page' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.getByText('Page 2')).toBeVisible();
  await expect(page.getByText('Showing 21–21 of 21')).toBeFocused();
  await page.keyboard.press('Shift+Tab');
  await expect(page.getByRole('link', { name: longSubject })).toBeFocused();
  await page.keyboard.press('Enter');

  await expect(page.getByRole('heading', { name: longSubject })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Conversation detail', level: 1 })).toBeFocused();
  await tabTo(page, page.getByRole('link', { name: 'Return to conversations' }));
  await tabTo(page, page.getByRole('button', { name: 'Analyze message for customer message 1' }));
  await page.keyboard.press('Enter');
  await expect(page.getByText('Analysis queued. Waiting for a worker.')).toBeVisible();
  const analysisHeading = page.getByRole('heading', { name: 'AI analysis', exact: true });
  await expect(analysisHeading).toBeFocused();
  const completion = page.getByText('Analysis complete. A draft was generated.');
  await expect(completion).toBeVisible({ timeout: 10_000 });
  await expect(analysisHeading).toBeFocused();
  await expect(page.getByRole('textbox', { name: 'Draft text' })).toBeVisible();
  expect(state.analysisSubmissions).toBe(1);

  await page.keyboard.press('Tab');
  await expect(page.getByRole('textbox', { name: 'Draft text' })).toBeFocused();
  await checkControlContrast(page.getByRole('textbox', { name: 'Draft text' }), 'textarea');
  await checkLayout(page, 'draft-editor');
  await page.keyboard.press('Control+A');
  await page.keyboard.type('Edited and saved draft.');
  await page.keyboard.press('Tab');
  await expect(page.getByRole('button', { name: 'Save draft' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('status').filter({ hasText: 'Draft saved.' })).toBeVisible();

  await tabTo(page, page.getByRole('textbox', { name: 'Draft text' }));
  await page.keyboard.press('Control+A');
  await page.keyboard.type('Unsaved version that must be discarded.');
  await page.keyboard.press('Tab');
  await page.keyboard.press('Tab');
  await expect(page.getByRole('button', { name: 'Discard edits' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('textbox', { name: 'Draft text' })).toHaveValue(
    'Edited and saved draft.',
  );

  await tabTo(page, page.getByRole('button', { name: 'Approve draft' }));
  await page.keyboard.press('Enter');
  await expect(
    page.getByRole('status').filter({ hasText: 'Draft approved. No message was sent.' }),
  ).toBeVisible();
  expect(state.draft?.status).toBe('approved');
  await expect(completion).toBeVisible();
  await expect(
    page.getByText('A draft is available for human review.', { exact: false }),
  ).toHaveCount(0);
  await checkLayout(page, 'draft-approved');
  expect(state.analysisSubmissions).toBe(1);

  await tabTo(page, page.getByRole('link', { name: 'Return to conversations' }));
  await page.keyboard.press('Enter');
  await expect(page.getByLabel('Filter by status')).toHaveValue('open');
  await expect(page.getByText('Page 2', { exact: true })).toBeVisible();

  const menu = page.getByRole('button', { name: 'Menu', exact: true });
  if (await menu.isVisible()) {
    await tabTo(page, menu);
    await page.keyboard.press('Enter');
    await expect(menu).toHaveAttribute('aria-expanded', 'true');
  }
  const inboxLink = page.getByRole('link', { name: 'Inbox', exact: true });
  await expect(inboxLink).toHaveAttribute('href', '/?status=open&page=2');
  await tabTo(page, page.getByRole('button', { name: 'Sign out' }));
  await page.keyboard.press('Enter');
  await expect(page.getByRole('button', { name: 'Sign in' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Customer support workspace' })).toBeFocused();
  await tabTo(page, page.getByLabel('Username'));
}

test('completes the support workflow by keyboard at desktop width', async ({ page }) => {
  await keyboardWorkflow(page);
});

test('restores channel and ticket queue on return, sidebar navigation, and refresh', async ({
  page,
}) => {
  await installApi(page, newState({ session: true }));
  await page.goto('/?status=open&channel=email&queue=mine&page=2');
  await page.getByRole('link', { name: longSubject }).click();
  await page.getByRole('link', { name: 'Inbox', exact: true }).click();
  await page.getByRole('link', { name: 'Inbox', exact: true }).click();
  await page.reload();
  await expect(page.getByLabel('Filter by status')).toHaveValue('open');
  await expect(page.getByLabel('Filter by channel')).toHaveValue('email');
  await expect(page.getByLabel('Ticket queue')).toHaveValue('mine');
  await expect(page.getByText('Page 2', { exact: true })).toBeVisible();
});

test('completes the support workflow by keyboard at 320 CSS pixels', async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 900 });
  await keyboardWorkflow(page);
});

test('completes the support workflow by keyboard at 200% browser zoom', async ({ baseURL }) => {
  const profile = await mkdtemp(join(tmpdir(), 'support-zoom-'));
  try {
    const directory = join(profile, 'Default');
    await mkdir(directory);
    // Chromium stores native zoom levels as powers of 1.2.
    await writeFile(
      join(directory, 'Preferences'),
      JSON.stringify({
        partition: { default_zoom_level: { x: Math.log(2) / Math.log(1.2) } },
      }),
    );
    const context = await chromium.launchPersistentContext(profile, {
      baseURL,
      channel: 'chromium',
      viewport: null,
      deviceScaleFactor: undefined,
      isMobile: undefined,
      args: ['--window-size=1280,900', '--force-device-scale-factor=1'],
    });
    try {
      const page = await context.newPage();
      await page.goto('/demo');
      expect(await page.evaluate(() => devicePixelRatio)).toBe(2);
      expect(await page.evaluate(() => innerWidth)).toBeLessThanOrEqual(640);
      await keyboardWorkflow(page);
    } finally {
      await context.close();
    }
  } finally {
    await rm(profile, { recursive: true, force: true });
  }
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
  await tabTo(page, retry);
  await expect(retry).toBeFocused();
  expect(await retry.evaluate((element) => getComputedStyle(element).outlineStyle)).not.toBe(
    'none',
  );
  state.conversationFailure = false;
  await page.keyboard.press('Enter');
  await expect(page.getByRole('heading', { name: longSubject })).toBeVisible();
});

test('measures rendered control-border and focus-indicator contrast', async ({ page }) => {
  await page.goto('/demo');
  const editor = page.getByRole('textbox', { name: 'Edit the fictional draft' });
  await tabTo(page, editor);
  await checkControlContrast(editor, 'input, textarea, select, button');
});

async function checkControlContrast(focused: Locator, boundarySelector: string) {
  await expect(focused).toBeFocused();
  const measurements = await focused.evaluate((target, selector) => {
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

    const borders = [...document.querySelectorAll(selector)]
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
          exteriorRatio: ratio(style.borderTopColor, background(element.parentElement!)),
        };
      });

    const focusStyle = getComputedStyle(target);
    const adjacent = background(target.parentElement!);
    const focus = {
      foreground: focusStyle.outlineColor,
      background: adjacent,
      ratio: ratio(focusStyle.outlineColor, adjacent),
      width: focusStyle.outlineWidth,
      style: focusStyle.outlineStyle,
    };
    return { borders, focus };
  }, boundarySelector);

  expect(measurements.borders.length).toBeGreaterThan(0);
  console.info(
    `Boundary minima for ${boundarySelector}: inside ${Math.min(...measurements.borders.map((item) => item.ratio)).toFixed(2)}:1, outside ${Math.min(...measurements.borders.map((item) => item.exteriorRatio)).toFixed(2)}:1; focus outline: ${measurements.focus.ratio.toFixed(2)}:1 (${measurements.focus.width}).`,
  );
  expect(
    measurements.borders.every((item) => item.ratio >= 3 && item.exteriorRatio >= 3),
    JSON.stringify(measurements.borders),
  ).toBe(true);
  expect(measurements.focus.style).not.toBe('none');
  expect(parseFloat(measurements.focus.width)).toBeGreaterThanOrEqual(2);
  expect(measurements.focus.ratio, JSON.stringify(measurements.focus)).toBeGreaterThanOrEqual(3);
}
