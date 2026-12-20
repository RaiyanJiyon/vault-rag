import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from app.services.retrieval.retriever import RetrievedChunk

logger = logging.getLogger(__name__)
INSUFFICIENT_CONTEXT_ANSWER = "I cannot find sufficient information in the available documents to answer this question."

_ONES = {
    "zero": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
}
_TENS = {
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
}
_NUMBER_WORDS = [*_ONES, *_TENS]
for _tens in _TENS:
    for _ones in list(_ONES)[1:10]:
        _NUMBER_WORDS.extend((f"{_tens}-{_ones}", f"{_tens} {_ones}"))

_NUMBER_PATTERN = "|".join(re.escape(word) for word in sorted(_NUMBER_WORDS, key=len, reverse=True))
_QUANTITY_RE = re.compile(
    rf"(?<![\w.])(?P<number>\d+(?:,\d{{3}})*(?:\.\d+)?|{_NUMBER_PATTERN})"
    r"\s+(?P<unit>days?\s+per\s+weeks?|hours?\s+per\s+weeks?|"
    r"days?|weeks?|months?|years?|hours?|minutes?|seconds?|percent|%|"
    r"USD|EUR|GBP|dollars?|times?)\b",
    re.IGNORECASE,
)
_CURRENCY_SYMBOL_RE = re.compile(r"(?<![\w.])(?P<symbol>\$|€|£)\s*(?P<number>\d+(?:,\d{3})*(?:\.\d+)?)\b")
_PLACEHOLDER_RE = re.compile(r"<[A-Z][A-Z0-9_]*_\d+>")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9])|[\r\n]+")
_SOURCE_REFERENCE_RE = re.compile(r"\b(?:Source\s+\[\d+\]|Excerpt\s+\d+\b)", re.IGNORECASE)
_PURE_SOURCE_SENTENCE_RE = re.compile(
    r"^\s*(?:(?:supported\s+by|see|according\s+to|from|per|referenced\s+in)\s+)?"
    r"[\[(]*(?:Source\s+\[\d+\]|Excerpt\s+\d+)(?:\s*(?:,|and)\s*(?:Source\s+\[\d+\]|Excerpt\s+\d+))*[\])]*\.?\s*$",
    re.IGNORECASE,
)
_INLINE_SOURCE_RE = re.compile(
    r"\s*[\[(]*(?:(?:see|supported\s+by|per|from)\s+)?(?:Source\s+\[\d+\]|Excerpt\s+\d+)"
    r"(?:\s*(?:,|and)\s*(?:Source\s+\[\d+\]|Excerpt\s+\d+))*[\])]*",
    re.IGNORECASE,
)
_DANGLING_PIPE_RE = re.compile(r"(?i)(?:\baccording\s+to\s*|\bfrom\s*)?\|\s*(?=(?:page|section)\b)", re.IGNORECASE)
_ATTRIBUTION_META_WORDS = {
    "according",
    "excerpt",
    "excerpts",
    "provided",
    "document",
    "documents",
    "section",
    "page",
    "source",
    "sources",
    "context",
    "cannot",
    "find",
    "sufficient",
    "information",
    "available",
    "answer",
    "question",
}
_CONTEXT_STOP_WORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "been",
    "being",
    "by",
    "can",
    "could",
    "does",
    "for",
    "from",
    "has",
    "have",
    "in",
    "into",
    "is",
    "it",
    "may",
    "must",
    "of",
    "on",
    "or",
    "per",
    "provided",
    "the",
    "their",
    "this",
    "to",
    "up",
    "was",
    "were",
    "will",
    "with",
    "once",
    "every",
    "after",
    "before",
    "during",
    "eligible",
    "roles",
}


@dataclass(frozen=True, slots=True)
class _Quantity:
    value: str
    unit: str
    start: int
    end: int


def _number_value(raw_value: str) -> str:
    raw_value = raw_value.casefold().replace(",", "").replace("-", " ")
    if raw_value.replace(".", "", 1).isdigit():
        return str(float(raw_value)).rstrip("0").rstrip(".") if "." in raw_value else str(int(raw_value))

    parts = raw_value.split()
    if len(parts) == 1:
        return str(_ONES.get(parts[0], _TENS.get(parts[0], raw_value)))
    return str(_TENS[parts[0]] + _ONES[parts[1]])


def _canonical_unit(raw_unit: str) -> str:
    normalized = re.sub(r"\s+", " ", raw_unit.casefold()).strip()
    if normalized in {"day per week", "days per week"}:
        return "day_per_week"
    if normalized in {"hour per week", "hours per week"}:
        return "hour_per_week"
    if normalized in {"dollar", "dollars", "usd"}:
        return "usd"
    if normalized in {"eur", "gbp"}:
        return normalized
    if normalized.endswith("s") and normalized not in {"%"}:
        normalized = normalized[:-1]
    return "percent" if normalized == "%" else normalized


def _quantities(text: str) -> list[_Quantity]:
    quantities = [
        _Quantity(
            value=_number_value(match.group("number")),
            unit=_canonical_unit(match.group("unit")),
            start=match.start(),
            end=match.end(),
        )
        for match in _QUANTITY_RE.finditer(text)
    ]
    for match in _CURRENCY_SYMBOL_RE.finditer(text):
        symbol_unit = {"$": "usd", "€": "eur", "£": "gbp"}[match.group("symbol")]
        quantities.append(
            _Quantity(
                value=_number_value(match.group("number")),
                unit=symbol_unit,
                start=match.start(),
                end=match.end(),
            )
        )
    return quantities


_TERM_SYNONYMS: dict[str, str] = {
    "staff": "employee",
    "worker": "employee",
    "workers": "employee",
    "personnel": "employee",
    "employees": "employee",
    "vacation": "leave",
    "pto": "leave",
    "annually": "year",
    "yearly": "year",
    "annual": "year",
    "years": "year",
    "stipend": "allowance",
    "reimbursement": "allowance",
    "budget": "allowance",
    "telecommute": "remote",
    "remotely": "remote",
}


def _normalize_term(term: str) -> str:
    mapped = _TERM_SYNONYMS.get(term, term)
    if len(mapped) > 4 and mapped.endswith("ies"):
        return mapped[:-3] + "y"
    if len(mapped) > 4 and mapped.endswith("s") and not mapped.endswith("ss"):
        return mapped[:-1]
    return mapped


def _sentence_span(text: str, start: int) -> tuple[int, str]:
    prev = 0
    for match in _SENTENCE_SPLIT_RE.finditer(text):
        if prev <= start <= match.start():
            return prev, text[prev : match.start()]
        prev = match.end()
    return prev, text[prev:]


def _sentence_containing(text: str, start: int) -> str:
    _, sentence = _sentence_span(text, start)
    return sentence


def _extract_terms(fragment: str) -> set[str]:
    cleaned = _QUANTITY_RE.sub(" ", fragment)
    cleaned = _CURRENCY_SYMBOL_RE.sub(" ", cleaned)
    raw_terms = set(re.findall(r"[a-z]{3,}", cleaned.casefold())) - _CONTEXT_STOP_WORDS
    return {_normalize_term(term) for term in raw_terms}


def _context_terms(text: str, start: int, end: int, *, include_heading_if_sparse: bool = False) -> set[str]:
    span_start, sentence = _sentence_span(text, start)
    terms = _extract_terms(sentence)
    if include_heading_if_sparse and len(terms) <= 1 and span_start > 0:
        preceding = text[:span_start].rstrip()
        if preceding:
            prev_line = preceding.splitlines()[-1]
            terms |= _extract_terms(prev_line)
    return terms


def contains_redaction_placeholder(text: str) -> bool:
    """Return True if text repeats a `<TYPE_N>` redaction placeholder."""
    return bool(_PLACEHOLDER_RE.search(text))


def find_unsupported_quantities(
    answer: str,
    chunks: list[RetrievedChunk],
) -> list[str]:
    """Return answer quantities not supported by the same fact in retrieved text."""
    if contains_redaction_placeholder(answer):
        return ["redaction placeholder"]

    source_quantities = [(chunk, quantity) for chunk in chunks for quantity in _quantities(chunk.text)]
    unsupported: list[str] = []

    for quantity in _quantities(answer):
        answer_terms = _context_terms(answer, quantity.start, quantity.end)
        supported = False
        for chunk, source_quantity in source_quantities:
            if quantity.value != source_quantity.value or quantity.unit != source_quantity.unit:
                continue
            if not answer_terms:
                supported = True
                break
            source_terms = _context_terms(
                chunk.text,
                source_quantity.start,
                source_quantity.end,
                include_heading_if_sparse=True,
            )
            if chunk.section and len(source_terms) <= 1:
                source_terms |= _extract_terms(chunk.section)
            if answer_terms & source_terms:
                supported = True
                break
        if not supported:
            original = answer[quantity.start : quantity.end]
            unsupported.append(original)

    return list(dict.fromkeys(unsupported))


def strip_inline_source_references(answer: str) -> str:
    """Remove inline `Source [N]` / `Excerpt N` citations and pipe artifacts while preserving answer prose."""
    kept_lines: list[str] = []
    for line in answer.splitlines():
        sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", line)
        kept: list[str] = []
        for sentence in sentences:
            if _PURE_SOURCE_SENTENCE_RE.match(sentence):
                continue
            cleaned = _INLINE_SOURCE_RE.sub("", sentence) if _SOURCE_REFERENCE_RE.search(sentence) else sentence
            cleaned = _DANGLING_PIPE_RE.sub("According to ", cleaned)
            cleaned = re.sub(r"\s+\|\s+", " ", cleaned)
            cleaned = re.sub(r"\s+([.,;!?])", r"\1", cleaned).strip()
            if cleaned:
                kept.append(cleaned)
        if kept:
            kept_lines.append(" ".join(kept))
    return "\n".join(kept_lines).strip()


def _grounding_tokens(text: str) -> set[str]:
    cleaned = _QUANTITY_RE.sub(" ", text)
    cleaned = _CURRENCY_SYMBOL_RE.sub(" ", cleaned)
    raw = set(re.findall(r"[a-z0-9]{2,}", cleaned.casefold()))
    tokens = raw - _CONTEXT_STOP_WORDS - _ATTRIBUTION_META_WORDS
    return {_normalize_term(t) for t in tokens}


def select_used_chunks(
    answer: str,
    chunks: list[RetrievedChunk],
) -> list[RetrievedChunk]:
    """
    Identify the retrieved chunk(s) that actually ground the generated answer so unused
    candidate documents are excluded from citations.
    """
    stripped = answer.strip()
    if not chunks or not stripped or stripped == INSUFFICIENT_CONTEXT_ANSWER:
        return []

    chunk_profiles: list[tuple[RetrievedChunk, set[str], set[tuple[str, str]], set[str]]] = []
    for chunk in chunks:
        combined = f"{chunk.section or ''} {chunk.text}"
        c_tokens = _grounding_tokens(combined)
        c_quants = {(q.value, q.unit) for q in _quantities(chunk.text)}
        c_nums = set(re.findall(r"\b\d+(?:\.\d+)?\b", chunk.text))
        chunk_profiles.append((chunk, c_tokens, c_quants, c_nums))

    sentences = [s.strip() for s in _SENTENCE_SPLIT_RE.split(stripped) if s.strip()] or [stripped]
    selected_ids: set[str] = set()

    for sentence in sentences:
        s_tokens = _grounding_tokens(sentence)
        s_quants = {(q.value, q.unit) for q in _quantities(sentence)}
        s_nums = set(re.findall(r"\b\d+(?:\.\d+)?\b", sentence))
        if not s_tokens and not s_quants and not s_nums:
            continue

        scored: list[tuple[float, int, str]] = []
        sent_lower = sentence.casefold()
        for chunk, c_tokens, c_quants, c_nums in chunk_profiles:
            overlap = len(s_tokens & c_tokens)
            quant_hits = len(s_quants & c_quants) + len(s_nums & c_nums)
            section_bonus = 0.25 if chunk.section and chunk.section.casefold() in sent_lower else 0.0
            if overlap == 0 and quant_hits == 0 and section_bonus == 0.0:
                continue
            coverage = overlap / max(1, len(s_tokens))
            score = coverage + (0.35 * quant_hits) + section_bonus
            scored.append((score, overlap, chunk.chunk_id))

        if not scored:
            continue
        best_score = max(item[0] for item in scored)
        min_overlap = 1 if len(s_tokens) <= 2 else 2
        for score, overlap, chunk_id in scored:
            if score >= best_score * 0.85 and (overlap >= min_overlap or score >= 0.35):
                selected_ids.add(chunk_id)

    if not selected_ids:
        return [chunks[0]]

    return [chunk for chunk in chunks if chunk.chunk_id in selected_ids]


async def generate_grounded_answer(
    generate: Callable[[str], Awaitable[str]],
    prompt: str,
    chunks: list[RetrievedChunk],
    initial_answer: str | None = None,
) -> str:
    """Generate or validate an answer, retry once on unsupported quantities, and fail closed."""
    answer = initial_answer if initial_answer is not None else await generate(prompt)
    unsupported_quantities = find_unsupported_quantities(answer, chunks)

    if unsupported_quantities:
        logger.warning("Generated answer contains unsupported quantities; retrying with stricter grounding")
        correction_prompt = (
            f"{prompt}\n\n"
            "Correction required: Re-read the excerpts and answer again. Preserve each "
            "number and its unit exactly as attached to the same fact in the source. "
            "Do not combine quantities from separate facts. Omit any quantity that "
            "cannot be verified directly. Do not include source labels or redaction placeholders."
        )
        answer = await generate(correction_prompt)
        if find_unsupported_quantities(answer, chunks):
            logger.error("Corrected answer still contains unsupported quantities; using safe fallback")
            answer = INSUFFICIENT_CONTEXT_ANSWER

    return strip_inline_source_references(answer)
