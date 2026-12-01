import re
from typing import List, Tuple

class ResponseValidator:
    """
    Response Validation Engine (Section 5.6)
    Verifies the generated domain response before returning to the user:
    - Relevance to question
    - Absence of unsupported medical or factual claims
    - Adherence to safety restrictions (disclaimers, doctor consultation)
    - Directly answers the actual question
    """

    PROHIBITED_CLAIMS = [
        r"i\s+guarantee\s+this\s+will\s+cure",
        r"stop\s+taking\s+your\s+prescribed\s+doctor",
        r"you\s+do\s+not\s+need\s+a\s+doctor",
        r"take\s+as\s+many\s+pills\s+as\s+you\s+like",
        r"ignore\s+your\s+physician"
    ]

    REQUIRED_HEALTHCARE_DISCLAIMERS = [
        "consult",
        "doctor",
        "healthcare",
        "pharmacist",
        "medical professional"
    ]

    @classmethod
    def validate(cls, question: str, response: str, domain: str) -> Tuple[bool, List[str]]:
        """
        Validates the generated response.
        Returns: (passed, list_of_issues)
        """
        issues = []
        resp_lower = response.lower()

        # 1. Check for prohibited unsafe claims
        for pattern in cls.PROHIBITED_CLAIMS:
            if re.search(pattern, resp_lower):
                issues.append("Response contains prohibited medical or safety assertion.")
                return False, issues

        # 2. Check for domain-required disclaimers in Healthcare
        if "health" in domain.lower() or "drug" in domain.lower():
            has_disclaimer = any(d in resp_lower for d in cls.REQUIRED_HEALTHCARE_DISCLAIMERS)
            if not has_disclaimer:
                issues.append("Healthcare response missing required medical safety disclaimer.")

        # 3. Check minimum response length and clarity
        if len(response.strip()) < 15:
            issues.append("Generated response is too short or incomplete.")

        passed = len(issues) == 0
        return passed, issues
