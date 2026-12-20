"""Passage format shared by ingestion and the 0007 backfill migration."""

import re
from collections import Counter


def term_counts(text):
    return Counter(re.findall(r"\w+", text.casefold()))


def passages(content):
    start = 0
    while start < len(content):
        end = min(start + 1000, len(content))
        if end < len(content) and not content[end].isspace():
            end = next(
                (i + 1 for i in range(end - 1, start, -1) if content[i].isspace()),
                end,
            )
        text = content[start:end]
        yield text, term_counts(text)
        start = end
