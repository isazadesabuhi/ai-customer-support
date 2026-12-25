import { CustomerFeedbackForm } from '@/components/customer-feedback';

export const metadata = { robots: { index: false, follow: false } };

export default function FeedbackPage() {
  return (
    <main className="mx-auto max-w-xl px-4 py-10 sm:px-6">
      <section className="space-y-5 rounded-2xl bg-white p-6 shadow-sm ring-1 ring-slate-200">
        <h1 className="text-2xl font-semibold">Support feedback</h1>
        <CustomerFeedbackForm />
      </section>
    </main>
  );
}
