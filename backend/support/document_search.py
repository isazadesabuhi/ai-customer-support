from heapq import nsmallest
from math import sqrt

from rest_framework.exceptions import ValidationError

from .document_vectors_v1 import term_counts
from .models import KnowledgePassage, KnowledgePublication

MAX_SEARCH_CHARACTERS = 500
MAX_SEARCH_RESULTS = 5


def search_documents(query, *, scope="active"):
    if not isinstance(query, str) or not 1 <= len(query) <= MAX_SEARCH_CHARACTERS:
        raise ValidationError({"query": "Provide 1 to 500 characters."})
    terms = term_counts(query)
    if not terms:
        raise ValidationError({"query": "Provide a query containing a word."})
    return rank_document_passages(terms, chatbot_only=scope == "chatbot_approved")


def rank_document_passages(
    terms, *, document_ids=None, limit=MAX_SEARCH_RESULTS, chatbot_only=False
):
    query_norm = sqrt(sum(count * count for count in terms.values()))
    candidates = KnowledgePassage.objects.filter(
        vector__has_any_keys=list(terms)
    ).exclude(document__publication=KnowledgePublication.WITHDRAWN)
    if chatbot_only:
        candidates = candidates.filter(
            document__publication=KnowledgePublication.CHATBOT_APPROVED
        )
    if document_ids is not None:
        candidates = candidates.filter(document_id__in=document_ids)
    rows = candidates.values_list(
        "document_id", "position", "document__filename", "text", "vector"
    )

    def ranked():
        for doc_id, position, filename, text, vector in rows.iterator(chunk_size=200):
            dot = sum(count * vector.get(term, 0) for term, count in terms.items())
            if dot <= 0:
                continue
            score = dot / (query_norm * sqrt(sum(n * n for n in vector.values())))
            yield (-score, doc_id, position, filename, text)

    return [
        {
            "document_id": doc_id,
            "position": position,
            "filename": filename,
            "text": text,
            "score": -negative,
        }
        for negative, doc_id, position, filename, text in nsmallest(limit, ranked())
    ]
