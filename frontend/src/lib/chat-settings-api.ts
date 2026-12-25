import { API_BASE_URL } from '@/lib/api-config';
import { getCsrfToken } from '@/lib/auth-api';
import type { DraftLanguage } from '@/lib/support-languages';

export type WidgetSettings = {
  id: string;
  revision: number;
  enabled: boolean;
  allowed_origins: string[];
  title: string;
  welcome_text: string;
  accent_color: string;
  default_language: DraftLanguage;
  supported_languages: DraftLanguage[];
  office_timezone: string;
  office_days: number[];
  office_start: string;
  office_end: string;
  handoff_enabled: boolean;
  automated_replies: boolean;
};

async function request(path: string, method?: 'POST' | 'PATCH', data?: unknown) {
  const response = await fetch(`${API_BASE_URL}/chat-settings/${path}`, {
    cache: 'no-store',
    credentials: 'include',
    ...(method && {
      method,
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': await getCsrfToken() },
      body: JSON.stringify(data ?? {}),
    }),
  });
  if (response.status === 409)
    throw new Error('Settings changed. Reload the selected widget before saving.');
  if (response.status === 400) {
    const body = await response.json();
    const message = Object.values(body)
      .flat()
      .find((item) => typeof item === 'string');
    throw new Error(typeof message === 'string' ? message : 'Check the widget settings.');
  }
  if (!response.ok) throw new Error('Widget settings are unavailable.');
  return response.json();
}

export function listChatWidgets(
  page: number,
): Promise<{ results: WidgetSettings[]; next: string | null }> {
  return request(`?page=${page}`);
}

export function createChatWidget(): Promise<WidgetSettings> {
  return request('', 'POST');
}

export function readChatWidget(id: string): Promise<WidgetSettings> {
  return request(`${encodeURIComponent(id)}/`);
}

export function updateChatWidget(settings: WidgetSettings): Promise<WidgetSettings> {
  const { id, ...fields } = settings;
  return request(`${encodeURIComponent(id)}/`, 'PATCH', fields);
}
