import {
  CONVERSATION_STATUSES,
  type ChannelFilter,
  type ConversationStatusFilter,
  type TicketQueue,
} from '@/lib/conversations-api';

export type InboxView = {
  status: ConversationStatusFilter;
  channel: ChannelFilter;
  queue: TicketQueue;
  page: number;
};

export function readInboxView(search: string): InboxView {
  const params = new URLSearchParams(search);
  const channel = params.get('channel');
  const queue = params.get('queue');
  const page = Number(params.get('page'));
  return {
    status: CONVERSATION_STATUSES.find((status) => status === params.get('status')) ?? 'all',
    channel: channel === 'workspace' || channel === 'email' || channel === 'chat' ? channel : 'all',
    queue: queue === 'mine' || queue === 'unassigned' || queue === 'escalated' ? queue : 'all',
    page: Number.isSafeInteger(page) && page > 0 ? page : 1,
  };
}

export function inboxQuery({ status, channel, queue, page }: InboxView): string {
  const params = new URLSearchParams();
  if (status !== 'all') params.set('status', status);
  if (channel !== 'all') params.set('channel', channel);
  if (queue !== 'all') params.set('queue', queue);
  if (page > 1) params.set('page', String(page));
  return params.size ? `?${params}` : '';
}
