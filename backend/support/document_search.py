from heapq import nsmallest
from math import sqrt

from rest_framework.exceptions import ValidationError

from .document_vectors_v1 import term_counts
from .models import KnowledgePassage


def search_documents(query):
    if not isinstance(query, str) or not 1 <= len(query) <= 500:
        raise ValidationError({"query": "Provide 1 to 500 characters."})
    terms = term_counts(query)
    if not terms:
        raise ValidationError({"query": "Provide a query containing a word."})
    query_norm = sqrt(sum(count * count for count in terms.values()))
    candidates = KnowledgePassage.objects.filter(
        vector__has_any_keys=list(terms)
    ).values_list("document_id", "position", "document__filename", "text", "vector")

    def ranked():
        for doc_id, position, filename, text, vector in candidates.iterator(
            chunk_size=200
        ):
            dot = sum(count * vector.get(term, 0) for term, count in terms.items())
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
        for negative, doc_id, position, filename, text in nsmallest(5, ranked())
    ]
