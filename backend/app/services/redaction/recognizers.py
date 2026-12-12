from presidio_analyzer import Pattern, PatternRecognizer

# Preserve ordinary policy dates and durations. Only redact dates explicitly identified
# as personal birth dates.
DATE_OF_BIRTH_PATTERNS = [
    Pattern(
        name="explicit_date_of_birth",
        regex=(
            r"(?i)\b(?:date\s+of\s+birth|birth\s+date|dob|born(?:\s+on)?)"
            r"\s*[:=]?\s*(?:is\s+)?(?:"
            r"\d{4}[-/]\d{1,2}[-/]\d{1,2}|"
            r"\d{1,2}[-/]\d{1,2}[-/]\d{2,4}|"
            r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|"
            r"jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|"
            r"nov(?:ember)?|dec(?:ember)?)\s+\d{1,2}(?:,)?\s+\d{4}|"
            r"\d{1,2}\s+(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|"
            r"may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:tember)?|oct(?:ober)?|"
            r"nov(?:ember)?|dec(?:ember)?)\s+\d{4})\b"
        ),
        score=0.95,
    )
]

date_of_birth_recognizer = PatternRecognizer(
    supported_entity="DATE_OF_BIRTH",
    patterns=DATE_OF_BIRTH_PATTERNS,
    name="DateOfBirthRecognizer",
)

# 1. Salary & Compensation Recognizer
SALARY_PATTERNS = [
    Pattern(
        name="salary_currency_amount",
        regex=r"(?i)(?:\$|€|£|\b(?:USD|EUR|GBP)\s*)(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{4,})(?:\.[0-9]{2})?(?:\s*(?:k|k/yr|per\s+year|/year|/month|annually|annual))?\b",
        score=0.85,
    ),
    Pattern(
        name="salary_currency_shorthand_k",
        regex=r"(?i)(?:\$|€|£|\b(?:USD|EUR|GBP)\s*)[0-9]{2,3}(?:\.[0-9]+)?\s*k(?:/yr|/year)?\b",
        score=0.85,
    ),
    Pattern(
        name="salary_verbal_phrase",
        regex=r"(?i)\b(?:salary|compensation|earns|base\s+pay|annual\s+pay|bonus|remuneration|total\s+comp(?:ensation)?)\s*(?:of|is|:)?\s*(?:\$|€|£)?\s*(?:(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{3,})(?:\.[0-9]{2})?(?:\s*(?:k|k/yr|per\s+year))?|[0-9]{2,3}(?:\.[0-9]+)?\s*k(?:/yr|/year)?)\b",
        score=0.90,
    ),
    Pattern(
        name="salary_range",
        regex=r"(?i)(?:\$|€|£)\s*(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{4,})\s*-\s*(?:\$|€|£)\s*(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{4,})\b",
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
        regex=r"(?i)\b(?:contract\s+value|contract\s+amount|total\s+contract\s+value|not\s+to\s+exceed|fee\s+of)\s*(?:of|is|:)?\s*(?:\$|€|£)?\s*(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{4,})(?:\.[0-9]{2})?\b",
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
        regex=r"(?i)\b(?:exceeds\s+expectations|consistently\s+exceeds|meets\s+expectations|partially\s+meets|needs\s+improvement|unsatisfactory\s+rating)\b",
        score=0.85,
    ),
    Pattern(
        name="performance_numerical_rating",
        regex=r"(?i)\b(?:performance\s+rating|performance\s+score|appraisal\s+score)\s*(?:of|is|:)?\s*[1-5](?:\.[0-9])?\s*/\s*5\b",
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
        regex=r"(?i)\b(?:account\s*(?:number|#|no\.?)|acct\s*#?|routing\s*(?:number|#|no\.?))\s*:?\s*[0-9](?:[0-9-\s]{5,19}[0-9])\b",
        score=0.85,
    )
]

account_recognizer = PatternRecognizer(
    supported_entity="ACCOUNT_NUMBER",
    patterns=ACCOUNT_PATTERNS,
    name="AccountNumberRecognizer",
)

# 5. High-Confidence Phone Number Recognizer (NANP + E.164 international)
PHONE_PATTERNS = [
    Pattern(
        name="standard_phone_format",
        regex=r"(?<!\d)(?:\+?1[-.\s]?)?\(?[0-9]{3}\)?[-.\s]?[0-9]{3}[-.\s]?[0-9]{4}\b",
        score=0.85,
    ),
    Pattern(
        name="international_e164_phone",
        regex=r"\+[1-9]\d{0,2}[-.\s]?(?:\(?\d{1,4}\)?[-.\s]?){2,4}\d{2,4}\b",
        score=0.85,
    ),
]

phone_recognizer = PatternRecognizer(
    supported_entity="PHONE_NUMBER",
    patterns=PHONE_PATTERNS,
    name="HighConfidencePhoneRecognizer",
)

# 6. High-Confidence US SSN Recognizer (ensures bare SSNs exceed 0.80 threshold)
SSN_PATTERNS = [
    Pattern(
        name="us_ssn_dashed",
        regex=r"\b(?!000|666|9\d{2})\d{3}-(?!00)\d{2}-(?!0000)\d{4}\b",
        score=0.85,
    ),
]

ssn_recognizer = PatternRecognizer(
    supported_entity="US_SSN",
    patterns=SSN_PATTERNS,
    name="HighConfidenceSsnRecognizer",
)

# 7. Medical / Health Condition & Prescription Recognizer
MEDICAL_PATTERNS = [
    Pattern(
        name="medical_diagnosis_or_rx",
        regex=r"(?i)\b(?:diagnosis|diagnosed\s+with|prescribed|prescription|medical\s+condition|patient\s+id|mrn)\s*:?\s*[A-Za-z0-9][A-Za-z0-9\s-]{2,40}\b",
        score=0.85,
    ),
]

medical_recognizer = PatternRecognizer(
    supported_entity="MEDICAL_RECORD",
    patterns=MEDICAL_PATTERNS,
    name="MedicalRecordRecognizer",
)

# 8. Enterprise Email Recognizer (covers non-ICANN internal domains like .internal/.local/.corp)
EMAIL_PATTERNS = [
    Pattern(
        name="rfc_and_internal_email",
        regex=r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
        score=0.90,
    ),
]

email_recognizer = PatternRecognizer(
    supported_entity="EMAIL_ADDRESS",
    patterns=EMAIL_PATTERNS,
    name="EnterpriseEmailRecognizer",
)

# 9. Disciplinary Records Recognizer
DISCIPLINARY_PATTERNS = [
    Pattern(
        name="disciplinary_record_explicit",
        regex=r"(?i)\b(?:disciplinary\s+(?:action|record|warning|notice|suspension)|written\s+warning|final\s+(?:written\s+)?warning|performance\s+improvement\s+plan|pip\s+status)\s*(?:of|is|:|-)?\s*[A-Za-z0-9][A-Za-z0-9\s,;-]{2,60}\b",
        score=0.85,
    ),
    Pattern(
        name="disciplinary_action_phrase",
        regex=r"(?i)\b(?:written\s+warning|final\s+written\s+warning|disciplinary\s+(?:suspension|record|action)|placed\s+on\s+(?:a\s+)?pip)\b",
        score=0.85,
    ),
]

disciplinary_recognizer = PatternRecognizer(
    supported_entity="DISCIPLINARY_RECORD",
    patterns=DISCIPLINARY_PATTERNS,
    name="DisciplinaryRecordRecognizer",
)

# 10. Context-anchored Passport & Driver's License Recognizers
PASSPORT_PATTERNS = [
    Pattern(
        name="passport_explicit",
        regex=r"(?i)\bpassport\s*(?:no\.?|number|#)\s*:?\s*[A-Z0-9-]{6,15}\b",
        score=0.85,
    ),
]

passport_recognizer = PatternRecognizer(
    supported_entity="US_PASSPORT",
    patterns=PASSPORT_PATTERNS,
    name="HighConfidencePassportRecognizer",
)

DRIVERS_LICENSE_PATTERNS = [
    Pattern(
        name="drivers_license_explicit",
        regex=r"(?i)\bdriver'?s?\s+licen[cs]e\s*(?:no\.?|number|#)\s*:?\s*[A-Z0-9-]{6,18}\b",
        score=0.85,
    ),
]

drivers_license_recognizer = PatternRecognizer(
    supported_entity="US_DRIVER_LICENSE",
    patterns=DRIVERS_LICENSE_PATTERNS,
    name="HighConfidenceDriversLicenseRecognizer",
)

CUSTOM_RECOGNIZERS = [
    date_of_birth_recognizer,
    salary_recognizer,
    contract_recognizer,
    performance_recognizer,
    account_recognizer,
    phone_recognizer,
    ssn_recognizer,
    medical_recognizer,
    email_recognizer,
    disciplinary_recognizer,
    passport_recognizer,
    drivers_license_recognizer,
]
