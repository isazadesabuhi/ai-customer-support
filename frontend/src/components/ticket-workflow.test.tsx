import { fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { TicketWorkflow } from '@/components/ticket-workflow';
import * as auth from '@/lib/auth-api';

const ticket = {
  status: 'open',
  assignee: null,
  escalated_at: null,
  escalation_reason: '',
  updated_at: '2026-01-01T10:00:00Z',
};

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

test('assigns using the observed revision and surfaces a stale ticket conflict', async () => {
  vi.spyOn(auth, 'getCsrfToken').mockResolvedValue('test-csrf');
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    if (url.includes('/events/')) return Response.json({ results: [], next: null });
    if (init?.method === 'PATCH') {
      return Response.json(
        { detail: 'The ticket changed. Reload it before applying this action.' },
        { status: 409 },
      );
    }
    return Response.json(ticket);
  });
  vi.stubGlobal('fetch', fetchMock);
  render(
    <TicketWorkflow id="27a8754e-3156-46c9-b205-21e18fe8a42a" canChange onChanged={vi.fn()} />,
  );
  const username = await screen.findByLabelText('Assignee username');
  fireEvent.change(username, { target: { value: 'alex' } });
  fireEvent.click(screen.getByRole('button', { name: 'Assign' }));
  expect(await screen.findByRole('alert')).toHaveTextContent('The ticket changed');
  expect(fetchMock).toHaveBeenLastCalledWith(
    expect.stringContaining('/workflow/'),
    expect.objectContaining({
      method: 'PATCH',
      body: JSON.stringify({
        action: 'assign',
        expected_updated_at: ticket.updated_at,
        assignee: 'alex',
      }),
    }),
  );
  expect(screen.getByRole('button', { name: 'Reload ticket' })).toBeInTheDocument();
});
