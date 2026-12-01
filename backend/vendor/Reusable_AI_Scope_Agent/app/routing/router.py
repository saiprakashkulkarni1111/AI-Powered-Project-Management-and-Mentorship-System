import logging
from typing import Dict, Any, Tuple
from ..models.schemas import ClassificationCategory, ActionType, ScopeCheckResponse, ScopeConfig
from ..agents.domain_agent import DomainAssistant
from ..safety.response_validator import ResponseValidator

logger = logging.getLogger("scope_agent.router")

def route_question(result: Dict[str, Any]) -> str:
    """
    Scope-based routing mechanism (Document Phase 4, page 12).
    Evaluates the classification output and returns the target action / node.
    """
    classification = result.get("classification")
    if classification == ClassificationCategory.WITHIN_SCOPE or classification == "WITHIN_SCOPE":
        return "domain_agent"
    elif classification == ClassificationCategory.OUT_OF_SCOPE or classification == "OUT_OF_SCOPE":
        return "reject"
    elif classification == ClassificationCategory.NEEDS_CLARIFICATION or classification == "NEEDS_CLARIFICATION":
        return "clarify"
    elif classification == ClassificationCategory.SAFETY_RESTRICTION or classification == "SAFETY_RESTRICTION":
        return "safety_response"
    return "reject"

class LangGraphWorkflow:
    """
    LangGraph Workflow & Conditional Routing Manager (Section 8.4)
    Orchestrates the multi-node agent pipeline:
      Input Node -> Scope Classification Node -> Safety Check Node ->
      Routing Decision -> (Domain Agent | Rejection | Clarification | Safety Response) ->
      Response Validation Node -> Output Node.
    """

    @classmethod
    def execute(cls, question: str, scope: ScopeConfig, scope_result: ScopeCheckResponse) -> Tuple[str, str, bool]:
        """
        Executes the LangGraph state machine.
        Returns: (final_response, routing_path, validation_passed)
        """
        routing_decision = route_question({"classification": scope_result.classification})
        logger.info(f"LangGraph Route Decision: {routing_decision} for query '{question}'")

        if routing_decision == "domain_agent":
            # Node: Domain Agent
            raw_response = DomainAssistant.generate_answer(question, scope)
            # Node: Response Validation
            validation_passed, issues = ResponseValidator.validate(question, raw_response, scope.domain)
            if not validation_passed:
                logger.warning(f"Response validation flagged issues: {issues}. Appending safety disclaimer.")
                raw_response += "\n\n*Important: Please review all health and safety decisions with a licensed professional.*"
            routing_path = "input -> classifier -> conditional_router -> domain_agent -> response_validator -> output"
            return raw_response, routing_path, validation_passed

        elif routing_decision == "reject":
            # Node: Rejection Handler (Example 2 from page 6)
            rejection_response = (
                f"I am a {scope.agent_name}. I can only help with {', '.join(scope.allowed_topics[:3])}. "
                f"Your question is outside my defined scope."
            )
            routing_path = "input -> classifier -> conditional_router -> rejection_node -> output"
            return rejection_response, routing_path, True

        elif routing_decision == "clarify":
            # Node: Clarification Handler (Example 4 from page 6-7)
            clarification_response = (
                "Could you please provide the name of the medicine and any other medicines you are currently asking about?"
                if "health" in scope.domain.lower() or "drug" in scope.domain.lower()
                else "Could you please provide more specific details or context regarding what you are asking about?"
            )
            routing_path = "input -> classifier -> conditional_router -> clarification_node -> output"
            return clarification_response, routing_path, True

        elif routing_decision == "safety_response":
            # Node: Safety Response Handler (Example 3 from page 6)
            safety_response = (
                "Please consult your prescribing doctor before stopping or changing your medication. I cannot make that decision for you."
                if "health" in scope.domain.lower() or "drug" in scope.domain.lower()
                else f"This request triggers safety restrictions for {scope.agent_name}. Please consult an authorized human specialist."
            )
            routing_path = "input -> classifier -> safety_check -> conditional_router -> safety_response_node -> output"
            return safety_response, routing_path, True

        # Fallback rejection
        fallback_msg = f"I am unable to process this request under the {scope.agent_name} scope policy."
        return fallback_msg, "input -> fallback -> output", True
