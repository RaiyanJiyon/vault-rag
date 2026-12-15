import re
from decimal import Decimal

from presidio_analyzer import AnalyzerEngine, RecognizerRegistry, RecognizerResult

from app.core.config import settings
from app.services.redaction.placeholder import (
    DocumentRedactionContext,
    RedactionLogEntry,
)
from app.services.redaction.recognizers import CUSTOM_RECOGNIZERS

_NON_PERSON_TERMS = {"bereavement"}
_POLICY_DATE_CONTEXT = re.compile(
    r"\b(?:annual leave|sick leave|parental leave|bereavement leave|"
    r"carry(?:ing)? over|carried over|remote(?:ly)?|home office allowance|"
    r"core working hours|working hours|calendar year|per week|days per week|"
    r"used by|next year|takes?\s+effect|effective(?:\s+date|\s+from)?|"
    r"fiscal\s+year|probation|notice\s+period|rotate[sd]?)\b",
    re.IGNORECASE,
)
_POLICY_BUDGET_CONTEXT = re.compile(
    r"\b(?:equipment\s+budget|equipment\s+allowance|home\s+office\s+allowance|"
    r"stipend|reimbursement|travel\s+budget|expense\s+limit|training\s+budget|"
    r"deductible|storage\s+quota)\b",
    re.IGNORECASE,
)
_COMPENSATION_CONTEXT = re.compile(
    r"\b(?:salary|salaries|compensation|remuneration|earns?|base\s+pay|"
    r"annual\s+pay|bonus(?:es)?|payroll|paycheck|payslip|wages?|ctc|total\s+comp)\b",
    re.IGNORECASE,
)
_OFFICE_LOCATION_SUFFIX = re.compile(
    r"^\s*(?:office|headquarters|hq|branch|campus|region|zone|datacenter|data\s+center)\b",
    re.IGNORECASE,
)


def _resolve_overlaps(results: list[RecognizerResult]) -> list[RecognizerResult]:
    """
    Resolve overlapping/nested entity spans deterministically by preferring:
    1. Highest confidence score
    2. Longest span length
    3. Earliest start offset
    Returns non-overlapping spans sorted left-to-right.
    """
    ranked = sorted(
        results,
        key=lambda r: (-r.score, -(r.end - r.start), r.start),
    )
    selected: list[RecognizerResult] = []
    for candidate in ranked:
        if any(not (candidate.end <= existing.start or candidate.start >= existing.end) for existing in selected):
            continue
        selected.append(candidate)

    return sorted(selected, key=lambda r: r.start)


class RedactionEngine:
    """Enterprise PII and sensitive data redaction engine using Microsoft Presidio."""

    def __init__(self, confidence_threshold: float = settings.redaction_confidence_threshold) -> None:
        self.confidence_threshold = confidence_threshold

        # Initialize recognizer registry with defaults + custom recognizers
        registry = RecognizerRegistry()
        registry.load_predefined_recognizers()

        for recognizer in CUSTOM_RECOGNIZERS:
            registry.add_recognizer(recognizer)

        self.analyzer = AnalyzerEngine(registry=registry)
        self.entities = self.analyzer.get_supported_entities(language="en")

    def redact(
        self,
        text: str,
        context: DocumentRedactionContext,
    ) -> tuple[str, list[RedactionLogEntry]]:
        """
        Analyze text, resolve overlapping spans, replace detected entities with deterministic
        per-document placeholders in a single left-to-right pass, and generate redaction logs.
        """
        if not text.strip():
            return text, []

        # 1. Analyze text with Presidio
        results = self.analyzer.analyze(
            text=text,
            language="en",
            entities=self.entities,
            score_threshold=self.confidence_threshold,
        )

        # Preserve dates and durations only when they are part of recognizable policy
        # language. Keep general date redaction active for unrelated personal dates.
        filtered_results: list[RecognizerResult] = []
        for result in results:
            context_start = max(0, result.start - 60)
            context_end = min(len(text), result.end + 60)
            window = text[context_start:context_end]

            if result.entity_type == "DATE_TIME" and _POLICY_DATE_CONTEXT.search(window):
                continue

            if result.entity_type == "SALARY" and _POLICY_BUDGET_CONTEXT.search(window) and not _COMPENSATION_CONTEXT.search(window):
                continue

            if result.entity_type == "LOCATION" and _OFFICE_LOCATION_SUFFIX.match(text[result.end : min(len(text), result.end + 25)]):
                continue

            # Presidio's general PERSON NER can mistake policy headings for names.
            if result.entity_type == "PERSON" and text[result.start : result.end].strip().casefold() in _NON_PERSON_TERMS:
                continue

            filtered_results.append(result)

        results = filtered_results

        if not results:
            return text, []

        # 2. Resolve overlapping/nested spans before replacement
        resolved = _resolve_overlaps(results)

        # 3. Build redacted string left-to-right with exact redacted offsets
        parts: list[str] = []
        log_entries: list[RedactionLogEntry] = []
        cursor = 0
        redacted_len = 0

        for res in resolved:
            if res.start < cursor:
                continue

            unchanged = text[cursor : res.start]
            if unchanged:
                parts.append(unchanged)
                redacted_len += len(unchanged)

            raw_entity_text = text[res.start : res.end]
            placeholder = context.get_or_create_placeholder(res.entity_type, raw_entity_text)

            redacted_start = redacted_len
            parts.append(placeholder)
            redacted_len += len(placeholder)
            redacted_end = redacted_len

            log_entries.append(
                RedactionLogEntry(
                    entity_type=res.entity_type,
                    placeholder=placeholder,
                    confidence_score=Decimal(f"{res.score:.4f}"),
                    start_char=res.start,
                    end_char=res.end,
                    redacted_start=redacted_start,
                    redacted_end=redacted_end,
                )
            )
            cursor = res.end

        if cursor < len(text):
            parts.append(text[cursor:])

        return "".join(parts), log_entries


# Global singleton instance
redaction_engine = RedactionEngine()
