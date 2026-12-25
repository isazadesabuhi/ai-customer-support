import Link from 'next/link';
import { AuthPanel } from '@/components/auth-panel';

export default function DashboardPage() {
  return (
    <main className="mx-auto flex min-h-screen max-w-7xl flex-col gap-6 px-4 py-8 sm:px-6 lg:px-8">
      <header>
        <h1 className="text-3xl font-semibold tracking-tight">Support performance dashboard</h1>
        <Link
          className="mt-3 inline-block font-medium text-teal-900 underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
          href="/"
        >
          Return to conversations
        </Link>
      </header>
      <AuthPanel dashboard />
    </main>
  );
}
