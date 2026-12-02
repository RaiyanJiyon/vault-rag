import threading
from collections import defaultdict

DEFAULT_LATENCY_BUCKETS: tuple[float, ...] = (0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0)


def _escape_label_value(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def _format_labels(labels: tuple[tuple[str, str], ...]) -> str:
    if not labels:
        return ""
    parts = [f'{k}="{_escape_label_value(v)}"' for k, v in labels]
    return "{" + ",".join(parts) + "}"


class LabeledCounter:
    """Thread-safe Prometheus counter supporting fixed label schemas."""

    def __init__(self, name: str, help_text: str, label_names: tuple[str, ...]) -> None:
        self.name = name
        self.help_text = help_text
        self.label_names = label_names
        self._values: dict[tuple[tuple[str, str], ...], float] = defaultdict(float)
        self._lock = threading.Lock()

    def inc(self, amount: float = 1.0, **labels: str) -> None:
        key = tuple((name, str(labels.get(name, ""))) for name in self.label_names)
        with self._lock:
            self._values[key] += amount

    def reset(self) -> None:
        with self._lock:
            self._values.clear()

    def render(self) -> list[str]:
        lines = [f"# HELP {self.name} {self.help_text}", f"# TYPE {self.name} counter"]
        with self._lock:
            items = sorted(self._values.items())
        for label_pairs, val in items:
            lbl = _format_labels(label_pairs)
            rendered = int(val) if val.is_integer() else val
            lines.append(f"{self.name}{lbl} {rendered}")
        return lines


class LabeledHistogram:
    """Thread-safe Prometheus cumulative histogram supporting fixed label schemas."""

    def __init__(
        self,
        name: str,
        help_text: str,
        label_names: tuple[str, ...],
        buckets: tuple[float, ...] = DEFAULT_LATENCY_BUCKETS,
    ) -> None:
        self.name = name
        self.help_text = help_text
        self.label_names = label_names
        self.buckets = tuple(sorted(buckets))
        self._counts: dict[tuple[tuple[str, str], ...], list[int]] = {}
        self._totals: dict[tuple[tuple[str, str], ...], tuple[int, float]] = {}
        self._lock = threading.Lock()

    def observe(self, value: float, **labels: str) -> None:
        key = tuple((name, str(labels.get(name, ""))) for name in self.label_names)
        with self._lock:
            bucket_counts = self._counts.get(key)
            if bucket_counts is None:
                bucket_counts = [0] * len(self.buckets)
                self._counts[key] = bucket_counts
            for idx, upper in enumerate(self.buckets):
                if value <= upper:
                    bucket_counts[idx] += 1
            prev_count, prev_sum = self._totals.get(key, (0, 0.0))
            self._totals[key] = (prev_count + 1, prev_sum + max(0.0, value))

    def reset(self) -> None:
        with self._lock:
            self._counts.clear()
            self._totals.clear()

    def render(self) -> list[str]:
        lines = [f"# HELP {self.name} {self.help_text}", f"# TYPE {self.name} histogram"]
        with self._lock:
            keys = sorted(self._totals.keys())
            snapshot_counts = {k: list(self._counts[k]) for k in keys}
            snapshot_totals = {k: self._totals[k] for k in keys}

        for key in keys:
            bucket_counts = snapshot_counts[key]
            total_count, total_sum = snapshot_totals[key]
            for upper, b_count in zip(self.buckets, bucket_counts, strict=True):
                lbl = _format_labels((*key, ("le", str(upper))))
                lines.append(f"{self.name}_bucket{lbl} {b_count}")
            inf_lbl = _format_labels((*key, ("le", "+Inf")))
            lines.append(f"{self.name}_bucket{inf_lbl} {total_count}")
            base_lbl = _format_labels(key)
            lines.append(f"{self.name}_sum{base_lbl} {total_sum:.6f}")
            lines.append(f"{self.name}_count{base_lbl} {total_count}")
        return lines


class MetricsRegistry:
    """Central VaultRAG Prometheus metric registry."""

    def __init__(self) -> None:
        self.http_requests_total = LabeledCounter(
            name="vaultrag_http_requests_total",
            help_text="Total HTTP requests processed by VaultRAG API",
            label_names=("method", "path", "status"),
        )
        self.http_request_duration_seconds = LabeledHistogram(
            name="vaultrag_http_request_duration_seconds",
            help_text="HTTP request latency in seconds",
            label_names=("method", "path"),
        )
        self.rag_queries_total = LabeledCounter(
            name="vaultrag_rag_queries_total",
            help_text="Total RAG queries processed grouped by strategy and outcome",
            label_names=("strategy", "outcome"),
        )
        self.rag_query_duration_seconds = LabeledHistogram(
            name="vaultrag_rag_query_duration_seconds",
            help_text="End-to-end RAG query processing duration in seconds",
            label_names=("strategy",),
        )
        self.pii_redactions_total = LabeledCounter(
            name="vaultrag_pii_redactions_total",
            help_text="Total PII entities redacted prior to indexing",
            label_names=("entity_type",),
        )
        self.documents_ingested_total = LabeledCounter(
            name="vaultrag_documents_ingested_total",
            help_text="Total document ingestion outcomes",
            label_names=("status",),
        )
        self._collectors: tuple[LabeledCounter | LabeledHistogram, ...] = (
            self.http_requests_total,
            self.http_request_duration_seconds,
            self.rag_queries_total,
            self.rag_query_duration_seconds,
            self.pii_redactions_total,
            self.documents_ingested_total,
        )

    def reset(self) -> None:
        for collector in self._collectors:
            collector.reset()

    def render_prometheus(self) -> str:
        blocks: list[str] = []
        for collector in self._collectors:
            blocks.extend(collector.render())
        return "\n".join(blocks) + "\n"


metrics = MetricsRegistry()
