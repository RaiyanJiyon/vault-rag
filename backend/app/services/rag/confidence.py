import re

from app.services.retrieval.retriever import RetrievedChunk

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


def calculate_confidence_score(query: str, chunks: list[RetrievedChunk]) -> int:
    """
    Calculate normalized confidence score (0–100%) based on query-term coverage
    in retrieved chunks per FR-AI-004 and SRS specification.
    """
    if not chunks:
        return 0

    # Extract distinct alphanumeric tokens from query
    tokens = re.findall(r"\b[a-zA-Z0-9_-]{2,}\b", query.lower())
    significant_tokens = [t for t in tokens if t not in STOP_WORDS]

    if not significant_tokens:
        return 80  # Default baseline for short/generic queries with matching chunks

    # Aggregate all chunk text
    combined_chunk_text = " ".join(c.text.lower() for c in chunks)

    # Count how many query terms are present in the retrieved chunks
    matches = sum(1 for token in significant_tokens if token in combined_chunk_text)
    coverage_ratio = matches / len(significant_tokens)

    return max(0, min(100, round(coverage_ratio * 100)))
