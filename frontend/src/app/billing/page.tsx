import { BillingPanel } from '@/components/billing-panel';

export default function BillingPage() {
  return (
    <main className="entry">
      <section>
        <h1>Workspace billing</h1>
        <BillingPanel />
      </section>
    </main>
  );
}
