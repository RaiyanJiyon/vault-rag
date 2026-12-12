import re
import uuid
from dataclasses import dataclass, field
from decimal import Decimal

# Map Presidio entity types to SRS placeholder prefix format
ENTITY_PLACEHOLDER_MAP: dict[str, str] = {
    "PERSON": "PERSON",
    "EMAIL_ADDRESS": "EMAIL",
    "PHONE_NUMBER": "PHONE",
    "LOCATION": "ADDRESS",
    "US_SSN": "ID",
    "US_PASSPORT": "ID",
    "US_DRIVER_LICENSE": "ID",
    "DATE_TIME": "DATE",
    "DATE_OF_BIRTH": "DATE",
    "SALARY": "SALARY",
    "CONTRACT_VALUE": "SALARY",
    "PERFORMANCE_RATING": "PERFORMANCE",
    "ACCOUNT_NUMBER": "ACCOUNT",
    "MEDICAL_LICENSE": "MEDICAL",
    "MEDICAL_RECORD": "MEDICAL",
    "DISCIPLINARY_RECORD": "DISCIPLINARY",
}


@dataclass(slots=True)
class RedactionLogEntry:
    entity_type: str
    placeholder: str
    confidence_score: Decimal
    start_char: int
    end_char: int
    redacted_start: int = 0
    redacted_end: int = 0
    chunk_id: uuid.UUID | None = None
    in_section: bool = False


@dataclass
class DocumentRedactionContext:
    """
    Maintains deterministic placeholder counters scoped to a single document.
    Ensures <PERSON_1> resets per document, while 'Alice' consistently reuses <PERSON_1>
    within the same document without cross-entity collisions.
    """

    document_id: uuid.UUID
    _counters: dict[str, int] = field(default_factory=dict)
    _entity_to_placeholder: dict[tuple[str, str], str] = field(default_factory=dict)

    def get_or_create_placeholder(self, entity_type: str, raw_text: str) -> str:
        prefix = ENTITY_PLACEHOLDER_MAP.get(entity_type, entity_type.upper())
        normalized_text = re.sub(r"\s+", " ", raw_text.strip().lower())
        key = (entity_type.upper(), normalized_text)

        if key in self._entity_to_placeholder:
            return self._entity_to_placeholder[key]

        current_count = self._counters.get(prefix, 0) + 1
        self._counters[prefix] = current_count

        placeholder = f"<{prefix}_{current_count}>"
        self._entity_to_placeholder[key] = placeholder
        return placeholder
