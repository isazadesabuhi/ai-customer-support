import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { StaffChatPanel } from '@/components/staff-chat';
import * as api from '@/lib/staff-chat-api';

const id = '023802f6-6b6d-40c5-bcc2-f78d7bf2daa6';
const waiting = { state: 'waiting', can_take_over: true, can_reply: false, results: [] } as const;
const human = { state: 'human', can_take_over: false, can_reply: true, results: [] } as const;

afterEach(() => vi.restoreAllMocks());

test('takes over a waiting chat and retries the same reply ID after an uncertain send', async () => {
  vi.spyOn(document, 'hidden', 'get').mockReturnValue(false);
  vi.spyOn(api, 'getStaffChat')
    .mockResolvedValueOnce({ ...waiting, results: [] })
    .mockResolvedValue({ ...human, results: [] });
  const action = vi
    .spyOn(api, 'applyStaffChatAction')
    .mockResolvedValueOnce(undefined)
    .mockRejectedValueOnce(new Error('Connection interrupted.'))
    .mockResolvedValueOnce(undefined);
  render(<StaffChatPanel conversationId={id} canWrite />);
  expect(await screen.findByText('Visitor waiting for an agent')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Take over chat' }));
  const reply = await screen.findByLabelText('Reply to visitor');
  fireEvent.change(reply, { target: { value: 'I can help.' } });
  fireEvent.click(screen.getByRole('button', { name: 'Send chat reply' }));
  expect(await screen.findByText('Connection interrupted.')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Retry chat reply' }));
  await waitFor(() => expect(reply).toHaveValue(''));
  expect(action.mock.calls[0]).toEqual([id, { action: 'takeover' }]);
  expect(action.mock.calls[1]).toEqual(action.mock.calls[2]);
});
