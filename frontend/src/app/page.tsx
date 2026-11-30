import { AuthPanel } from '@/components/auth-panel';
import Link from 'next/link';

export default function HomePage() {
  return (
    <main className="mx-auto flex min-h-screen max-w-7xl flex-col gap-8 px-4 py-8 sm:px-6 lg:px-8">
      <header className="max-w-3xl">
        <p className="text-sm font-semibold tracking-wide text-teal-800">TERNWICK CIRCUIT SUPPLY</p>
        <h1 className="mt-2 text-3xl font-semibold tracking-tight sm:text-4xl">
          Customer support workspace
        </h1>
        <p className="mt-2 leading-relaxed text-slate-700">
          Review customer conversations with a human in control.
        </p>
      </header>
      <AuthPanel />
      <p className="text-sm text-slate-700">
        Want to explore without signing in?{' '}
        <Link
          className="font-medium text-teal-900 underline underline-offset-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700"
          href="/demo"
        >
          Open the simulated demo
        </Link>
      </p>
    </main>
  );
}
