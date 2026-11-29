'use client';

import { AuthPanel } from '@/components/auth-panel';

export default function HomePage() {
  return (
    <main className="mx-auto flex min-h-screen max-w-6xl flex-col justify-center gap-12 px-6 py-16 lg:flex-row lg:items-center">
      <div className="max-w-xl">
        <p className="text-sm font-semibold tracking-wide text-teal-800">TERNWICK CIRCUIT SUPPLY</p>
        <h1 className="mt-4 text-4xl font-semibold tracking-tight sm:text-5xl">
          Customer support, with a human in control.
        </h1>
        <p className="mt-5 text-lg leading-relaxed text-slate-700">
          Sign in to review customer conversations and AI-assisted drafts.
        </p>
      </div>
      <AuthPanel />
    </main>
  );
}
