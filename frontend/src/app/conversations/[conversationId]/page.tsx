import Link from 'next/link';
import { AuthPanel } from '@/components/auth-panel';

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
    <main className="mx-auto flex min-h-screen max-w-7xl flex-col gap-6 px-4 py-8 sm:px-6 lg:px-8">
      <header className="max-w-3xl">
        <p className="text-sm font-semibold tracking-wide text-teal-800">TERNWICK CIRCUIT SUPPLY</p>
        <h1 className="mt-2 text-3xl font-semibold tracking-tight sm:text-4xl">
          Conversation detail
        </h1>
        <Link
          className="mt-3 inline-block font-medium text-teal-900 underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
          href="/"
        >
          Return to conversations
        </Link>
      </header>
      <AuthPanel conversationId={conversationId} />
    </main>
  );
}
