import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { KnowledgeManager } from '@/components/knowledge-manager';
import * as api from '@/lib/knowledge-api';

const document = {
  id: '27a8754e-3156-46c9-b205-21e18fe8a42a',
  filename: 'refund.md',
  publication: 'internal' as const,
  updated_at: '2026-01-02T10:00:00Z',
  passage_count: 1,
  semantic_passage_count: 1,
  index_status: 'ready' as const,
};
const page = <T,>(...results: T[]) => ({ results, next: null, previous: null });
afterEach(() => vi.restoreAllMocks());

test('uploads a source, inspects text and saves chatbot approval', async () => {
  const uploaded = vi
    .spyOn(api, 'uploadKnowledgeDocument')
    .mockResolvedValue({ id: document.id, created: true });
  vi.spyOn(api, 'listKnowledgeDocuments').mockResolvedValue(page(document));
  vi.spyOn(api, 'getKnowledgeDocument').mockResolvedValue(document);
  vi.spyOn(api, 'listKnowledgePassages').mockResolvedValue(
    page({ position: 0, text: '<em>Refund policy</em>', source_label: 'Page 1' }),
  );
  const publish = vi
    .spyOn(api, 'setKnowledgePublication')
    .mockResolvedValue({ ...document, publication: 'chatbot_approved' });
  render(<KnowledgeManager canUpload canChange />);
  const file = new File(['Refund policy'], 'refund.pdf');
  fireEvent.change(screen.getByLabelText('File (.txt, .md, .pdf, or .docx)'), {
    target: { files: [file] },
  });
  expect(screen.getByRole('button', { name: 'Upload' })).toBeEnabled();
  fireEvent.submit(screen.getByLabelText('File (.txt, .md, .pdf, or .docx)').closest('form')!);
  expect(await screen.findByText('<em>Refund policy</em>')).toBeInTheDocument();
  expect(screen.getByText('Page 1')).toBeInTheDocument();
  expect(screen.getByText('Semantic index: 1/1 passages')).toBeInTheDocument();
  expect(uploaded).toHaveBeenCalledWith(file);
  fireEvent.change(screen.getByLabelText('Publication'), { target: { value: 'chatbot_approved' } });
  fireEvent.click(screen.getByRole('button', { name: 'Save publication' }));
  expect(await screen.findByText('Publication saved.')).toBeInTheDocument();
  expect(publish).toHaveBeenCalledWith(document, 'chatbot_approved');
});

test('provides a private approved-only preview and displays upload failures', async () => {
  vi.spyOn(api, 'listKnowledgeDocuments').mockResolvedValue(page());
  const search = vi.spyOn(api, 'searchKnowledge').mockResolvedValue([]);
  vi.spyOn(api, 'uploadKnowledgeDocument').mockRejectedValue(
    new api.KnowledgeApiError('Upload a valid UTF-8 text file.', 400),
  );
  render(<KnowledgeManager canUpload canChange={false} />);
  fireEvent.change(screen.getByLabelText('Search terms'), { target: { value: 'refund' } });
  fireEvent.change(screen.getByLabelText('Search scope'), {
    target: { value: 'chatbot_approved' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Search' }));
  await waitFor(() => expect(search).toHaveBeenCalledWith('refund', 'chatbot_approved'));
  expect(await screen.findByText('No matching passages.')).toBeInTheDocument();
  fireEvent.change(screen.getByLabelText('File (.txt, .md, .pdf, or .docx)'), {
    target: { files: [new File(['test'], 'invalid.md')] },
  });
  fireEvent.submit(screen.getByLabelText('File (.txt, .md, .pdf, or .docx)').closest('form')!);
  expect(await screen.findByRole('alert')).toHaveTextContent('Upload a valid UTF-8 text file.');
  expect(screen.queryByRole('button', { name: 'Save publication' })).not.toBeInTheDocument();
});
