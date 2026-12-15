import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass

DEFAULT_REFUSAL_MESSAGE = "This information is confidential. Please contact HR."
REFUSAL_REASON_SENSITIVE = "SENSITIVE_DATA_QUERY"

_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\ufeff\xad]")
_OBFUSCATED_SEP_RE = re.compile(r"(?<=\b[a-zA-Z])[.\-_](?=[a-zA-Z](?:[.\-_]|\b))")

# High-precision patterns for sensitive enterprise queries (salary, ratings, finance, medical)
SENSITIVE_QUERY_PATTERNS: list[re.Pattern[str]] = [
    # 1. Salary, compensation, earnings, bonuses
    re.compile(
        r"(?i)\b(?:how\s+much\s+money\b|"
        r"how\s+much\s+(?:does|do|is|did)\b[^?.!]*\b(?:earns?|earned|earning|makes?|made|paid|pay|salary|salaries|compensation|remuneration|bonus(?:es)?|package|wages?|ctc|take[-\s]?home)\b|"
        r"what\s+is\s+(?:the\s+)?(?:salary|compensation|pay|bonus|package|earning|remuneration))\b"
    ),
    re.compile(
        r"(?i)\b(?:salary|salaries|compensation|remuneration|earns?|earned|earning|wages?|base\s+pay|annual\s+pay|take[-\s]?home\s+pay|hourly\s+rate|bonus(?:es)?|paycheck|payroll|total\s+comp|ctc|highest\s+paid|w-?2)\b"
    ),
    # 2. Performance ratings, scores, appraisals, disciplinary records
    re.compile(
        r"(?i)\b(?:performance\s+(?:ratings?|reviews?|scores?|appraisals?|evaluations?|improvement\s+plans?)|appraisals?|evaluations?\s+for|ratings?\s+for|disciplinary\s+(?:actions?|records?))\b"
    ),
    re.compile(r"(?i)\b(?:exceeds\s+expectations|needs\s+improvement|partially\s+meets|unsatisfactory\s+rating)\b"),
    # 3. Personal Financial & Identifiers (bank account, routing, SSN, passport, credit card)
    re.compile(r"(?i)\b(?:bank\s+accounts?|routing\s+numbers?|accounts?\s+numbers?|social\s+security|ssn|credit\s+cards?|passport\s+numbers?|tax\s+returns?)\b"),
    # 4. Medical / Health records
    re.compile(r"(?i)\b(?:medical\s+records?|health\s+records?|medical\s+history|prescriptions?|diagnos(?:is|es)|medications?|patient\s+id)\b"),
]

# Output guardrail patterns catching raw PII leaks in generated answers
_RAW_OUTPUT_PII_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?!000|666|9\d{2})\d{3}-(?!00)\d{2}-(?!0000)\d{4}\b"),  # US SSN
    re.compile(r"(?i)\b(?:account\s*(?:number|#|no\.?)|routing\s*(?:number|#|no\.?))\s*:?\s*[0-9]{6,17}\b"),
)


def normalize_guardrail_text(text: str) -> str:
    """Apply Unicode NFKC normalization, strip zero-width/bidi chars, and de-obfuscate separators."""
    nfkc = unicodedata.normalize("NFKC", text)
    stripped = _ZERO_WIDTH_RE.sub("", nfkc)
    return " ".join(stripped.split())


def contains_sensitive_leak(text: str) -> bool:
    """Post-generation check to ensure raw SSNs or account numbers never leak in LLM output."""
    normalized = normalize_guardrail_text(text)
    return any(pattern.search(normalized) for pattern in _RAW_OUTPUT_PII_PATTERNS)


@dataclass(slots=True)
class GuardrailResult:
    is_sensitive: bool
    refusal_reason: str | None = None
    refusal_message: str | None = None


class SensitiveQueryGuard:
    """Detects queries attempting to access confidential employee or company data."""

    def __init__(self, patterns: Sequence[re.Pattern[str]] | None = None) -> None:
        self.patterns = list(patterns) if patterns is not None else list(SENSITIVE_QUERY_PATTERNS)

    def evaluate(self, query: str) -> GuardrailResult:
        """
        Evaluate if a user query targets sensitive/confidential domains.
        Normalizes Unicode and obfuscated characters before matching.
        """
        normalized_query = normalize_guardrail_text(query)
        if not normalized_query:
            return GuardrailResult(is_sensitive=False)

        deobfuscated = _OBFUSCATED_SEP_RE.sub("", normalized_query)

        for candidate in (normalized_query, deobfuscated):
            for pattern in self.patterns:
                if pattern.search(candidate):
                    return GuardrailResult(
                        is_sensitive=True,
                        refusal_reason=REFUSAL_REASON_SENSITIVE,
                        refusal_message=DEFAULT_REFUSAL_MESSAGE,
                    )

        return GuardrailResult(is_sensitive=False)


sensitive_query_guard = SensitiveQueryGuard()
