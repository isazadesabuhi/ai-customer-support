import { API_BASE_URL } from '@/lib/api-config';
import { getCsrfToken } from '@/lib/auth-api';
import { isConversationId } from '@/lib/conversations-api';

export type ChatState = 'bot' | 'waiting' | 'human' | 'closed';
type ChatMessage = { id: string; sender: string; content: string; created_at: string };
export type StaffChat = {
  state: ChatState;
  can_take_over: boolean;
  can_reply: boolean;
  results: ChatMessage[];
};
type ChatAction = { action: 'takeover' } | { action: 'reply'; client_id: string; text: string };

async function request(conversationId: string, signal?: AbortSignal, action?: ChatAction) {
  if (!isConversationId(conversationId)) throw new Error('Choose a valid conversation.');
  const response = await fetch(`${API_BASE_URL}/conversations/${conversationId}/chat/`, {
    cache: 'no-store',
    credentials: 'include',
    signal,
    ...(action && {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': await getCsrfToken() },
      body: JSON.stringify(action),
    }),
  });
  if (response.status === 409) throw new Error('Chat access changed. Refresh the chat status.');
  if (!response.ok) throw new Error('Could not access the live chat.');
  return response.json();
}

export async function getStaffChat(
  conversationId: string,
  signal?: AbortSignal,
): Promise<StaffChat> {
  const data = await request(conversationId, signal);
  if (
    !data ||
    !['bot', 'waiting', 'human', 'closed'].includes(data.state) ||
    typeof data.can_take_over !== 'boolean' ||
    typeof data.can_reply !== 'boolean' ||
    !Array.isArray(data.results) ||
    !data.results.every(
      (entry: ChatMessage) =>
        entry &&
        typeof entry.id === 'string' &&
        typeof entry.content === 'string' &&
        typeof entry.sender === 'string' &&
        typeof entry.created_at === 'string',
    )
  )
    throw new Error('The live chat returned invalid data.');
  return data;
}

export async function applyStaffChatAction(conversationId: string, action: ChatAction) {
  await request(conversationId, undefined, action);
}
