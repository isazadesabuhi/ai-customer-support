import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { ConversationDetail } from '@/components/conversation-detail';
import * as analysisApi from '@/lib/analysis-api';
import * as draftsApi from '@/lib/drafts-api';

const id = '27a8754e-3156-46c9-b205-21e18fe8a42a';
const conversation = {
  id,
  subject: 'Order delivery issue',
  status: 'open',
  customer: {
    id: '8725e411-b684-49a2-82bf-c6f8228d5cd2',
    name: 'Example Customer',
    email: 'customer@example.com',
  },
  created_at: '2026-01-01T10:00:00Z',
  updated_at: '2026-01-02T10:00:00Z',
};
const message = {
  id: '37a8754e-3156-46c9-b205-21e18fe8a42a',
  sender: 'customer',
  content: 'Where is my order?',
  created_at: '2026-01-02T10:00:00Z',
};

function json(data: unknown, status = 200) {
  return new Response(JSON.stringify(data), { status });
}

function summaryResponse(data = conversation) {
  return json(data);
}
function messageResponse(
  results = [message],
  count = results.length,
  next: string | null = null,
  previous: string | null = null,
) {
  return json({ count, next, previous, results });
}
function renderDetail(conversationId = id, onSessionExpired = vi.fn(), permissions: string[] = []) {
  return {
    ...render(
      <ConversationDetail
        conversationId={conversationId}
        onSessionExpired={onSessionExpired}
        permissions={permissions}
      />,
    ),
    onSessionExpired,
  };
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

test('renders conversation metadata and message history safely', async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(summaryResponse())
    .mockResolvedValueOnce(messageResponse([{ ...message, content: '<script>alert(1)</script>' }]));
  vi.stubGlobal('fetch', fetchMock);
  renderDetail();

  expect(screen.getByRole('status')).toHaveTextContent('Loading conversation');
  expect(await screen.findByRole('heading', { name: 'Order delivery issue' })).toBeInTheDocument();
  expect(screen.getByText('Example Customer · customer@example.com')).toBeInTheDocument();
  expect(screen.getByRole('heading', { name: 'Customer' })).toBeInTheDocument();
  expect(screen.getByText('<script>alert(1)</script>')).toBeInTheDocument();
  expect(document.querySelector('script')).toBeNull();
  expect(screen.getByRole('link', { name: 'Return to conversations' })).toHaveAttribute(
    'href',
    '/',
  );
});

test('retrieves an existing persisted draft on refresh without submitting analysis', async () => {
  const persistedDraft = {
    id: '47a8754e-3156-46c9-b205-21e18fe8a42a',
    message_id: message.id,
    text: 'Saved draft from an earlier analysis.',
    status: 'pending',
    requires_human_review: true,
    created_at: '2026-01-02T10:00:00Z',
    updated_at: '2026-01-02T10:00:00Z',
    reviewed_by_id: null,
    reviewed_at: null,
  };
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(summaryResponse())
    .mockResolvedValueOnce(messageResponse())
    .mockResolvedValueOnce(
      json({ count: 1, next: null, previous: null, results: [persistedDraft] }),
    );
  vi.stubGlobal('fetch', fetchMock);
  renderDetail(id, vi.fn(), ['support.view_draftresponse']);

  expect(await screen.findByText(persistedDraft.text)).toBeInTheDocument();
  expect(fetchMock).toHaveBeenNthCalledWith(
    3,
    `http://localhost:8000/api/conversations/${id}/messages/${message.id}/drafts/`,
    expect.objectContaining({ credentials: 'include', cache: 'no-store' }),
  );
  expect(
    fetchMock.mock.calls.some(
      ([url, init]) => String(url).endsWith('/analysis/') || init?.method === 'POST',
    ),
  ).toBe(false);
});

test('refreshes an initially empty draft collection after asynchronous analysis succeeds', async () => {
  const savedDraft = {
    id: '47a8754e-3156-46c9-b205-21e18fe8a42a',
    message_id: message.id,
    text: 'Newly persisted analysis draft.',
    status: 'pending' as const,
    requires_human_review: true,
    created_at: '2026-01-02T10:00:00Z',
    updated_at: '2026-01-02T10:00:00Z',
    reviewed_by_id: null,
    reviewed_at: null,
  };
  const getDrafts = vi
    .spyOn(draftsApi, 'getMessageDrafts')
    .mockResolvedValueOnce([])
    .mockResolvedValueOnce([savedDraft]);
  const submit = vi.spyOn(analysisApi, 'submitMessageAnalysis').mockResolvedValue({
    kind: 'job',
    job: {
      id: '57a8754e-3156-46c9-b205-21e18fe8a42a',
      status: 'queued',
      created_at: '2026-01-02T10:00:00Z',
      started_at: null,
      finished_at: null,
      error_code: null,
      analysis: null,
      draft: null,
    },
  });
  vi.spyOn(analysisApi, 'getAnalysisJob').mockResolvedValue({
    id: '57a8754e-3156-46c9-b205-21e18fe8a42a',
    status: 'succeeded',
    created_at: '2026-01-02T10:00:00Z',
    started_at: '2026-01-02T10:00:01Z',
    finished_at: '2026-01-02T10:00:02Z',
    error_code: null,
    analysis: {
      id: '67a8754e-3156-46c9-b205-21e18fe8a42a',
      message_id: message.id,
      category: 'shipping',
      sentiment: 'neutral',
      urgency: 'normal',
      confidence: null,
    },
    draft: {
      id: savedDraft.id,
      text: savedDraft.text,
      status: 'pending',
      requires_human_review: true,
    },
  });
  vi.stubGlobal(
    'fetch',
    vi.fn().mockResolvedValueOnce(summaryResponse()).mockResolvedValueOnce(messageResponse()),
  );

  renderDetail(id, vi.fn(), ['support.view_draftresponse']);
  expect(await screen.findByText('Where is my order?')).toBeInTheDocument();
  await waitFor(() => expect(getDrafts).toHaveBeenCalledOnce());
  expect(screen.queryByText(savedDraft.text)).not.toBeInTheDocument();

  fireEvent.click(screen.getByRole('button', { name: 'Analyze message for customer message 1' }));
  expect(await screen.findByText('Analysis queued. Waiting for a worker.')).toBeInTheDocument();
  await waitFor(() => expect(screen.getByText(savedDraft.text)).toBeInTheDocument(), {
    timeout: 3000,
  });
  expect(getDrafts).toHaveBeenCalledTimes(2);
  expect(submit).toHaveBeenCalledOnce();
});

test('shows an empty history and uses next/previous availability to paginate', async () => {
  const second = {
    ...message,
    id: '47a8754e-3156-46c9-b205-21e18fe8a42a',
    sender: 'agent',
    content: 'We can help.',
  };
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(summaryResponse())
    .mockResolvedValueOnce(messageResponse([], 0));
  vi.stubGlobal('fetch', fetchMock);
  const view = renderDetail();
  expect(await screen.findByText('No messages in this conversation yet.')).toBeInTheDocument();
  view.unmount();

  fetchMock
    .mockReset()
    .mockResolvedValueOnce(summaryResponse())
    .mockResolvedValueOnce(messageResponse([message], 21, '/ignored-page-url', null))
    .mockResolvedValueOnce(summaryResponse())
    .mockResolvedValueOnce(messageResponse([second], 21, null, '/ignored-page-url'));
  const { unmount } = renderDetail();
  expect(await screen.findByText('Where is my order?')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Next message page' }));
  expect(await screen.findByText('We can help.')).toBeInTheDocument();
  expect(fetchMock).toHaveBeenNthCalledWith(
    3,
    `http://localhost:8000/api/conversations/${id}/`,
    expect.anything(),
  );
  expect(fetchMock).toHaveBeenNthCalledWith(
    4,
    `http://localhost:8000/api/conversations/${id}/messages/?page=2&page_size=20`,
    expect.anything(),
  );
  unmount();
});

test('rejects malformed route ids without requesting the API', async () => {
  const fetchMock = vi.fn();
  vi.stubGlobal('fetch', fetchMock);
  renderDetail('../other');
  expect(
    await screen.findByRole('heading', { name: 'Conversation not found' }),
  ).toBeInTheDocument();
  expect(fetchMock).not.toHaveBeenCalled();
});

test('distinguishes not found, permission denial, and expired session', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValueOnce(json({}, 404)));
  const notFound = renderDetail();
  expect(
    await screen.findByRole('heading', { name: 'Conversation not found' }),
  ).toBeInTheDocument();
  notFound.unmount();

  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(json({}, 403))
    .mockResolvedValueOnce(
      json({ id: 1, username: 'agent', role: 'support_agent', permissions: [] }),
    );
  vi.stubGlobal('fetch', fetchMock);
  renderDetail();
  expect(await screen.findByRole('heading', { name: 'Access denied' })).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Retry access check' })).toBeInTheDocument();

  const onSessionExpired = vi.fn();
  vi.stubGlobal(
    'fetch',
    vi.fn().mockResolvedValueOnce(json({}, 403)).mockResolvedValueOnce(json({}, 403)),
  );
  renderDetail(id, onSessionExpired);
  await waitFor(() => expect(onSessionExpired).toHaveBeenCalledOnce());
});

test('does not render summary data if message permission is denied and session expires', async () => {
  const onSessionExpired = vi.fn();
  vi.stubGlobal(
    'fetch',
    vi
      .fn()
      .mockResolvedValueOnce(summaryResponse())
      .mockResolvedValueOnce(json({}, 403))
      .mockResolvedValueOnce(json({}, 403)),
  );
  renderDetail(id, onSessionExpired);
  await waitFor(() => expect(onSessionExpired).toHaveBeenCalledOnce());
  expect(screen.queryByRole('heading', { name: 'Order delivery issue' })).not.toBeInTheDocument();
});

test('retries network and malformed-response errors without showing backend details', async () => {
  const fetchMock = vi
    .fn()
    .mockRejectedValueOnce(new TypeError('private endpoint detail'))
    .mockResolvedValueOnce(summaryResponse())
    .mockResolvedValueOnce(messageResponse());
  vi.stubGlobal('fetch', fetchMock);
  renderDetail();
  expect(await screen.findByRole('alert')).toHaveTextContent('unavailable');
  expect(screen.getByRole('alert')).not.toHaveTextContent('private endpoint detail');
  fireEvent.click(screen.getByRole('button', { name: 'Retry loading conversation' }));
  expect(await screen.findByText('Where is my order?')).toBeInTheDocument();

  fetchMock
    .mockReset()
    .mockResolvedValueOnce(summaryResponse())
    .mockResolvedValueOnce(json({ results: [] }));
  renderDetail();
  expect(await screen.findByRole('alert')).toHaveTextContent('returned invalid data');
});

test('recovers from a stale message page and ignores late responses after route changes', async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(summaryResponse())
    .mockResolvedValueOnce(messageResponse([message], 21, '/next'))
    .mockResolvedValueOnce(summaryResponse())
    .mockResolvedValueOnce(json({ page: ['Page is out of range.'] }, 400))
    .mockResolvedValueOnce(summaryResponse())
    .mockResolvedValueOnce(messageResponse([message], 1));
  vi.stubGlobal('fetch', fetchMock);
  const { rerender } = render(
    <ConversationDetail conversationId={id} onSessionExpired={vi.fn()} />,
  );
  expect(await screen.findByText('Where is my order?')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Next message page' }));
  expect(
    await screen.findByRole('heading', { name: 'Message page unavailable' }),
  ).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Return to first page' }));
  expect(await screen.findByText('Where is my order?')).toBeInTheDocument();

  let resolveLate: (response: Response) => void = () => undefined;
  fetchMock
    .mockReset()
    .mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          resolveLate = resolve;
        }),
    )
    .mockResolvedValueOnce(
      summaryResponse({
        ...conversation,
        id: '47a8754e-3156-46c9-b205-21e18fe8a42a',
        subject: 'Current route',
      }),
    )
    .mockResolvedValueOnce(messageResponse());
  rerender(<ConversationDetail conversationId={id} onSessionExpired={vi.fn()} />);
  rerender(
    <ConversationDetail
      conversationId="47a8754e-3156-46c9-b205-21e18fe8a42a"
      onSessionExpired={vi.fn()}
    />,
  );
  expect(await screen.findByRole('heading', { name: 'Current route' })).toBeInTheDocument();
  resolveLate(summaryResponse());
  await waitFor(() =>
    expect(screen.queryByRole('heading', { name: 'Order delivery issue' })).not.toBeInTheDocument(),
  );
});
