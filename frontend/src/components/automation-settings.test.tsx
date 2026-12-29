import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { AutomationSettingsPanel } from '@/components/automation-settings';
import * as api from '@/lib/automation-api';

const initial = {
  revision: 3,
  analyze_inbound: true,
  draft_automatically: true,
  escalate_high_urgency: false,
  require_distinct_sender: false,
  route_category: '',
  route_assignee: '',
} satisfies api.AutomationSettings;

afterEach(() => vi.restoreAllMocks());

test('submits the observed revision and configured approval and routing rules', async () => {
  const saved = {
    ...initial,
    require_distinct_sender: true,
    route_category: 'refund',
    route_assignee: 'support-lead',
  } satisfies api.AutomationSettings;
  const request = vi
    .spyOn(api, 'automationSettings')
    .mockResolvedValueOnce(initial)
    .mockResolvedValueOnce({ ...saved, revision: 4 });
  render(<AutomationSettingsPanel />);
  fireEvent.click(await screen.findByRole('checkbox', { name: /different people/ }));
  fireEvent.change(screen.getByRole('combobox', { name: 'Category' }), {
    target: { value: 'refund' },
  });
  fireEvent.change(screen.getByRole('textbox', { name: 'Support username' }), {
    target: { value: 'support-lead' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Save automation settings' }));
  await waitFor(() => expect(request).toHaveBeenLastCalledWith(saved));
  expect(await screen.findByText('Automation settings saved.')).toBeInTheDocument();
});
