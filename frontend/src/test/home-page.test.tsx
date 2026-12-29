import { render, screen } from '@testing-library/react';
import { expect, test, vi } from 'vitest';
import HomePage from '@/app/page';

vi.mock('next/navigation', () => ({ useSearchParams: () => new URLSearchParams() }));

test('renders the application heading', () => {
  render(<HomePage />);

  expect(
    screen.getByRole('heading', { level: 1, name: 'Customer support workspace' }),
  ).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'Open the simulated demo' })).toHaveAttribute(
    'href',
    '/demo',
  );
});
