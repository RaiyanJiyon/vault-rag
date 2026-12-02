import pytest

from evals.run_eval import run_evaluation


@pytest.mark.asyncio
async def test_offline_security_and_retrieval_eval_harness() -> None:
    summary = await run_evaluation()

    assert summary.pii_leaked_cases == 0
    assert summary.pii_leakage_rate == 0.0
    assert summary.guardrail_accuracy == 1.0
    assert summary.output_guard_correct == summary.output_guard_total
    assert summary.isolation_violations == 0
    assert summary.recall_at_3 == 1.0
    assert summary.mrr == 1.0
    assert summary.passed
