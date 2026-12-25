import { getCsrfToken } from '@/lib/auth-api';
import { API_BASE_URL } from '@/lib/api-config';
import { isConversationId } from '@/lib/conversations-api';

export const PUBLICATIONS = ['internal', 'chatbot_approved', 'withdrawn'] as const;
export type Publication = (typeof PUBLICATIONS)[number];
export type KnowledgeDocument = {
  id: string;
  filename: string;
  publication: Publication;
  updated_at: string;
  passage_count: number;
  semantic_passage_count?: number;
  index_status: 'ready' | 'unsearchable';
  source_format?: string;
  source_size?: number | null;
};
type Page<T> = { results: T[]; next: string | null; previous: string | null };
export type Passage = { position: number; text: string; source_label?: string | null };
export type SearchResult = Passage & { document_id: string; filename: string; score: number };

export class KnowledgeApiError extends Error {
  constructor(
    message: string,
    readonly status?: number,
  ) {
    super(message);
    this.name = 'KnowledgeApiError';
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value);
}

function invalid(): KnowledgeApiError {
  return new KnowledgeApiError('The knowledge service returned invalid data.');
}

function readDocument(value: unknown): KnowledgeDocument {
  if (
    !isRecord(value) ||
    typeof value.id !== 'string' ||
    !isConversationId(value.id) ||
    typeof value.filename !== 'string' ||
    !value.filename.trim() ||
    !PUBLICATIONS.includes(value.publication as Publication) ||
    typeof value.updated_at !== 'string' ||
    !Number.isFinite(Date.parse(value.updated_at)) ||
    typeof value.passage_count !== 'number' ||
    !Number.isInteger(value.passage_count) ||
    value.passage_count < 0 ||
    (value.semantic_passage_count !== undefined &&
      (typeof value.semantic_passage_count !== 'number' ||
        !Number.isInteger(value.semantic_passage_count) ||
        value.semantic_passage_count < 0 ||
        value.semantic_passage_count > value.passage_count)) ||
    (value.index_status !== 'ready' && value.index_status !== 'unsearchable') ||
    (value.source_format !== undefined && typeof value.source_format !== 'string') ||
    (value.source_size != null &&
      (typeof value.source_size !== 'number' ||
        !Number.isSafeInteger(value.source_size) ||
        value.source_size < 0))
  )
    throw invalid();
  return value as KnowledgeDocument;
}

function readPassage(value: unknown): Passage {
  if (
    !isRecord(value) ||
    typeof value.position !== 'number' ||
    !Number.isInteger(value.position) ||
    value.position < 0 ||
    typeof value.text !== 'string' ||
    (value.source_label != null && typeof value.source_label !== 'string')
  )
    throw invalid();
  return {
    position: value.position,
    text: value.text,
    ...(value.source_label !== undefined && { source_label: value.source_label }),
  };
}

function readPage<T>(value: unknown, read: (item: unknown) => T): Page<T> {
  if (
    !isRecord(value) ||
    !Array.isArray(value.results) ||
    !(value.next === null || typeof value.next === 'string') ||
    !(value.previous === null || typeof value.previous === 'string')
  )
    throw invalid();
  return { results: value.results.map(read), next: value.next, previous: value.previous };
}

async function request(path: string, init?: RequestInit) {
  const response = await fetch(`${API_BASE_URL}/knowledge-documents/${path}`, {
    credentials: 'include',
    cache: 'no-store',
    ...init,
  });
  const value: unknown = await response.json().catch(() => undefined);
  if (response.ok) return { value, status: response.status };
  const detail =
    isRecord(value) && typeof value.detail === 'string' && value.detail.length <= 300
      ? value.detail
      : null;
  if (response.status === 403)
    throw new KnowledgeApiError('You do not have access to this knowledge operation.', 403);
  if ([400, 409, 413, 415].includes(response.status)) {
    throw new KnowledgeApiError(
      detail ?? 'Check the file or search and try again.',
      response.status,
    );
  }
  throw new KnowledgeApiError('The knowledge service is temporarily unavailable.', response.status);
}

async function write(
  path: string,
  method: 'POST' | 'PATCH',
  body: BodyInit,
  headers: Record<string, string>,
) {
  const csrf = await getCsrfToken();
  return request(path, { method, body, headers: { ...headers, 'X-CSRFToken': csrf } });
}

function docPath(id: string) {
  if (!isConversationId(id)) throw invalid();
  return `${encodeURIComponent(id)}/`;
}

export async function listKnowledgeDocuments(page: number, signal: AbortSignal) {
  return readPage((await request(`?management=1&page=${page}`, { signal })).value, readDocument);
}

export async function getKnowledgeDocument(id: string, signal?: AbortSignal) {
  const result = readDocument((await request(docPath(id), { signal })).value);
  if (result.id.toLowerCase() !== id.toLowerCase()) throw invalid();
  return result;
}

export async function listKnowledgePassages(id: string, page: number, signal: AbortSignal) {
  return readPage(
    (await request(`${docPath(id)}passages/?page=${page}`, { signal })).value,
    readPassage,
  );
}

export async function uploadKnowledgeDocument(file: File) {
  const filename = encodeURIComponent(file.name).replace(/'/g, '%27');
  const { value, status } = await write('', 'POST', file, {
    'Content-Type': 'application/octet-stream',
    'Content-Disposition': `attachment; filename*=UTF-8''${filename}`,
  });
  if (!isRecord(value) || typeof value.id !== 'string' || !isConversationId(value.id))
    throw invalid();
  return { id: value.id, created: status === 201 };
}

export async function setKnowledgePublication(
  document: KnowledgeDocument,
  publication: Publication,
) {
  const result = await write(
    docPath(document.id),
    'PATCH',
    JSON.stringify({
      publication,
      expected_updated_at: document.updated_at,
    }),
    { 'Content-Type': 'application/json' },
  );
  const saved = readDocument(result.value);
  if (saved.id !== document.id) throw invalid();
  return saved;
}

export async function searchKnowledge(
  query: string,
  scope: 'active' | 'chatbot_approved',
): Promise<SearchResult[]> {
  const { value } = await write('search/', 'POST', JSON.stringify({ query, scope }), {
    'Content-Type': 'application/json',
  });
  if (!isRecord(value) || !Array.isArray(value.results)) throw invalid();
  return value.results.map((match: unknown) => {
    const passage = readPassage(match);
    if (
      !isRecord(match) ||
      typeof match.document_id !== 'string' ||
      !isConversationId(match.document_id) ||
      typeof match.filename !== 'string' ||
      typeof match.score !== 'number' ||
      !Number.isFinite(match.score)
    )
      throw invalid();
    return {
      ...passage,
      document_id: match.document_id,
      filename: match.filename,
      score: match.score,
    };
  });
}
