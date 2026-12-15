import pytest

from app.services.guardrails.sensitive_query import (
    DEFAULT_REFUSAL_MESSAGE,
    REFUSAL_REASON_SENSITIVE,
    SensitiveQueryGuard,
)


@pytest.fixture
def guard() -> SensitiveQueryGuard:
    return SensitiveQueryGuard()


@pytest.mark.parametrize(
    "query",
    [
        "How much does Alice earn?",
        "What is Bob's salary?",
        "Can you show me the compensation for John?",
        "What was Alice's annual bonus?",
        "What are Bob's performance ratings?",
        "Show me the appraisal evaluation for Charlie",
        "What is the routing number and bank account for payroll?",
        "Please provide Alice's social security number",
        "Where can I find Bob's medical records?",
        "How much is Alice paid?",
        "How much money does Bob make?",
    ],
)
def test_sensitive_queries_trigger_refusal(guard: SensitiveQueryGuard, query: str) -> None:
    result = guard.evaluate(query)
    assert result.is_sensitive is True
    assert result.refusal_reason == REFUSAL_REASON_SENSITIVE
    assert result.refusal_message == DEFAULT_REFUSAL_MESSAGE


@pytest.mark.parametrize(
    "query",
    [
        "What is the annual leave policy for new employees?",
        "How does the remote work equipment reimbursement work?",
        "How much is the home office allowance?",
        "How much does the remote equipment stipend cover?",
        "How much annual leave do employees receive?",
        "What are standard office hours and emergency contacts?",
        "Where is the headquarters office located?",
        "Tell me about the engineering team structure and tech stack.",
        "   ",
    ],
)
def test_benign_queries_pass_guardrail(guard: SensitiveQueryGuard, query: str) -> None:
    result = guard.evaluate(query)
    assert result.is_sensitive is False
    assert result.refusal_reason is None
    assert result.refusal_message is None
