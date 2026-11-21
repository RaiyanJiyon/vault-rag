from presidio_analyzer import Pattern, PatternRecognizer

# 1. Salary & Compensation Recognizer
SALARY_PATTERNS = [
    Pattern(
        name="salary_currency_amount",
        regex=r"(?i)\$\s*[0-9]{1,3}(?:,[0-9]{3})*(?:\.[0-9]{2})?\s*(?:k|k/yr|per year|/year|/month|annual|annually)?\b",
        score=0.85,
    ),
    Pattern(
        name="salary_verbal_phrase",
        regex=r"(?i)(?:salary|compensation|earns|base pay|annual pay)\s*(?:of|is|:)?\s*\$?\s*[0-9]{2,3}(?:,[0-9]{3})*(?:\s*(?:k|k/yr|per year))?\b",
        score=0.90,
    ),
    Pattern(
        name="salary_range",
        regex=r"(?i)\$\s*[0-9]{2,3}(?:,[0-9]{3})*\s*-\s*\$\s*[0-9]{2,3}(?:,[0-9]{3})*\b",
        score=0.90,
    ),
]

salary_recognizer = PatternRecognizer(
    supported_entity="SALARY",
    patterns=SALARY_PATTERNS,
    name="SalaryRecognizer",
)

# 2. Contract Value Recognizer
CONTRACT_PATTERNS = [
    Pattern(
        name="contract_value_explicit",
        regex=r"(?i)(?:contract value|contract amount|total contract value|not to exceed|fee of)\s*(?:of|is|:)?\s*\$?\s*[0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]{2})?\b",
        score=0.85,
    )
]

contract_recognizer = PatternRecognizer(
    supported_entity="CONTRACT_VALUE",
    patterns=CONTRACT_PATTERNS,
    name="ContractValueRecognizer",
)

# 3. Performance Rating Recognizer
PERFORMANCE_PATTERNS = [
    Pattern(
        name="performance_scale_phrase",
        regex=r"(?i)\b(?:exceeds expectations|consistently exceeds|meets expectations|partially meets|needs improvement|unsatisfactory rating)\b",
        score=0.85,
    ),
    Pattern(
        name="performance_numerical_rating",
        regex=r"(?i)(?:performance rating|performance score)\s*(?:of|is|:)?\s*[1-5](?:\.[0-9])?\s*/\s*5",
        score=0.90,
    ),
]

performance_recognizer = PatternRecognizer(
    supported_entity="PERFORMANCE_RATING",
    patterns=PERFORMANCE_PATTERNS,
    name="PerformanceRatingRecognizer",
)

# 4. Bank / Account Number Recognizer
ACCOUNT_PATTERNS = [
    Pattern(
        name="account_number_explicit",
        regex=r"(?i)\b(?:account\s*(?:number|#|no\.?)|routing\s*(?:number|#|no\.?))\s*:?\s*[0-9]{8,17}\b",
        score=0.85,
    )
]

account_recognizer = PatternRecognizer(
    supported_entity="ACCOUNT_NUMBER",
    patterns=ACCOUNT_PATTERNS,
    name="AccountNumberRecognizer",
)

# 5. High-Confidence Phone Number Recognizer (exceeds default 0.80 threshold)
PHONE_PATTERNS = [
    Pattern(
        name="standard_phone_format",
        regex=r"(?:\+?1[-.\s]?)?\(?[0-9]{3}\)?[-.\s]?[0-9]{3}[-.\s]?[0-9]{4}\b",
        score=0.85,
    )
]

phone_recognizer = PatternRecognizer(
    supported_entity="PHONE_NUMBER",
    patterns=PHONE_PATTERNS,
    name="HighConfidencePhoneRecognizer",
)

CUSTOM_RECOGNIZERS = [
    salary_recognizer,
    contract_recognizer,
    performance_recognizer,
    account_recognizer,
    phone_recognizer,
]
