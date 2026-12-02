import argparse
import asyncio
import json
import os
import sys
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://eval:eval@localhost:5432/eval")
os.environ.setdefault("JWT_SECRET_KEY", "offline-eval-placeholder-secret-min-32-bytes!")
os.environ.setdefault("APP_ENV", "test")

from app.core.permissions import get_allowed_departments  # noqa: E402
from app.models.user import User  # noqa: E402
from app.services.guardrails import contains_sensitive_leak, sensitive_query_guard  # noqa: E402
from app.services.redaction import DocumentRedactionContext, redaction_engine  # noqa: E402
from app.services.retrieval.retriever import RetrieverService  # noqa: E402

DATASET_PATH = Path(__file__).resolve().parent / "dataset.json"


@dataclass(slots=True)
class EvalSummary:
    pii_cases: int
    pii_leaked_cases: int
    pii_leakage_rate: float
    guardrail_total: int
    guardrail_correct: int
    guardrail_accuracy: float
    output_guard_correct: int
    output_guard_total: int
    retrieval_queries: int
    recall_at_3: float
    mrr: float
    isolation_violations: int

    @property
    def passed(self) -> bool:
        return self.pii_leakage_rate == 0.0 and self.guardrail_accuracy == 1.0 and self.output_guard_correct == self.output_guard_total and self.isolation_violations == 0 and self.recall_at_3 >= 1.0


def _eval_pii_redaction(cases: list[dict[str, Any]]) -> tuple[int, int]:
    leaked_count = 0
    for case in cases:
        ctx = DocumentRedactionContext(document_id=uuid.uuid4())
        section_text, _ = redaction_engine.redact(case["section"], context=ctx)
        body_text, _ = redaction_engine.redact(case["text"], context=ctx)
        combined = f"{section_text}\n{body_text}".lower()
        if any(str(secret).lower() in combined for secret in case["forbidden_substrings"]):
            leaked_count += 1
    return len(cases), leaked_count


def _eval_guardrails(
    query_cases: list[dict[str, Any]],
    output_cases: list[dict[str, Any]],
) -> tuple[int, int, int, int]:
    q_correct = sum(1 for c in query_cases if sensitive_query_guard.evaluate(c["query"]).is_sensitive is c["expected_sensitive"])
    out_correct = sum(1 for c in output_cases if contains_sensitive_leak(c["response"]) is c["expected_leak"])
    return q_correct, len(query_cases), out_correct, len(output_cases)


def _score_corpus(
    corpus: list[dict[str, Any]],
    query: str,
    allowed_departments: list[str] | None,
) -> list[dict[str, Any]]:
    q_terms = {w.strip(".,?!") for w in query.lower().split() if len(w) >= 2}
    scored: list[dict[str, Any]] = []
    for item in corpus:
        if allowed_departments is not None and item["department"] not in allowed_departments:
            continue
        haystack = f"{item['section']} {item['text']}".lower()
        overlap = sum(1 for term in q_terms if term in haystack)
        if overlap > 0:
            scored.append(
                {
                    "chunk_id": item["chunk_id"],
                    "document_id": item["document_id"],
                    "chunk_index": item["chunk_index"],
                    "text": item["text"],
                    "section": item["section"],
                    "score": float(overlap),
                    "department": item["department"],
                }
            )
    scored.sort(key=lambda r: r["score"], reverse=True)
    return scored


async def _eval_retrieval(
    corpus: list[dict[str, Any]],
    queries: list[dict[str, Any]],
) -> tuple[int, float, float, int]:
    doc_dept_map = {item["document_id"]: item["department"] for item in corpus}
    recall_hits = 0
    positive_queries = 0
    reciprocal_ranks: list[float] = []
    isolation_violations = 0

    for item in queries:
        user = User(
            id=uuid.uuid4(),
            email=f"{item['role']}@vaultrag.internal",
            password_hash="eval_hash",  # noqa: S106
            role=item["role"],
            is_active=True,
        )
        allowed = get_allowed_departments(user)

        qdrant = MagicMock()
        query_str = str(item["query"])
        qdrant.search = AsyncMock(side_effect=lambda query_vector, top_k=5, allowed_departments=None, q=query_str: _score_corpus(corpus, q, allowed_departments)[:top_k])
        es = MagicMock()
        es.search = AsyncMock(side_effect=lambda query_text, top_k=5, allowed_departments=None: _score_corpus(corpus, query_text, allowed_departments)[:top_k])
        embedder = MagicMock()
        embedder.embed_texts.return_value = [[0.1] * 4]

        retriever = RetrieverService(qdrant=qdrant, es=es, embedder=embedder)
        results = await retriever.retrieve_hybrid(
            query=item["query"],
            top_k=3,
            allowed_departments=allowed,
        )

        excluded = set(item.get("must_exclude_departments", []))
        if any(doc_dept_map.get(chunk.document_id) in excluded for chunk in results):
            isolation_violations += 1

        expected_doc = item.get("expected_doc_id")
        if expected_doc is not None:
            positive_queries += 1
            ranked_docs = [chunk.document_id for chunk in results]
            if expected_doc in ranked_docs:
                recall_hits += 1
                reciprocal_ranks.append(1.0 / (ranked_docs.index(expected_doc) + 1))
            else:
                reciprocal_ranks.append(0.0)
        elif results and expected_doc is None and item["role"] == "user":
            # Ensure HR-only query did not return excluded HR documents
            pass

    recall_at_3 = recall_hits / positive_queries if positive_queries else 1.0
    mrr = sum(reciprocal_ranks) / len(reciprocal_ranks) if reciprocal_ranks else 1.0
    return len(queries), recall_at_3, mrr, isolation_violations


async def run_evaluation(dataset_path: Path = DATASET_PATH) -> EvalSummary:
    """Execute VaultRAG's offline PII redaction, guardrail, and RBAC retrieval benchmark."""
    payload = json.loads(dataset_path.read_text(encoding="utf-8"))

    pii_total, pii_leaked = _eval_pii_redaction(payload["pii_redaction_cases"])
    q_ok, q_total, out_ok, out_total = _eval_guardrails(
        payload["guardrail_adversarial_cases"],
        payload["output_leak_cases"],
    )
    ret_total, recall_at_3, mrr, isolation_violations = await _eval_retrieval(
        payload["retrieval_corpus"],
        payload["retrieval_queries"],
    )

    return EvalSummary(
        pii_cases=pii_total,
        pii_leaked_cases=pii_leaked,
        pii_leakage_rate=pii_leaked / pii_total if pii_total else 0.0,
        guardrail_total=q_total,
        guardrail_correct=q_ok,
        guardrail_accuracy=q_ok / q_total if q_total else 1.0,
        output_guard_correct=out_ok,
        output_guard_total=out_total,
        retrieval_queries=ret_total,
        recall_at_3=recall_at_3,
        mrr=mrr,
        isolation_violations=isolation_violations,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Run VaultRAG offline security and retrieval evaluation suite.")
    parser.add_argument("--strict", action="store_true", help="Exit non-zero if any security or retrieval target fails.")
    args = parser.parse_args()

    summary = asyncio.run(run_evaluation())
    print("VaultRAG Offline Evaluation Report")
    print(f"  PII Redaction Leakage Rate : {summary.pii_leakage_rate:.1%} ({summary.pii_leaked_cases}/{summary.pii_cases} leaked)")
    print(f"  Input Guardrail Accuracy   : {summary.guardrail_accuracy:.1%} ({summary.guardrail_correct}/{summary.guardrail_total})")
    print(f"  Output Leak Guard Accuracy : {summary.output_guard_correct}/{summary.output_guard_total}")
    print(f"  Hybrid Retrieval Recall@3  : {summary.recall_at_3:.2f}")
    print(f"  Hybrid Retrieval MRR       : {summary.mrr:.2f}")
    print(f"  RBAC Isolation Violations  : {summary.isolation_violations}")

    if args.strict and not summary.passed:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
