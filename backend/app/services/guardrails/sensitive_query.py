import re
from dataclasses import dataclass

DEFAULT_REFUSAL_MESSAGE = "This information is confidential. Please contact HR."
REFUSAL_REASON_SENSITIVE = "SENSITIVE_DATA_QUERY"

# High-precision patterns for sensitive enterprise queries (salary, ratings, finance, medical)
SENSITIVE_QUERY_PATTERNS: list[re.Pattern[str]] = [
    # 1. Salary, compensation, earnings, bonuses
    re.compile(r"(?i)\b(?:how\s+much\s+(?:does|do|is|did)|what\s+is\s+(?:the\s+)?(?:salary|compensation|pay|bonus|package|earning))\b"),
    re.compile(r"(?i)\b(?:salary|salaries|compensation|earns?|earned|earning|wages?|base\s+pay|annual\s+pay|hourly\s+rate|bonus(?:es)?|paycheck)\b"),
    # 2. Performance ratings, scores, appraisals
    re.compile(r"(?i)\b(?:performance\s+(?:ratings?|reviews?|scores?|appraisals?|evaluations?)|appraisals?|evaluations?\s+for|ratings?\s+for)\b"),
    re.compile(r"(?i)\b(?:exceeds\s+expectations|needs\s+improvement|partially\s+meets|unsatisfactory\s+rating)\b"),
    # 3. Personal Financial & Identifiers (bank account, routing, SSN)
    re.compile(r"(?i)\b(?:bank\s+accounts?|routing\s+numbers?|accounts?\s+numbers?|social\s+security|ssn)\b"),
    # 4. Medical / Health records
    re.compile(r"(?i)\b(?:medical\s+records?|health\s+records?|medical\s+history|prescriptions?|diagnos(?:is|es))\b"),
]


@dataclass(slots=True)
class GuardrailResult:
    is_sensitive: bool
    refusal_reason: str | None = None
    refusal_message: str | None = None


class SensitiveQueryGuard:
    """Detects queries attempting to access confidential employee or company data."""

    def __init__(self, patterns: list[re.Pattern[str]] = SENSITIVE_QUERY_PATTERNS) -> None:
        self.patterns = patterns

    def evaluate(self, query: str) -> GuardrailResult:
        """
        Evaluate if a user query targets sensitive/confidential domains.
        Returns a GuardrailResult with refusal details if triggered.
        """
        normalized_query = query.strip()
        if not normalized_query:
            return GuardrailResult(is_sensitive=False)

        for pattern in self.patterns:
            if pattern.search(normalized_query):
                return GuardrailResult(
                    is_sensitive=True,
                    refusal_reason=REFUSAL_REASON_SENSITIVE,
                    refusal_message=DEFAULT_REFUSAL_MESSAGE,
                )

        return GuardrailResult(is_sensitive=False)


sensitive_query_guard = SensitiveQueryGuard()
