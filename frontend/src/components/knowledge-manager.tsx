'use client';

import { FormEvent, useEffect, useRef, useState } from 'react';
import {
  getKnowledgeDocument,
  KnowledgeApiError,
  KnowledgeDocument,
  listKnowledgeDocuments,
  listKnowledgePassages,
  Publication,
  PUBLICATIONS,
  searchKnowledge,
  setKnowledgePublication,
  uploadKnowledgeDocument,
} from '@/lib/knowledge-api';

const publicationLabels = {
  internal: 'Internal',
  chatbot_approved: 'Chatbot approved',
  withdrawn: 'Withdrawn',
};
const card = 'rounded-xl bg-white p-5 shadow-sm';
const control =
  'min-h-11 rounded-md border border-slate-400 px-3 py-2 text-sm focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-700 disabled:opacity-50';
const action = control + ' border-teal-800 font-medium text-teal-900';

function message(error: unknown) {
  return error instanceof KnowledgeApiError
    ? error.message
    : 'The knowledge service is temporarily unavailable.';
}

function Pagination({
  current,
  page,
  onPage,
}: {
  current: { next: string | null; previous: string | null };
  page: number;
  onPage: (page: number) => void;
}) {
  if (!current.next && !current.previous) return null;
  return (
    <div className="mt-3 flex gap-2">
      <button className={action} disabled={!current.previous} onClick={() => onPage(page - 1)}>
        Previous page
      </button>
      <button className={action} disabled={!current.next} onClick={() => onPage(page + 1)}>
        Next page
      </button>
    </div>
  );
}

function DocumentDetail({
  id,
  canChange,
  onChanged,
}: {
  id: string;
  canChange: boolean;
  onChanged: () => void;
}) {
  const [document, setDocument] = useState<KnowledgeDocument | null>(null);
  const [publication, setPublication] = useState<Publication>('internal');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [page, setPage] = useState(1);
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(false);
  const [conflict, setConflict] = useState(false);
  const [passages, setPassages] = useState<Awaited<
    ReturnType<typeof listKnowledgePassages>
  > | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    getKnowledgeDocument(id, controller.signal).then(
      (value) => {
        if (!controller.signal.aborted) {
          setDocument(value);
          setPublication(value.publication);
        }
      },
      (cause) => {
        if (!controller.signal.aborted) setError(message(cause));
      },
    );
    return () => controller.abort();
  }, [id, revision]);
  useEffect(() => {
    const controller = new AbortController();
    listKnowledgePassages(id, page, controller.signal).then(
      (value) => {
        if (!controller.signal.aborted) setPassages(value);
      },
      (cause) => {
        if (!controller.signal.aborted) setError(message(cause));
      },
    );
    return () => controller.abort();
  }, [id, page]);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!document || busy || conflict) return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const saved = await setKnowledgePublication(document, publication);
      setDocument(saved);
      setPublication(saved.publication);
      setNotice('Publication saved.');
      onChanged();
    } catch (cause) {
      setError(message(cause));
      setConflict(cause instanceof KnowledgeApiError && cause.status === 409);
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className={card} aria-label="Document detail">
      {error && (
        <p role="alert" className="text-sm text-rose-900">
          {error}
        </p>
      )}
      {!document && !error && <p role="status">Loading document…</p>}
      {document && (
        <>
          <h2 className="break-words text-lg font-semibold">{document.filename}</h2>
          <p className="mt-1 text-sm">
            {publicationLabels[document.publication]} ·{' '}
            {document.index_status === 'ready' ? 'Indexed' : 'No searchable text'} ·{' '}
            {document.passage_count} passages
          </p>
          {document.semantic_passage_count !== undefined && (
            <p className="mt-1 text-sm text-slate-600">
              Semantic index: {document.semantic_passage_count}/{document.passage_count} passages
            </p>
          )}
          {document.source_format && (
            <p className="mt-1 text-sm text-slate-600">
              {document.source_format.toUpperCase()}
              {document.source_size != null &&
                ' · ' + document.source_size.toLocaleString() + ' bytes'}
            </p>
          )}
          {canChange && (
            <form className="mt-3 flex flex-wrap items-end gap-2" onSubmit={save}>
              <label className="grid gap-1 text-sm font-medium">
                Publication
                <select
                  value={publication}
                  className={control}
                  disabled={busy || conflict}
                  onChange={(event) => {
                    const next = event.target.value as Publication;
                    if (PUBLICATIONS.includes(next)) setPublication(next);
                  }}
                >
                  {PUBLICATIONS.map((option) => (
                    <option key={option} value={option}>
                      {publicationLabels[option]}
                    </option>
                  ))}
                </select>
              </label>
              <button
                type="submit"
                className={action}
                disabled={busy || conflict || publication === document.publication}
              >
                Save publication
              </button>
              {conflict && (
                <button
                  type="button"
                  className={action}
                  onClick={() => {
                    setDocument(null);
                    setError('');
                    setConflict(false);
                    setRevision(revision + 1);
                  }}
                >
                  Reload document
                </button>
              )}
            </form>
          )}
          {notice && (
            <p role="status" className="mt-2 text-sm">
              {notice}
            </p>
          )}
          <h3 className="mt-4 font-medium">Source passages</h3>
          {passages ? (
            <>
              {passages.results.length === 0 && <p>No passages.</p>}
              <ol className="mt-2 divide-y divide-slate-200">
                {passages.results.map((passage) => (
                  <li
                    key={passage.position}
                    className="whitespace-pre-wrap break-words py-3 text-sm"
                  >
                    {passage.source_label && (
                      <p className="mb-1 font-medium">{passage.source_label}</p>
                    )}
                    {passage.text}
                  </li>
                ))}
              </ol>
              <Pagination
                current={passages}
                page={page}
                onPage={(value) => {
                  setPassages(null);
                  setPage(value);
                }}
              />
            </>
          ) : (
            !error && <p role="status">Loading passages…</p>
          )}
        </>
      )}
    </section>
  );
}

export function KnowledgeManager({
  canUpload,
  canChange,
}: {
  canUpload: boolean;
  canChange: boolean;
}) {
  const [documents, setDocuments] = useState<Awaited<
    ReturnType<typeof listKnowledgeDocuments>
  > | null>(null);
  const [page, setPage] = useState(1);
  const [revision, setRevision] = useState(0);
  const [selectedId, setSelectedId] = useState('');
  const [listError, setListError] = useState('');
  const [file, setFile] = useState<File | null>(null);
  const [uploadError, setUploadError] = useState('');
  const [uploadNotice, setUploadNotice] = useState('');
  const [uploading, setUploading] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState('');
  const [scope, setScope] = useState<'active' | 'chatbot_approved'>('active');
  const [results, setResults] = useState<Awaited<ReturnType<typeof searchKnowledge>> | null>(null);
  const [searchError, setSearchError] = useState('');
  const [searching, setSearching] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    listKnowledgeDocuments(page, controller.signal).then(
      (value) => {
        if (!controller.signal.aborted) setDocuments(value);
      },
      (cause) => {
        if (!controller.signal.aborted) setListError(message(cause));
      },
    );
    return () => controller.abort();
  }, [page, revision]);

  function reload() {
    setDocuments(null);
    setListError('');
    setRevision((value) => value + 1);
  }

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file || uploading) return;
    setUploading(true);
    setUploadError('');
    setUploadNotice('');
    try {
      const result = await uploadKnowledgeDocument(file);
      setSelectedId(result.id);
      setFile(null);
      setPage(1);
      reload();
      if (fileInput.current) fileInput.current.value = '';
      setUploadNotice(result.created ? 'Document added.' : 'This document already exists.');
    } catch (cause) {
      setUploadError(message(cause));
    } finally {
      setUploading(false);
    }
  }

  async function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!query.trim() || searching) return;
    setResults(null);
    setSearchError('');
    setSearching(true);
    try {
      setResults(await searchKnowledge(query, scope));
    } catch (cause) {
      setSearchError(message(cause));
    } finally {
      setSearching(false);
    }
  }

  return (
    <div className="knowledge" data-upload={canUpload}>
      {canUpload && (
        <section className={card}>
          <h2 className="text-lg font-semibold">Upload a document</h2>
          <form className="mt-2 flex flex-wrap items-end gap-2" onSubmit={upload}>
            <label className="grid gap-1 text-sm font-medium">
              File (.txt, .md, .pdf, or .docx)
              <input
                ref={fileInput}
                type="file"
                accept=".txt,.md,.pdf,.docx"
                className={control}
                disabled={uploading}
                onChange={(event) => setFile(event.target.files?.[0] ?? null)}
                required
              />
            </label>
            <button type="submit" className={action} disabled={uploading || !file}>
              {uploading ? 'Uploading…' : 'Upload'}
            </button>
          </form>
          {uploadError && (
            <p role="alert" className="mt-2 text-sm text-rose-900">
              {uploadError}
            </p>
          )}
          {uploadNotice && (
            <p role="status" className="mt-2 text-sm">
              {uploadNotice}
            </p>
          )}
        </section>
      )}
      <section className={card}>
        <h2 className="text-lg font-semibold">Search knowledge</h2>
        <form className="mt-2 flex flex-wrap items-end gap-2" onSubmit={search}>
          <label className="grid gap-1 text-sm font-medium">
            Search terms
            <input
              className={control}
              value={query}
              maxLength={500}
              required
              onChange={(event) => setQuery(event.target.value)}
            />
          </label>
          <label className="grid gap-1 text-sm font-medium">
            Search scope
            <select
              className={control}
              value={scope}
              onChange={(event) =>
                setScope(event.target.value === 'chatbot_approved' ? 'chatbot_approved' : 'active')
              }
            >
              <option value="active">All active documents</option>
              <option value="chatbot_approved">Chatbot-approved preview</option>
            </select>
          </label>
          <button type="submit" className={action} disabled={searching}>
            {searching ? 'Searching…' : 'Search'}
          </button>
        </form>
        {searchError && (
          <p role="alert" className="mt-2 text-sm text-rose-900">
            {searchError}
          </p>
        )}
        {results &&
          (results.length ? (
            <ul className="mt-2 divide-y divide-slate-200">
              {results.map((result) => (
                <li
                  key={`${result.document_id}:${result.position}`}
                  className="break-words py-3 text-sm"
                >
                  <button
                    type="button"
                    className="text-left font-medium text-teal-900 underline"
                    onClick={() => setSelectedId(result.document_id)}
                  >
                    {result.filename}
                  </button>
                  <p className="whitespace-pre-wrap">{result.text}</p>
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-2 text-sm">No matching passages.</p>
          ))}
      </section>
      <section className={card}>
        <h2 className="text-lg font-semibold">Documents</h2>
        {listError && (
          <p role="alert" className="mt-2 text-sm text-rose-900">
            {listError}
          </p>
        )}
        {!documents && !listError && (
          <p role="status" className="mt-2 text-sm">
            Loading documents…
          </p>
        )}
        {documents && (
          <>
            {documents.results.length === 0 && <p className="mt-2 text-sm">No documents yet.</p>}
            <ul className="mt-2 divide-y divide-slate-200">
              {documents.results.map((item) => (
                <li key={item.id} className="record" data-publication={item.publication}>
                  <button
                    type="button"
                    className="text-left font-medium text-teal-900 underline"
                    onClick={() => setSelectedId(item.id)}
                  >
                    {item.filename}
                  </button>
                  <p>
                    {publicationLabels[item.publication]} ·{' '}
                    {item.index_status === 'ready' ? 'Indexed' : 'No searchable text'}
                  </p>
                </li>
              ))}
            </ul>
            <Pagination
              current={documents}
              page={page}
              onPage={(value) => {
                setDocuments(null);
                setPage(value);
              }}
            />
          </>
        )}
      </section>
      {selectedId && (
        <DocumentDetail
          key={selectedId}
          id={selectedId}
          canChange={canChange}
          onChanged={() => {
            setResults(null);
            reload();
          }}
        />
      )}
    </div>
  );
}
