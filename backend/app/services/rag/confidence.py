import re

from app.services.retrieval.retriever import RetrievedChunk

_TOKEN_RE = re.compile(r"\b[a-zA-Z0-9_-]{2,}\b")

# Common English stop words to filter out before computing query term overlap
STOP_WORDS: set[str] = {
    "a",
    "about",
    "above",
    "after",
    "again",
    "against",
    "all",
    "am",
    "an",
    "and",
    "any",
    "are",
    "aren",
    "aren't",
    "as",
    "at",
    "be",
    "because",
    "been",
    "before",
    "being",
    "below",
    "between",
    "both",
    "but",
    "by",
    "can",
    "cannot",
    "could",
    "did",
    "do",
    "does",
    "doing",
    "down",
    "during",
    "each",
    "few",
    "for",
    "from",
    "further",
    "had",
    "has",
    "have",
    "having",
    "he",
    "her",
    "here",
    "hers",
    "herself",
    "him",
    "himself",
    "his",
    "how",
    "i",
    "if",
    "in",
    "into",
    "is",
    "isn",
    "isn't",
    "it",
    "its",
    "itself",
    "me",
    "more",
    "most",
    "my",
    "myself",
    "no",
    "nor",
    "not",
    "of",
    "off",
    "on",
    "once",
    "only",
    "or",
    "other",
    "ought",
    "our",
    "ours",
    "ourselves",
    "out",
    "over",
    "own",
    "same",
    "she",
    "should",
    "so",
    "some",
    "such",
    "than",
    "that",
    "the",
    "their",
    "theirs",
    "them",
    "themselves",
    "then",
    "there",
    "these",
    "they",
    "this",
    "those",
    "through",
    "to",
    "too",
    "under",
    "until",
    "up",
    "very",
    "was",
    "we",
    "were",
    "what",
    "when",
    "where",
    "which",
    "while",
    "who",
    "whom",
    "why",
    "with",
    "would",
    "you",
    "your",
    "yours",
    "yourself",
    "yourselves",
}


def _normalize_confidence_token(token: str) -> str:
    if len(token) > 5 and token.endswith("ies"):
        return token[:-3] + "y"
    if len(token) > 5 and token.endswith("ing"):
        return token[:-3]
    if len(token) > 4 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def calculate_confidence_score(query: str, chunks: list[RetrievedChunk]) -> int:
    """
    Calculate normalized confidence score (0-100%) based on normalized word-token overlap
    between deduplicated significant query terms and retrieved chunk tokens.
    """
    if not chunks:
        return 0

    query_tokens = _TOKEN_RE.findall(query.lower())
    significant_tokens = {_normalize_confidence_token(t) for t in query_tokens if t not in STOP_WORDS}

    if not significant_tokens:
        return 0

    chunk_tokens: set[str] = set()
    for chunk in chunks:
        combined = f"{chunk.section or ''} {chunk.text}"
        for tok in _TOKEN_RE.findall(combined.lower()):
            chunk_tokens.add(tok)
            chunk_tokens.add(_normalize_confidence_token(tok))

    matches = sum(1 for token in significant_tokens if token in chunk_tokens)
    coverage_ratio = matches / len(significant_tokens)

    return max(0, min(100, round(coverage_ratio * 100)))
