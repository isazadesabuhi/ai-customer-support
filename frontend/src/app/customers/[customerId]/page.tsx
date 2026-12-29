import { AuthPanel } from '@/components/auth-panel';

export default async function CustomerPage({
  params,
}: {
  params: Promise<{ customerId: string }>;
}) {
  const { customerId } = await params;
  return (
    <main>
      <AuthPanel customers customerId={customerId} />
    </main>
  );
}
