import Link from 'next/link';
import { InboxWorkspace } from '@/components/inbox-workspace';

export default async function ConversationPage({
  params,
}: {
  params: Promise<{ conversationId: string }>;
}) {
  const { conversationId } = await params;

  if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(conversationId)) {
    return (
      <main className="mx-auto flex min-h-screen max-w-7xl flex-col gap-6 px-4 py-8 sm:px-6 lg:px-8">
        <h1 className="text-3xl font-semibold">Conversation not found</h1>
        <p>This conversation is unavailable or the link is invalid.</p>
        <Link className="font-medium text-teal-900 underline" href="/">
          Return to conversations
        </Link>
      </main>
    );
  }

  return (
    <main>
      <InboxWorkspace conversationId={conversationId} />
    </main>
  );
}
