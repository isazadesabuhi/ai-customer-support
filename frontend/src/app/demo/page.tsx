import type { Metadata } from 'next';
import { PublicDemo } from '@/components/public-demo';

export const metadata: Metadata = {
  title: 'Support workflow demo | AI Customer Support Assistant',
  description:
    'Explore a fictional, interactive customer-support workflow with simulated AI results.',
};

export default function DemoPage() {
  return <PublicDemo />;
}
