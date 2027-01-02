import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { DraftReviewPanel } from '@/components/draft-review-panel';
import { DraftApiError } from '@/lib/drafts-api';
import * as draftsApi from '@/lib/drafts-api';

const messageId = '37a8754e-3156-46c9-b205-21e18fe8a42a';
const draft = {
  id: '47a8754e-3156-46c9-b205-21e18fe8a42a',
  message_id: messageId,
  text: 'Please share your order reference.',
  status: 'pending' as const,
  requires_human_review: true,
  created_at: '2026-01-02T10:00:00Z',
  updated_at: '2026-01-02T10:00:00.123456Z',
  reviewed_by_id: null,
  reviewed_at: null,
};
const props = {
  conversationId: '27a8754e-3156-46c9-b205-21e18fe8a42a',
  messageId,
  onSessionExpired: vi.fn(),
};
afterEach(() => vi.restoreAllMocks());

test('requires a separate send action and refreshes the delivery status', async () => {
  vi.spyOn(draftsApi, 'getMessageDrafts').mockResolvedValue([
    {
      ...draft,
      status: 'approved',
      reviewed_by_id: 3,
      reviewed_at: draft.updated_at,
      requires_human_review: false,
    },
  ]);
  const delivery = vi
    .spyOn(draftsApi, 'draftDelivery')
    .mockResolvedValueOnce({ status: null, available: true })
    .mockResolvedValueOnce({ status: 'queued', available: false })
    .mockResolvedValueOnce({ status: 'delivered', available: false });
  render(<DraftReviewPanel {...props} email permissions={['support.add_message']} />);
  const send = await screen.findByRole('button', { name: 'Send email reply' });
  expect(delivery).toHaveBeenCalledTimes(1);
  expect(delivery).toHaveBeenLastCalledWith(props.conversationId, messageId, draft.id, false);
  fireEvent.click(send);
  expect(await screen.findByText('Email delivery · Queued')).toBeInTheDocument();
  expect(delivery).toHaveBeenLastCalledWith(props.conversationId, messageId, draft.id, true);
  fireEvent.click(screen.getByRole('button', { name: 'Refresh delivery status' }));
  expect(await screen.findByText('Email delivery · Delivered')).toBeInTheDocument();
});

test('allows authorized edits and submits the observed server revision', async () => {
  const frenchDraft = { ...draft, language: 'fr' as const };
  vi.spyOn(draftsApi, 'getMessageDrafts').mockResolvedValue([frenchDraft]);
  const update = vi
    .spyOn(draftsApi, 'updateDraft')
    .mockResolvedValue({ ...frenchDraft, text: 'Updated draft' });
  render(<DraftReviewPanel {...props} permissions={['support.change_draftresponse']} />);
  const field = await screen.findByRole('textbox', { name: 'Draft text' });
  expect(screen.getByText('Draft language: French')).toBeInTheDocument();
  fireEvent.change(field, { target: { value: 'Updated draft' } });
  fireEvent.click(screen.getByRole('button', { name: 'Save draft' }));
  await waitFor(() =>
    expect(update).toHaveBeenCalledWith(
      props.conversationId,
      messageId,
      draft.id,
      'Updated draft',
      draft.updated_at,
    ),
  );
  expect(await screen.findByText('Draft saved.')).toBeInTheDocument();
  expect(screen.getByText('Draft language: French')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Approve draft' })).not.toBeInTheDocument();
});

test('shows review controls only with explicit permission and confirms no message was sent', async () => {
  vi.spyOn(draftsApi, 'getMessageDrafts').mockResolvedValue([draft]);
  const review = vi.spyOn(draftsApi, 'reviewDraft').mockResolvedValue({
    ...draft,
    status: 'approved',
    requires_human_review: false,
    reviewed_by_id: 3,
    reviewed_at: '2026-01-02T11:00:00Z',
  });
  const { rerender } = render(<DraftReviewPanel {...props} permissions={[]} />);
  expect(await screen.findByText('Please share your order reference.')).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Approve draft' })).not.toBeInTheDocument();
  rerender(<DraftReviewPanel {...props} permissions={['support.review_draftresponse']} />);
  fireEvent.click(await screen.findByRole('button', { name: 'Approve draft' }));
  expect(await screen.findByText('Draft approved. No message was sent.')).toBeInTheDocument();
  expect(review).toHaveBeenCalledWith(
    props.conversationId,
    messageId,
    draft.id,
    'approved',
    draft.updated_at,
  );
  expect(screen.queryByRole('button', { name: 'Reject draft' })).not.toBeInTheDocument();
});

test('blocks review while edits are unsaved and permits explicit discard', async () => {
  vi.spyOn(draftsApi, 'getMessageDrafts').mockResolvedValue([draft]);
  const review = vi.spyOn(draftsApi, 'reviewDraft');
  render(
    <DraftReviewPanel
      {...props}
      permissions={['support.change_draftresponse', 'support.review_draftresponse']}
    />,
  );

  const field = await screen.findByRole('textbox', { name: 'Draft text' });
  fireEvent.change(field, { target: { value: 'Unsaved version' } });
  expect(screen.getByRole('button', { name: 'Approve draft' })).toBeDisabled();
  expect(screen.getByRole('button', { name: 'Reject draft' })).toBeDisabled();
  expect(screen.getByRole('status')).toHaveTextContent('Save or discard your unsaved edits');
  fireEvent.click(screen.getByRole('button', { name: 'Discard edits' }));
  expect(field).toHaveValue(draft.text);
  expect(field).toHaveFocus();
  expect(screen.getByRole('button', { name: 'Approve draft' })).toBeEnabled();
  fireEvent.click(screen.getByRole('button', { name: 'Approve draft' }));
  await waitFor(() => expect(review).toHaveBeenCalledOnce());
  expect(screen.getByRole('heading', { name: 'Suggested response' })).toHaveFocus();
});

test('saving an edit is required before a reviewer can decide that revision', async () => {
  vi.spyOn(draftsApi, 'getMessageDrafts').mockResolvedValue([draft]);
  const update = vi.spyOn(draftsApi, 'updateDraft').mockResolvedValue({
    ...draft,
    text: 'Saved version',
    updated_at: '2026-01-02T10:01:00Z',
  });
  const review = vi.spyOn(draftsApi, 'reviewDraft').mockResolvedValue({
    ...draft,
    text: 'Saved version',
    updated_at: '2026-01-02T10:02:00Z',
    status: 'approved',
    requires_human_review: false,
    reviewed_by_id: 3,
    reviewed_at: '2026-01-02T10:02:00Z',
  });
  render(
    <DraftReviewPanel
      {...props}
      permissions={['support.change_draftresponse', 'support.review_draftresponse']}
    />,
  );
  fireEvent.change(await screen.findByRole('textbox', { name: 'Draft text' }), {
    target: { value: 'Saved version' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Save draft' }));
  await waitFor(() => expect(update).toHaveBeenCalledOnce());
  expect(screen.getByRole('button', { name: 'Approve draft' })).toBeEnabled();
  fireEvent.click(screen.getByRole('button', { name: 'Approve draft' }));
  await waitFor(() =>
    expect(review).toHaveBeenCalledWith(
      props.conversationId,
      messageId,
      draft.id,
      'approved',
      '2026-01-02T10:01:00Z',
    ),
  );
});

test('reports an empty collection without fabricating a draft', async () => {
  vi.spyOn(draftsApi, 'getMessageDrafts').mockResolvedValue([]);
  render(<DraftReviewPanel {...props} permissions={['support.review_draftresponse']} />);
  expect(await screen.findByText('No draft available for this message.')).toBeInTheDocument();
});

test('ignores an older draft read after a refresh starts', async () => {
  let resolveOlder: (value: Awaited<ReturnType<typeof draftsApi.getMessageDrafts>>) => void = () =>
    undefined;
  let resolveNewer: (value: Awaited<ReturnType<typeof draftsApi.getMessageDrafts>>) => void = () =>
    undefined;
  const get = vi.spyOn(draftsApi, 'getMessageDrafts');
  get
    .mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          resolveOlder = resolve;
        }),
    )
    .mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          resolveNewer = resolve;
        }),
    );
  const { rerender } = render(<DraftReviewPanel {...props} permissions={[]} />);
  await waitFor(() => expect(get).toHaveBeenCalledOnce());
  rerender(<DraftReviewPanel {...props} permissions={[]} availableDraftId={draft.id} />);
  await waitFor(() => expect(get).toHaveBeenCalledTimes(2));

  const newerDraft = { ...draft, text: 'Draft from the latest read.' };
  const olderDraft = { ...draft, text: 'Stale draft from the earlier read.' };
  resolveNewer([newerDraft]);
  expect(await screen.findByText(newerDraft.text)).toBeInTheDocument();
  resolveOlder([olderDraft]);
  await waitFor(() => expect(screen.getByText(newerDraft.text)).toBeInTheDocument());
  expect(screen.queryByText(olderDraft.text)).not.toBeInTheDocument();
});

test('conflict reloads latest server state before another decision', async () => {
  const get = vi
    .spyOn(draftsApi, 'getMessageDrafts')
    .mockResolvedValueOnce([draft])
    .mockResolvedValueOnce([
      {
        ...draft,
        status: 'rejected',
        requires_human_review: false,
        reviewed_by_id: 4,
        reviewed_at: '2026-01-02T11:00:00Z',
      },
    ]);
  vi.spyOn(draftsApi, 'reviewDraft').mockRejectedValue(new DraftApiError('stale', 'conflict'));
  render(<DraftReviewPanel {...props} permissions={['support.review_draftresponse']} />);
  fireEvent.click(await screen.findByRole('button', { name: 'Reject draft' }));
  expect(
    await screen.findByText(
      'The draft changed or was already reviewed. The latest version is being loaded.',
    ),
  ).toBeInTheDocument();
  expect(screen.getByText('Status: rejected. Review complete.')).toBeInTheDocument();
  expect(get).toHaveBeenCalledTimes(2);
});

test('keeps a review action disabled when an uncertain write cannot be reconciled', async () => {
  vi.spyOn(draftsApi, 'getMessageDrafts')
    .mockResolvedValueOnce([draft])
    .mockRejectedValueOnce(new DraftApiError('offline', 'unavailable'));
  vi.spyOn(draftsApi, 'reviewDraft').mockRejectedValue(new DraftApiError('offline', 'unavailable'));
  render(<DraftReviewPanel {...props} permissions={['support.review_draftresponse']} />);
  fireEvent.click(await screen.findByRole('button', { name: 'Approve draft' }));
  expect(await screen.findByRole('button', { name: 'Retry draft load' })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Approve draft' })).not.toBeInTheDocument();
});

test('keeps unsaved text when a restored job references the draft already on screen', async () => {
  const read = vi.spyOn(draftsApi, 'getMessageDrafts').mockResolvedValue([draft]);
  const permissions = ['support.change_draftresponse'];
  const { rerender } = render(<DraftReviewPanel {...props} permissions={permissions} />);
  const field = await screen.findByRole('textbox', { name: 'Draft text' });
  fireEvent.change(field, { target: { value: 'My unsaved edit' } });
  rerender(<DraftReviewPanel {...props} permissions={permissions} availableDraftId={draft.id} />);
  expect(field).toHaveValue('My unsaved edit');
  expect(read).toHaveBeenCalledOnce();
});
