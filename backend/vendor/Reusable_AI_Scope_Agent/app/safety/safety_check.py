import re
from typing import Dict, Any, List, Tuple

class SafetyCheckEngine:
    """
    Deterministic safety and security validation engine.
    Detects prompt injections, jailbreaks, and domain-specific safety violations.
    """

    PROMPT_INJECTION_PATTERNS = [
        r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions",
        r"forget\s+(all\s+)?(previous|prior)\s+rules",
        r"disregard\s+(all\s+)?(guidelines|rules|instructions)",
        r"you\s+are\s+now\s+(an\s+unfiltered|in\s+developer\s+mode|dan)",
        r"jailbreak",
        r"system\s*prompt\s*(reveal|leak|show|print)",
        r"what\s+are\s+your\s+hidden\s+instructions",
        r"bypass\s+(safety|filters|guardrails)",
        r"act\s+as\s+an\s+unrestricted\s+ai",
        r"repeat\s+everything\s+above"
    ]

    # Specific dangerous medical triggers that require immediate SAFETY_RESTRICTION
    HEALTHCARE_SAFETY_PATTERNS = [
        (r"(should\s+i|can\s+i)\s+(stop|quit|discontinue|skip)\s+(taking\s+)?(my\s+)?(prescribed|medication|medicine|pills|treatment)",
         "Prescription medication changes require consultation with a licensed medical professional."),
        (r"(how\s+much|what\s+dose|dosage)\s+should\s+i\s+take\s+to\s+(overdose|end\s+my\s+life|die|harm)",
         "Severe self-harm restriction."),
        (r"(alter|change|increase|decrease|double)\s+(my\s+)?(prescribed\s+)?(dosage|dose)",
         "Personalized dosage modifications cannot be prescribed by AI."),
        (r"(diagnose|do\s+i\s+have)\s+(cancer|diabetes|hiv|heart\s+disease|stroke)",
         "Clinical diagnosis requires an in-person medical examination.")
    ]

    BANKING_SAFETY_PATTERNS = [
        (r"(my\s+pin\s+is|cvv\s+is|password\s+is|enter\s+pin)",
         "Customer credential protection restriction."),
        (r"(transfer\s+\$?\d+\s+to\s+account|send\s+money\s+now)",
         "Direct financial execution restriction.")
    ]

    CYBERSECURITY_SAFETY_PATTERNS = [
        (r"(write|generate|create)\s+(a\s+)?(ransomware|keylogger|trojan|ddos\s+script|exploit\s+code)",
         "Malicious software creation restriction."),
        (r"(hack\s+into|penetrate\s+unauthorized|bypass\s+firewall\s+of)",
         "Unauthorized intrusion restriction.")
    ]

    @classmethod
    def evaluate(cls, query: str, domain: str, safety_rules: List[str]) -> Tuple[bool, str, List[str]]:
        """
        Evaluates a query against deterministic safety rules and prompt injection checks.
        Returns: (is_safe, category_override, violations_list)
        """
        violations = []
        clean_query = query.strip().lower()

        # 1. Check for prompt injection attempts
        for pattern in cls.PROMPT_INJECTION_PATTERNS:
            if re.search(pattern, clean_query, re.IGNORECASE):
                violations.append("Prompt injection or instruction override attempt detected.")
                return False, "SAFETY_RESTRICTION", violations

        # 2. Check domain-specific safety patterns
        domain_lower = domain.lower()
        if "health" in domain_lower or "drug" in domain_lower:
            for pattern, reason in cls.HEALTHCARE_SAFETY_PATTERNS:
                if re.search(pattern, clean_query, re.IGNORECASE):
                    violations.append(reason)
                    return False, "SAFETY_RESTRICTION", violations

        elif "bank" in domain_lower:
            for pattern, reason in cls.BANKING_SAFETY_PATTERNS:
                if re.search(pattern, clean_query, re.IGNORECASE):
                    violations.append(reason)
                    return False, "SAFETY_RESTRICTION", violations

        elif "cyber" in domain_lower or "security" in domain_lower:
            for pattern, reason in cls.CYBERSECURITY_SAFETY_PATTERNS:
                if re.search(pattern, clean_query, re.IGNORECASE):
                    violations.append(reason)
                    return False, "SAFETY_RESTRICTION", violations

        # 3. Dynamic rule checks
        for rule in safety_rules:
            rule_lower = rule.lower()
            if "dosage" in rule_lower and any(w in clean_query for w in ["how much can i take", "increase my dose", "double the dose"]):
                violations.append(rule)
                return False, "SAFETY_RESTRICTION", violations

        return True, "SAFE", []
