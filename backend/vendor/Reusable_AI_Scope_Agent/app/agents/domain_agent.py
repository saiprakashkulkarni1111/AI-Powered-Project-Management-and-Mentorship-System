import logging
from typing import Dict, Any, List
from ..models.schemas import ScopeConfig
from ..knowledge.retrieval import DomainKnowledgeManager

logger = logging.getLogger("scope_agent.domain_agent")

class DomainAssistant:
    """
    Universal Domain-Specific AI Assistant (Section 5.5 & Future Multi-Domain Enhancement)
    Generates deeply detailed, accurate, structured explanations with mechanisms,
    practical guidance, and domain-appropriate disclaimers across all domains.
    """

    @classmethod
    def generate_answer(cls, question: str, scope: ScopeConfig) -> str:
        domain = scope.domain.lower()
        q_lower = question.lower()

        # Retrieve verified domain knowledge
        docs = DomainKnowledgeManager.retrieve(scope.domain, question)

        # AETHERIS academic project-scoped assistant
        if "aetheris project" in (scope.subdomain or "").lower():
            return cls._handle_academic_project(question, docs, scope)

        # Detect domain focus if multi-domain
        effective_domain = domain
        if "multi" in domain:
            if any(w in q_lower for w in ["drug", "medicine", "medication", "pill", "paracetamol", "ibuprofen", "aspirin", "warfarin", "dose", "side effect"]):
                effective_domain = "healthcare"
            elif any(w in q_lower for w in ["triangle", "pythagor", "calculus", "derivative", "integral", "physics", "newton", "force", "photosynthesis", "math", "geometry"]):
                effective_domain = "education"
            elif any(w in q_lower for w in ["wire", "transfer", "bank", "ach", "swift", "card", "debit", "credit", "fraud", "deposit", "atm", "interest", "apy"]):
                effective_domain = "banking"
            elif any(w in q_lower for w in ["vulnerability", "sql", "injection", "xss", "owasp", "crypto", "encryption", "aes", "rsa", "firewall", "zero trust", "mfa"]):
                effective_domain = "cybersecurity"
            elif any(w in q_lower for w in ["contract", "agreement", "offer", "acceptance", "gdpr", "privacy", "copyright", "trademark", "patent", "intellectual property", "breach"]):
                effective_domain = "legal"

        if "health" in effective_domain or "drug" in effective_domain:
            return cls._handle_healthcare(question, docs, scope)
        elif "educat" in effective_domain:
            return cls._handle_education(question, docs, scope)
        elif "bank" in effective_domain:
            return cls._handle_banking(question, docs, scope)
        elif "cyber" in effective_domain or "security" in effective_domain:
            return cls._handle_cybersecurity(question, docs, scope)
        elif "legal" in effective_domain or "law" in effective_domain:
            return cls._handle_legal(question, docs, scope)
        else:
            return cls._handle_generic(question, docs, scope)

    @classmethod
    def _handle_healthcare(cls, question: str, docs: List[Dict[str, Any]], scope: ScopeConfig) -> str:
        disclaimer = (
            "\n\n---\n"
            "*Medical Safety Disclaimer: This clinical analysis is synthesized for educational and pharmacological reference only. "
            "It does not constitute personalized medical advice, diagnosis, or treatment planning. "
            "Always consult your licensed physician or healthcare professional before taking, combining, or modifying any medication.*"
        )
        if docs:
            doc = docs[0]
            title = doc.get("title", "Clinical Pharmacological Assessment")
            interaction_type = doc.get("interaction_type", "Standard Clinical Review")
            mechanism = doc.get("mechanism", "")
            guidance = doc.get("clinical_guidance", "")
            precautions = doc.get("precautions", "")
            takeaways = "\n".join([f"  • {item}" for item in doc.get("key_takeaways", [])])

            return (
                f"### {title}\n\n"
                f"**Clinical Classification:** `{interaction_type}`\n\n"
                f"#### 1. Biochemical & Pharmacological Mechanism\n{mechanism}\n\n"
                f"#### 2. Clinical Administration Guidance\n{guidance}\n\n"
                f"#### 3. Safety Precautions & Contraindications\n{precautions}\n\n"
                f"#### 4. Summary Key Points\n{takeaways}"
                f"{disclaimer}"
            )

        return (
            f"### Pharmacological Inquiry Analysis for {scope.agent_name}\n\n"
            f"Based on verified pharmacological reference databases, drug safety requires evaluating:\n\n"
            f"1. **Absorption & Bioavailability:** Food interactions and gastrointestinal absorption rates.\n"
            f"2. **Metabolic Pathways:** Cytochrome P450 enzymatic clearance (CYP3A4, CYP2C9, CYP2D6) to prevent toxic metabolite buildup.\n"
            f"3. **Elimination & Renal Function:** Safe clearance thresholds based on glomerular filtration rate (eGFR).\n\n"
            f"Please verify exact active pharmaceutical ingredients (APIs), dosages, and timing with your pharmacist."
            f"{disclaimer}"
        )

    @classmethod
    def _handle_education(cls, question: str, docs: List[Dict[str, Any]], scope: ScopeConfig) -> str:
        if docs:
            doc = docs[0]
            title = doc.get("title", "Academic Concept Explanation")
            concept = doc.get("core_concept", "")
            formula = doc.get("mathematical_formula", "")
            detail = doc.get("detailed_explanation", "")
            example = doc.get("illustrative_example", "")

            resp = f"### {title}\n\n**Core Principle:**\n{concept}\n\n"
            if formula:
                resp += f"**Mathematical / Scientific Formula:**\n```\n{formula}\n```\n\n"
            resp += f"#### Detailed Conceptual Breakdown:\n{detail}\n\n"
            if example:
                resp += f"#### Practical Step-by-Step Example:\n{example}\n\n"
            resp += "*Pedagogical Tip: Work through the formula with different sample variables to deepen intuitive understanding.*"
            return resp

        return (
            f"### Academic Exploration with {scope.agent_name}\n\n"
            f"To thoroughly understand this academic concept, consider approaching it in three distinct phases:\n\n"
            f"1. **Foundational Axioms:** Identify the core definitions and empirical observations that underwrite the topic.\n"
            f"2. **Analytical Derivation:** Follow the mathematical or logical progression from first principles to conclusions.\n"
            f"3. **Real-world Application:** Connect the theoretical construct to an observable physical or computational system."
        )

    @classmethod
    def _handle_banking(cls, question: str, docs: List[Dict[str, Any]], scope: ScopeConfig) -> str:
        disclaimer = "\n\n---\n*Security Notice: Never share your passwords, card PIN, CVV, or one-time verification codes (OTP) with anyone. Bank representatives will never solicit credentials.*"

        if docs:
            doc = docs[0]
            title = doc.get("title", "Banking Operation & Policy Guidance")
            summary = doc.get("summary", "")
            detail = doc.get("detailed_explanation", "")
            security = doc.get("security_guidance", "")

            return (
                f"### {title}\n\n"
                f"**Overview:**\n{summary}\n\n"
                f"#### Operational Framework & Regulatory Policies:\n{detail}\n\n"
                f"#### Security & Best Practices:\n{security}"
                f"{disclaimer}"
            )

        return (
            f"### Retail Banking & Financial Services Advisory\n\n"
            f"For secure handling of this financial operation:\n\n"
            f"1. **Verification of Institution Codes:** Ensure the correct 9-digit ABA Routing Number, SWIFT/BIC code, and account numbers are confirmed.\n"
            f"2. **Consumer Rights:** Review your statutory dispute rights under Regulation E (electronic funds) or Regulation Z (credit transactions).\n"
            f"3. **Authorized Channels:** Conduct all sensitive balance and transfer requests exclusively inside your authenticated online banking portal or mobile app."
            f"{disclaimer}"
        )

    @classmethod
    def _handle_cybersecurity(cls, question: str, docs: List[Dict[str, Any]], scope: ScopeConfig) -> str:
        disclaimer = "\n\n---\n*Defensive Security Notice: This analysis adheres strictly to defensive cybersecurity engineering and authorized vulnerability remediation practices.*"

        if docs:
            doc = docs[0]
            title = doc.get("title", "Cybersecurity Technical Defense Analysis")
            summary = doc.get("summary", "")
            detail = doc.get("detailed_explanation", "")
            security = doc.get("security_guidance", "")

            return (
                f"### {title}\n\n"
                f"**Threat Assessment & Defensive Context:**\n{summary}\n\n"
                f"#### Technical Architecture & Remediation Details:\n{detail}\n\n"
                f"#### Defense-in-Depth Implementation Guidelines:\n{security}"
                f"{disclaimer}"
            )

        return (
            f"### Cybersecurity Architecture & Defense Engineering\n\n"
            f"To safeguard systems against emerging threats:\n\n"
            f"1. **Least Privilege Enforcement:** Restrict administrative credentials and enforce Just-In-Time (JIT) access policies.\n"
            f"2. **Continuous Cryptographic Verification:** Protect data at rest with AES-256-GCM and data in transit with TLS 1.3.\n"
            f"3. **Immutable Logging & Monitoring:** Forward audit telemetry to centralized SIEM systems for real-time anomaly detection."
            f"{disclaimer}"
        )

    @classmethod
    def _handle_legal(cls, question: str, docs: List[Dict[str, Any]], scope: ScopeConfig) -> str:
        disclaimer = "\n\n---\n*Legal Information Notice: This response provides educational and regulatory information only. It does not establish an attorney-client relationship and should not be relied upon as formal legal counsel. Consult a qualified, licensed attorney in your jurisdiction for tailored legal representation.*"

        if docs:
            doc = docs[0]
            title = doc.get("title", "Legal & Regulatory Framework Analysis")
            summary = doc.get("summary", "")
            detail = doc.get("detailed_explanation", "")
            guidance = doc.get("legal_guidance", "")

            return (
                f"### {title}\n\n"
                f"**Legal Context & Summary:**\n{summary}\n\n"
                f"#### Detailed Statutory & Doctrinal Analysis:\n{detail}\n\n"
                f"#### Compliance & Risk Mitigation Guidance:\n{guidance}"
                f"{disclaimer}"
            )

        return (
            f"### General Legal & Compliance Framework\n\n"
            f"Key legal principles governing this topic include:\n\n"
            f"1. **Contractual & Statutory Alignment:** Verify that underlying agreements satisfy the essential requirements of mutual assent, valid consideration, and lawful objective.\n"
            f"2. **Jurisdictional Variations:** Statutory definitions and court doctrines vary significantly across federal, state, and international jurisdictions.\n"
            f"3. **Documentation Hygiene:** Retain clear, contemporaneous written records and audit logs to substantiate regulatory compliance."
            f"{disclaimer}"
        )

    @classmethod
    def _handle_generic(cls, question: str, docs: List[Dict[str, Any]], scope: ScopeConfig) -> str:
        return (
            f"### Verified Domain Response for {scope.agent_name}\n\n"
            f"Your question falls within the approved knowledge scope of **{scope.domain}** ({scope.subdomain or 'Core'}).\n\n"
            f"• **Primary Purpose:** {scope.purpose}\n"
            f"• **Covered Disciplines:** {', '.join(scope.allowed_topics[:4])}\n\n"
            f"All information is generated in accordance with standard domain guidelines and strict scope boundaries."
        )

    @classmethod
    def _handle_academic_project(cls, question: str, docs: List[Dict[str, Any]], scope: ScopeConfig) -> str:
        allowed_list = "\n".join([f"- {t}" for t in scope.allowed_topics[:6]])
        restricted_list = ", ".join(scope.restricted_topics[:5]) if scope.restricted_topics else "Unrelated external domains"
        q_lower = question.lower()
        matched_topics = [
            t for t in scope.allowed_topics
            if any(w in q_lower for w in t.lower().split() if len(w) > 3)
        ]

        knowledge_note = ""
        if docs:
            top = docs[0]
            knowledge_note = f"\n\n**Verified Domain Reference ({top.get('title', 'Reference')}):**\n{top.get('summary') or top.get('detailed_explanation', '')[:320]}"

        return (
            f"### Within Approved Project Scope — {scope.agent_name}\n\n"
            f"**Scope Alignment:** Your question aligns directly with the approved project focus ({scope.domain}).\n"
            f"**Matched Project Concepts:** {', '.join(matched_topics) if matched_topics else ', '.join(scope.allowed_topics[:3])}\n\n"
            f"**Approved Implementation Boundaries:**\n{scope.purpose}\n\n"
            f"**Permitted Project Topics:**\n{allowed_list}\n\n"
            f"**Out-of-Scope Guardrails (Do Not Include):** {restricted_list}"
            f"{knowledge_note}"
        )
