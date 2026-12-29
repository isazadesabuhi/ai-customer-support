import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { ChatWidgetSettings } from '@/components/chat-widget-settings';
import * as api from '@/lib/chat-settings-api';

const widget: api.WidgetSettings = {
  id: '023802f6-6b6d-40c5-bcc2-f78d7bf2daa6',
  enabled: false,
  revision: 3,
  allowed_origins: [],
  title: 'Help',
  welcome_text: '',
  accent_color: '#174e55',
  default_language: 'en',
  supported_languages: ['en', 'fr'],
  office_timezone: 'UTC',
  office_start: '09:00',
  office_end: '17:00',
  office_days: [],
  handoff_enabled: true,
  automated_replies: false,
};

afterEach(() => vi.restoreAllMocks());

test('chooses a widget and saves its origins, default language and revision', async () => {
  vi.spyOn(api, 'listChatWidgets').mockResolvedValue({ results: [widget], next: null });
  const updated = {
    ...widget,
    allowed_origins: ['https://shop.example.test'],
    default_language: 'fr',
  } as const;
  const save = vi
    .spyOn(api, 'updateChatWidget')
    .mockResolvedValue({ ...updated, allowed_origins: [...updated.allowed_origins], revision: 4 });
  render(<ChatWidgetSettings />);
  fireEvent.change(await screen.findByLabelText('Existing widgets'), {
    target: { value: widget.id },
  });
  fireEvent.change(screen.getByLabelText('Approved origins, one per line'), {
    target: { value: 'https://shop.example.test\n' },
  });
  fireEvent.change(screen.getByLabelText('Default language'), { target: { value: 'fr' } });
  fireEvent.click(screen.getByRole('button', { name: 'Save widget settings' }));
  await waitFor(() => expect(save).toHaveBeenLastCalledWith(updated));
  expect(await screen.findByText('Widget settings saved.')).toBeInTheDocument();
});

test('previews unsaved welcome text without publishing it', async () => {
  vi.spyOn(api, 'listChatWidgets').mockResolvedValue({ results: [widget], next: null });
  const save = vi.spyOn(api, 'updateChatWidget');
  render(<ChatWidgetSettings />);
  fireEvent.change(await screen.findByLabelText('Existing widgets'), {
    target: { value: widget.id },
  });
  fireEvent.change(screen.getByLabelText('Welcome message'), {
    target: { value: 'How can we help?' },
  });
  const preview = screen.getByRole('complementary', { name: 'Widget preview' });
  expect(preview).toHaveTextContent('How can we help?');
  expect(save).not.toHaveBeenCalled();
});
