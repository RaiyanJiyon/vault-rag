from decimal import Decimal

from presidio_analyzer import AnalyzerEngine, RecognizerRegistry
from presidio_anonymizer import AnonymizerEngine

from app.core.config import settings
from app.services.redaction.placeholder import (
    DocumentRedactionContext,
    RedactionLogEntry,
)
from app.services.redaction.recognizers import CUSTOM_RECOGNIZERS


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
        self.anonymizer = AnonymizerEngine()

    def redact(
        self,
        text: str,
        context: DocumentRedactionContext,
    ) -> tuple[str, list[RedactionLogEntry]]:
        """
        Analyze text, replace detected entities with deterministic per-document placeholders,
        and generate redaction log records.
        """
        if not text.strip():
            return text, []

        # 1. Analyze text with Presidio
        results = self.analyzer.analyze(
            text=text,
            language="en",
            score_threshold=self.confidence_threshold,
        )

        if not results:
            return text, []

        # 2. Sort results from end to beginning so character offset replacements don't shift positions
        sorted_results = sorted(results, key=lambda r: r.start, reverse=True)

        redacted_chars = list(text)
        log_entries: list[RedactionLogEntry] = []

        for res in sorted_results:
            raw_entity_text = text[res.start : res.end]
            placeholder = context.get_or_create_placeholder(res.entity_type, raw_entity_text)

            # Replace entity slice in character list
            redacted_chars[res.start : res.end] = list(placeholder)

            log_entries.append(
                RedactionLogEntry(
                    entity_type=res.entity_type,
                    placeholder=placeholder,
                    confidence_score=Decimal(f"{res.score:.4f}"),
                    start_char=res.start,
                    end_char=res.end,
                )
            )

        # Reverse logs back to natural reading order (start to end)
        log_entries.reverse()

        return "".join(redacted_chars), log_entries


# Global singleton instance
redaction_engine = RedactionEngine()
