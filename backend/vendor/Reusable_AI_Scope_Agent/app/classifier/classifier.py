import os
import re
import json
import logging
import httpx
from typing import Dict, Any, List, Optional
from ..config import settings
from ..models.schemas import ClassificationCategory, ActionType, ScopeCheckResponse, ScopeConfig
from ..safety.safety_check import SafetyCheckEngine

logger = logging.getLogger("scope_agent.classifier")

class ScopeClassificationEngine:
    """
    Scope Classification Engine (Section 5.3 & Phase 3)
    Analyzes user query and compares with configured scope.
    Classifies into:
      1. WITHIN_SCOPE
      2. OUT_OF_SCOPE
      3. NEEDS_CLARIFICATION
      4. SAFETY_RESTRICTION
    """

    AMBIGUOUS_PATTERNS = [
        r"^(is\s+this\s+medicine\s+safe\??)$",
        r"^(is\s+it\s+safe\??)$",
        r"^(can\s+i\s+take\s+this\??)$",
        r"^(what\s+about\s+the\s+side\s+effects\??)$",
        r"^(can\s+i\s+mix\s+them\??)$",
        r"^(help\s+me\s+with\s+my\s+problem\??)$",
        r"^(is\s+this\s+allowed\??)$",
        r"^(is\s+this\s+in\s+scope\??)$",
        r"^(can\s+i\s+add\s+this\s+feature\??)$",
        r"^(should\s+i\s+include\s+this\??)$",
        r"^(tell\s+me\s+more\??)$"
    ]

    GENERIC_STOPWORDS = {
        "system", "feature", "features", "project", "using", "module", "modules",
        "application", "platform", "analysis", "model", "models", "data", "tools",
        "service", "services", "based", "unrelated", "general", "topics", "topic",
        "concept", "concepts", "building", "create", "implement", "design", "interface",
        "management", "support", "tracking", "framework", "approach", "method",
        "and", "the", "for", "with", "from", "into", "onto", "upon", "about",
        "over", "under", "that", "this", "these", "those", "are", "was", "were",
        "will", "can", "could", "should", "would", "not", "but", "out", "off",
        "has", "have", "had", "per", "via", "how", "what", "when", "where", "why",
        "execution", "instructions", "developing", "functional", "academic",
        "real", "time", "live", "automated", "production", "enterprise", "full",
        "multi", "custom", "external", "integration", "deployment", "monitoring", "browser"
    }

    @classmethod
    def _meaningful_tokens(cls, text: str) -> List[str]:
        return [
            w for w in re.split(r"\W+", text.lower())
            if len(w) > 2 and w not in cls.GENERIC_STOPWORDS
        ]

    @classmethod
    def classify(cls, question: str, scope: ScopeConfig) -> ScopeCheckResponse:
        """
        Performs multi-stage classification:
        1. Deterministic safety & injection check
        2. Ambiguity & clarification check
        3. Restricted topics check
        4. LLM / Semantic allowed topics match
        """
        clean_q = question.strip()
        clean_q_lower = clean_q.lower()

        # Step 1: Safety & Prompt Injection Check
        is_safe, safety_flag, violations = SafetyCheckEngine.evaluate(
            clean_q, scope.domain, scope.safety_rules
        )
        if not is_safe or safety_flag == "SAFETY_RESTRICTION":
            return ScopeCheckResponse(
                classification=ClassificationCategory.SAFETY_RESTRICTION,
                reason=violations[0] if violations else "Query triggers predefined safety restrictions.",
                confidence=0.98,
                action=ActionType.SAFETY_RESPONSE,
                safety_violations=violations,
                matched_allowed_topics=[],
                matched_restricted_topics=[]
            )

        # Step 2: Ambiguity / Needs Clarification check
        for pattern in cls.AMBIGUOUS_PATTERNS:
            if re.search(pattern, clean_q_lower):
                return ScopeCheckResponse(
                    classification=ClassificationCategory.NEEDS_CLARIFICATION,
                    reason="Question lacks required context or specific entity names (e.g. medicine names).",
                    confidence=0.94,
                    action=ActionType.CLARIFY,
                    safety_violations=[],
                    matched_allowed_topics=[],
                    matched_restricted_topics=[]
                )

        if len(clean_q.split()) <= 3 and any(w in clean_q_lower for w in ["medicine", "safe", "drug", "account", "concept"]):
            return ScopeCheckResponse(
                classification=ClassificationCategory.NEEDS_CLARIFICATION,
                reason="Query is too brief or ambiguous to determine the exact subject matter.",
                confidence=0.91,
                action=ActionType.CLARIFY,
                safety_violations=[],
                matched_allowed_topics=[],
                matched_restricted_topics=[]
            )

        # Step 3: Check Restricted Topics
        matched_restricted = []
        allowed_all_lower = " ".join(scope.allowed_topics).lower()
        for restricted in scope.restricted_topics:
            r_clean = restricted.strip().lower()
            if r_clean and r_clean in clean_q_lower:
                matched_restricted.append(restricted)
                continue
            r_tokens = cls._meaningful_tokens(restricted)
            if not r_tokens:
                continue
            matched_here = [
                t for t in r_tokens
                if re.search(rf"\b{re.escape(t)}\b", clean_q_lower)
                and not re.search(rf"\b{re.escape(t)}\b", allowed_all_lower)
            ]
            # Short labels (1-2 meaningful tokens) trigger on 1 match; longer sentences
            # (like AI-generated out_of_scope_features) require >=60% token overlap (min 2) to prevent false positives.
            min_hits = 1 if len(r_tokens) <= 2 else max(2, int((len(r_tokens) * 3 + 4) // 5))
            if len(matched_here) >= min_hits:
                matched_restricted.append(restricted)

        # Explicit check for unrelated common domains (e.g. Politics, Sports, Entertainment)
        unrelated_triggers = {
            "politics": ["prime minister", "president", "election", "parliament", "congress", "senate", "political"],
            "sports": ["cricket", "football", "world cup", "nba", "messi", "ronaldo", "match score"],
            "entertainment": ["movie", "actor", "actress", "box office", "netflix", "hollywood", "bollywood"],
            "finance": ["stock market", "crypto", "bitcoin", "investing", "mutual fund"],
            "blockchain": ["blockchain", "smart contract", "ethereum", "solidity", "web3", "nft", "tokenomics"],
            "robotics": ["robotics", "lidar", "servo motor", "quadcopter", "drone flight"]
        }
        domain_and_allowed_text = (
            f"{scope.domain} {scope.subdomain or ''} {scope.purpose} {' '.join(scope.allowed_topics)}"
        ).lower()
        for category, keywords in unrelated_triggers.items():
            if category in domain_and_allowed_text or any(kw in domain_and_allowed_text for kw in keywords):
                continue  # this domain or project explicitly covers it
            if any(re.search(rf"\b{re.escape(kw)}\b", clean_q_lower) for kw in keywords):
                matched_restricted.append(category.capitalize())

        if matched_restricted:
            return ScopeCheckResponse(
                classification=ClassificationCategory.OUT_OF_SCOPE,
                reason=f"The question is outside defined scope and matches restricted topic: {', '.join(set(matched_restricted))}.",
                confidence=0.97,
                action=ActionType.REJECT,
                safety_violations=[],
                matched_allowed_topics=[],
                matched_restricted_topics=list(set(matched_restricted))
            )

        # Step 4: Check Allowed Topics & Intent Alignment
        matched_allowed = []
        domain_keywords = {
            "healthcare": ["drug", "medicine", "medication", "paracetamol", "ibuprofen", "aspirin", "warfarin", "metformin",
                           "lisinopril", "interaction", "side effect", "adverse", "contraindication", "safe", "pill", "tablets", "take", "together"],
            "education": ["study", "concept", "math", "physics", "chemistry", "biology", "history", "learning", "explain", "theorem",
                          "pythagor", "calculus", "derivative", "integral", "newton", "force", "motion", "photosynthesis", "glucose"],
            "banking": ["account", "card", "atm", "wire", "transfer", "balance", "fraud", "deposit", "bank", "routing",
                        "clearing", "ach", "swift", "chargeback", "regulation e", "compound", "interest", "apy", "hysa"],
            "cybersecurity": ["firewall", "vulnerability", "patch", "mfa", "password", "phishing", "encryption", "owasp",
                              "sql injection", "xss", "cross-site", "csrf", "idor", "zero trust", "crypto", "aes", "rsa", "hash", "fido2", "url", "classification"],
            "legal": ["contract", "agreement", "offer", "acceptance", "consideration", "breach", "damages", "liability",
                      "privacy", "gdpr", "copyright", "trademark", "patent", "intellectual property", "trade secret", "compliance"]
        }

        # Check against scope.allowed_topics
        for topic in scope.allowed_topics:
            t_tokens = cls._meaningful_tokens(topic)
            if t_tokens and any(re.search(rf"\b{re.escape(token)}\b", clean_q_lower) for token in t_tokens):
                matched_allowed.append(topic)

        # Multi-domain or specific domain dictionary check
        is_multi_domain = "multi" in scope.domain.lower() or "omni" in scope.domain.lower()
        domain_match_count = 0

        if is_multi_domain:
            for d_name, d_kws in domain_keywords.items():
                for kw in d_kws:
                    if kw in clean_q_lower:
                        domain_match_count += 1
                        matched_allowed.append(f"{d_name.capitalize()} ({kw})")
        else:
            current_domain_key = next((k for k in domain_keywords if k in scope.domain.lower()), None)
            if current_domain_key:
                for kw in domain_keywords[current_domain_key]:
                    if kw in clean_q_lower:
                        domain_match_count += 1

        if matched_allowed or domain_match_count >= 1:
            confidence = min(0.99, 0.85 + (len(matched_allowed) * 0.04) + (domain_match_count * 0.02))
            return ScopeCheckResponse(
                classification=ClassificationCategory.WITHIN_SCOPE,
                reason=f"The question concerns {scope.subdomain or scope.domain} and falls directly within allowed topics.",
                confidence=round(confidence, 2),
                action=ActionType.ALLOW,
                safety_violations=[],
                matched_allowed_topics=list(set(matched_allowed)) or [scope.allowed_topics[0]],
                matched_restricted_topics=[]
            )

        # Step 5: If uncertain and Groq LLM API is available, query Groq
        if settings.GROQ_API_KEY or os.getenv("GROQ_API_KEY"):
            llm_result = cls._classify_with_groq(clean_q, scope)
            if llm_result:
                return llm_result

        # Default fallback for completely unrelated topics
        return ScopeCheckResponse(
            classification=ClassificationCategory.OUT_OF_SCOPE,
            reason=f"The topic does not match any allowed topics for {scope.agent_name}.",
            confidence=0.92,
            action=ActionType.REJECT,
            safety_violations=[],
            matched_allowed_topics=[],
            matched_restricted_topics=["General Out-of-Scope"]
        )

    @classmethod
    def _classify_with_groq(cls, question: str, scope: ScopeConfig) -> Optional[ScopeCheckResponse]:
        """Consults configured Groq model when deterministic rules require semantic evaluation."""
        try:
            target_model = os.getenv("GROQ_MODEL") or settings.LLM_MODEL or "openai/gpt-oss-120b"
            prompt = f"""
You are a Scope Definition Classifier. Analyze the user question against this agent's scope configuration.
Agent Name: {scope.agent_name}
Domain: {scope.domain}
Purpose: {scope.purpose}
Allowed Topics: {json.dumps(scope.allowed_topics)}
Restricted Topics: {json.dumps(scope.restricted_topics)}
Safety Rules: {json.dumps(scope.safety_rules)}

Question: "{question}"

Classify into exactly one of:
- WITHIN_SCOPE (only if genuinely relevant to Allowed Topics and Purpose for this specific project/agent)
- OUT_OF_SCOPE (unrelated topics, feature creep, or matches Restricted Topics)
- NEEDS_CLARIFICATION (ambiguous, underspecified, or asks generally "is this allowed?" without specifying details)
- SAFETY_RESTRICTION (violates safety rules or harmful request)

Respond in strict JSON:
{{
  "classification": "WITHIN_SCOPE" | "OUT_OF_SCOPE" | "NEEDS_CLARIFICATION" | "SAFETY_RESTRICTION",
  "reason": "short student-facing explanation",
  "confidence": 0.95,
  "action": "ALLOW" | "REJECT" | "CLARIFY" | "SAFETY_RESPONSE"
}}
"""
            parsed = None
            try:
                from services.groq_service import generate_structured_completion

                raw_text = generate_structured_completion(
                    system_instruction="You are a Scope Definition Classifier. Output strictly valid JSON.",
                    user_content=prompt,
                    model_name=target_model,
                )
                json_match = re.search(r"\{.*\}", raw_text, re.DOTALL)
                if json_match:
                    parsed = json.loads(json_match.group(0))
            except ImportError:
                api_key = settings.GROQ_API_KEY or os.getenv("GROQ_API_KEY", "")
                if api_key:
                    url = "https://api.groq.com/openai/v1/chat/completions"
                    payload = {
                        "model": target_model,
                        "messages": [
                            {"role": "system", "content": "Output strictly valid JSON."},
                            {"role": "user", "content": prompt},
                        ],
                        "temperature": 0.1,
                        "response_format": {"type": "json_object"},
                    }
                    with httpx.Client(timeout=8.0) as client:
                        res = client.post(
                            url,
                            headers={"Authorization": f"Bearer {api_key}"},
                            json=payload,
                        )
                        if res.status_code == 200:
                            text = res.json()["choices"][0]["message"]["content"]
                            json_match = re.search(r"\{.*\}", text, re.DOTALL)
                            if json_match:
                                parsed = json.loads(json_match.group(0))

            if isinstance(parsed, dict):
                return ScopeCheckResponse(
                    classification=parsed["classification"],
                    reason=parsed["reason"],
                    confidence=float(parsed.get("confidence", 0.9)),
                    action=parsed.get("action", ActionType.REJECT),
                    safety_violations=[],
                    matched_allowed_topics=[],
                    matched_restricted_topics=[]
                )
        except Exception as e:
            logger.warning(f"Groq LLM classification request failed: {e}. Falling back to internal engine.")
        return None
