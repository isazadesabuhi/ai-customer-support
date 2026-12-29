'use client';

import { Suspense } from 'react';
import { useSearchParams } from 'next/navigation';
import { AuthPanel } from '@/components/auth-panel';
import { readInboxView } from '@/lib/inbox-view';

function Workspace({ conversationId }: { conversationId?: string }) {
  const params = useSearchParams();
  return <AuthPanel conversationId={conversationId} inboxView={readInboxView(params.toString())} />;
}

export function InboxWorkspace({ conversationId }: { conversationId?: string }) {
  return (
    <Suspense fallback={<p role="status">Loading workspace…</p>}>
      <Workspace conversationId={conversationId} />
    </Suspense>
  );
}
