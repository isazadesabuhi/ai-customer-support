import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { CustomerProfileView, CustomersDirectory } from '@/components/customer-profiles';
import * as api from '@/lib/customer-api';

vi.mock('next/navigation', () => ({ useRouter: () => ({ push: vi.fn() }) }));

const profile = {
  id: '27a8754e-3156-46c9-b205-21e18fe8a42a',
  name: 'Ada Example',
  email: 'ada@example.test',
  created_at: '2026-01-02T10:00:00Z',
  updated_at: '2026-01-02T10:00:00.123456Z',
  account_reference: { id: '7', is_active: true },
};

afterEach(() => vi.restoreAllMocks());

test('searches and links directory results to customer profiles', async () => {
  const list = vi.spyOn(api, 'listCustomers').mockResolvedValue({
    results: [profile],
    next: null,
    previous: null,
  });
  render(<CustomersDirectory canCreate={false} />);
  expect(await screen.findByRole('link', { name: profile.name })).toHaveAttribute(
    'href',
    `/customers/${profile.id}`,
  );
  fireEvent.change(screen.getByLabelText('Name or email'), { target: { value: ' ada@ ' } });
  fireEvent.click(screen.getByRole('button', { name: 'Search customers' }));
  await waitFor(() => expect(list).toHaveBeenLastCalledWith('ada@', 1, expect.any(AbortSignal)));
  expect(screen.queryByRole('button', { name: 'Create customer' })).not.toBeInTheDocument();
});

test('shows account reference and reloads a profile after a stale edit', async () => {
  const get = vi
    .spyOn(api, 'getCustomer')
    .mockResolvedValueOnce(profile)
    .mockResolvedValueOnce({
      ...profile,
      name: 'Updated Elsewhere',
      updated_at: '2026-01-02T10:00:01.123456Z',
    });
  const save = vi
    .spyOn(api, 'saveCustomer')
    .mockRejectedValue(new api.CustomerApiError('Profile changed.', 'stale_profile'));
  render(<CustomerProfileView customerId={profile.id} canChange canViewHistory={false} />);
  expect(await screen.findByText('Workspace account reference 7 (active)')).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText('Name'), { target: { value: 'My Edit' } });
  fireEvent.click(screen.getByRole('button', { name: 'Save profile' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('Profile changed.');
  expect(save).toHaveBeenCalledWith({ name: 'My Edit', email: profile.email }, profile);
  expect(screen.getByRole('button', { name: 'Save profile' })).toBeDisabled();
  fireEvent.click(screen.getByRole('button', { name: 'Reload profile' }));
  expect(await screen.findByRole('heading', { name: 'Updated Elsewhere' })).toBeInTheDocument();
  expect(get).toHaveBeenCalledTimes(2);
});
