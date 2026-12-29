import { getCsrfToken } from '@/lib/auth-api';
import { API_BASE_URL } from '@/lib/api-config';
import { isConversationId, validateConversationPage } from '@/lib/conversations-api';

export type CustomerContact = { name: string; email: string };
export type CustomerRecord = CustomerContact & {
  id: string;
  created_at: string;
  updated_at: string;
};
export type CustomerProfile = CustomerRecord & {
  account_reference: { id: string; is_active: boolean } | null;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function isDate(value: unknown): value is string {
  return typeof value === 'string' && Number.isFinite(Date.parse(value));
}

export class CustomerApiError extends Error {
  constructor(
    message: string,
    readonly code = 'unavailable',
  ) {
    super(message);
    this.name = 'CustomerApiError';
  }
}

function invalid(): CustomerApiError {
  return new CustomerApiError('The customer service returned invalid data.');
}

function validateCustomer(value: unknown): CustomerRecord {
  if (
    !isRecord(value) ||
    typeof value.id !== 'string' ||
    !isConversationId(value.id) ||
    typeof value.name !== 'string' ||
    !value.name.trim() ||
    typeof value.email !== 'string' ||
    !value.email.trim() ||
    !isDate(value.created_at) ||
    !isDate(value.updated_at)
  )
    throw invalid();
  return {
    id: value.id,
    name: value.name,
    email: value.email,
    created_at: value.created_at,
    updated_at: value.updated_at,
  };
}

function validateProfile(value: unknown, customerId?: string): CustomerProfile {
  const customer = validateCustomer(value);
  if (!isRecord(value) || (customerId && customer.id.toLowerCase() !== customerId.toLowerCase())) {
    throw invalid();
  }
  const reference = value.account_reference;
  if (reference === null) return { ...customer, account_reference: null };
  if (
    !isRecord(reference) ||
    typeof reference.id !== 'string' ||
    !/^[1-9]\d*$/.test(reference.id) ||
    typeof reference.is_active !== 'boolean'
  )
    throw invalid();
  return { ...customer, account_reference: { id: reference.id, is_active: reference.is_active } };
}

async function request(path: string, init?: RequestInit): Promise<unknown> {
  const response = await fetch(`${API_BASE_URL}/customers/${path}`, {
    credentials: 'include',
    cache: 'no-store',
    ...init,
  });
  const value: unknown = await response.json().catch(() => undefined);
  if (response.ok) return value;
  if (response.status === 403)
    throw new CustomerApiError('You do not have access to this customer operation.', 'forbidden');
  if (response.status === 404) throw new CustomerApiError('Customer not found.', 'not_found');
  if (response.status === 409 && isRecord(value)) {
    if (value.code === 'stale_profile')
      throw new CustomerApiError('This profile changed. Reload it before saving.', 'stale_profile');
    if (value.code === 'duplicate_email')
      throw new CustomerApiError('A customer with this email already exists.', 'duplicate_email');
  }
  if (response.status === 400)
    throw new CustomerApiError(
      'Check the customer information or search and try again.',
      'invalid',
    );
  throw new CustomerApiError('The customer service is temporarily unavailable.');
}

function customerPath(id: string): string {
  if (!isConversationId(id)) throw new CustomerApiError('Customer not found.', 'not_found');
  return `${encodeURIComponent(id)}/`;
}

export async function listCustomers(query: string, page: number, signal: AbortSignal) {
  const params = new URLSearchParams({ page: String(page) });
  if (query) params.set('q', query);
  const value = await request(`?${params}`, { signal });
  if (
    !isRecord(value) ||
    !Array.isArray(value.results) ||
    !(value.next === null || typeof value.next === 'string') ||
    !(value.previous === null || typeof value.previous === 'string')
  )
    throw invalid();
  return {
    results: value.results.map(validateCustomer),
    next: value.next,
    previous: value.previous,
  };
}

export async function getCustomer(id: string, signal: AbortSignal) {
  return validateProfile(await request(customerPath(id), { signal }), id);
}

export async function listCustomerConversations(id: string, page: number, signal: AbortSignal) {
  const value = validateConversationPage(
    await request(`${customerPath(id)}conversations/?page=${page}`, { signal }),
  );
  if (value.results.some(({ customer }) => customer.id.toLowerCase() !== id.toLowerCase()))
    throw invalid();
  return value;
}

export async function saveCustomer(contact: CustomerContact, existing?: CustomerRecord) {
  const csrf = await getCsrfToken();
  const value = await request(existing ? customerPath(existing.id) : '', {
    method: existing ? 'PATCH' : 'POST',
    headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf },
    body: JSON.stringify(
      existing ? { ...contact, expected_updated_at: existing.updated_at } : contact,
    ),
  });
  return validateProfile(value, existing?.id);
}
