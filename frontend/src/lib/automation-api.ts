import { API_BASE_URL } from '@/lib/api-config';
import { getCsrfToken } from '@/lib/auth-api';

export const routingCategories = {
  shipping: 'Shipping',
  refund: 'Refund',
  billing: 'Billing',
  product: 'Product',
  account: 'Account',
  general: 'General',
  other: 'Other',
};

export type AutomationSettings = {
  revision: number;
  analyze_inbound: boolean;
  draft_automatically: boolean;
  escalate_high_urgency: boolean;
  require_distinct_sender: boolean;
  route_category: keyof typeof routingCategories | '';
  route_assignee: string;
};

export async function automationSettings(
  settings?: AutomationSettings,
): Promise<AutomationSettings> {
  const response = await fetch(`${API_BASE_URL}/automation/settings/`, {
    cache: 'no-store',
    credentials: 'include',
    ...(settings && {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json', 'X-CSRFToken': await getCsrfToken() },
      body: JSON.stringify(settings),
    }),
  });
  if (response.status === 409) throw new Error('Settings changed. Reload before saving.');
  if (response.status === 400)
    throw new Error('Choose a routing category and an active support username, or clear both.');
  if (response.status === 403) throw new Error('Manager access is required to manage automation.');
  if (!response.ok) throw new Error('Automation settings are temporarily unavailable.');
  const value = await response.json();
  if (
    !value ||
    !Number.isSafeInteger(value.revision) ||
    value.revision < 0 ||
    typeof value.analyze_inbound !== 'boolean' ||
    typeof value.draft_automatically !== 'boolean' ||
    typeof value.escalate_high_urgency !== 'boolean' ||
    typeof value.require_distinct_sender !== 'boolean' ||
    typeof value.route_assignee !== 'string' ||
    typeof value.route_category !== 'string' ||
    (value.route_category !== '' && !Object.hasOwn(routingCategories, value.route_category))
  )
    throw new Error('Could not read the automation settings.');
  return value;
}
