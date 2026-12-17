"""
Pydantic Schemas & Deterministic Scoring Logic for AETHERIS Risk Assessment & Mitigation Agent.

Preserves teammate's exact risk scoring & severity thresholds:
- Score = Likelihood (1..5) * Impact (1..5)
- Severity:
  - Low: 1-4
  - Medium: 5-9
  - High: 10-15
  - Critical: 16-25
"""

from enum import Enum
from typing import Any, List, Optional

from pydantic import BaseModel, Field, field_validator


class RiskCategory(str, Enum):
    TECHNICAL = "Technical"
    SECURITY = "Security"
    SCHEDULE = "Schedule"
    RESOURCE = "Resource"
    ARCHITECTURE = "Architecture"
    COMPLIANCE = "Compliance"
    SCOPE = "Scope"
    DEPENDENCY = "Dependency"


class RiskStatus(str, Enum):
    OPEN = "open"
    MITIGATING = "mitigating"
    RESOLVED = "resolved"


class RiskSeverity(str, Enum):
    LOW = "Low"
    MEDIUM = "Medium"
    HIGH = "High"
    CRITICAL = "Critical"


_CATEGORY_MAP = {c.value.lower(): c.value for c in RiskCategory}
_CATEGORY_ALIASES = {
    "tech": "Technical",
    "sec": "Security",
    "timeline": "Schedule",
    "time": "Schedule",
    "scope-related": "Scope",
    "scope_related": "Scope",
    "dependency-related": "Dependency",
    "dependency_related": "Dependency",
    "dependencies": "Dependency",
    "team": "Resource",
    "resources": "Resource",
    "arch": "Architecture",
}


def normalize_category(value: Any) -> str:
    clean = str(value or "Technical").strip()
    low = clean.lower()
    if low in _CATEGORY_MAP:
        return _CATEGORY_MAP[low]
    if low in _CATEGORY_ALIASES:
        return _CATEGORY_ALIASES[low]
    return "Technical"


def validate_likelihood_impact(likelihood: Any, impact: Any) -> tuple[int, int]:
    """Strictly validates that likelihood and impact are integers in [1, 5]."""
    for field_name, raw in (("likelihood", likelihood), ("impact", impact)):
        if isinstance(raw, bool):
            raise ValueError(f"{field_name} must be an integer between 1 and 5.")
        try:
            if isinstance(raw, float) and not raw.is_integer():
                raise ValueError(f"{field_name} must be an integer between 1 and 5.")
            val = int(raw)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{field_name} must be an integer between 1 and 5.") from exc
        if val < 1 or val > 5:
            raise ValueError(f"{field_name} must be between 1 and 5 (got {val}).")
    return int(likelihood), int(impact)


def compute_risk_score_and_severity(likelihood: int, impact: int) -> tuple[int, str]:
    """Deterministically computes score = likelihood * impact and severity tier in Python."""
    l_val, i_val = validate_likelihood_impact(likelihood, impact)
    score = l_val * i_val
    if score >= 16:
        sev = RiskSeverity.CRITICAL.value
    elif score >= 10:
        sev = RiskSeverity.HIGH.value
    elif score >= 5:
        sev = RiskSeverity.MEDIUM.value
    else:
        sev = RiskSeverity.LOW.value
    return score, sev


class MitigationStepModel(BaseModel):
    step_id: Optional[str] = None
    text: str = Field(..., min_length=2, max_length=500)
    done: bool = False
    linked_task_id: Optional[str] = None


class RiskAssessRequest(BaseModel):
    scenario: Optional[str] = Field(default="", max_length=1500)
    include_progress_context: bool = True


class RiskManualCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    category: str = Field(default="Technical")
    description: str = Field(..., min_length=5, max_length=2000)
    likelihood: int = Field(..., ge=1, le=5)
    impact: int = Field(..., ge=1, le=5)
    mitigations: List[str] = Field(default_factory=list)

    @field_validator("category", mode="before")
    @classmethod
    def _norm_cat(cls, v: Any) -> str:
        return normalize_category(v)


class RiskUpdateRequest(BaseModel):
    likelihood: Optional[int] = Field(default=None, ge=1, le=5)
    impact: Optional[int] = Field(default=None, ge=1, le=5)
    status: Optional[RiskStatus] = None
    category: Optional[str] = None
    description: Optional[str] = Field(default=None, min_length=3, max_length=2000)
    monitor_note: Optional[str] = Field(default=None, max_length=1000)
    mitigations: Optional[List[MitigationStepModel]] = None

    @field_validator("category", mode="before")
    @classmethod
    def _norm_cat(cls, v: Any) -> Optional[str]:
        return normalize_category(v) if v is not None else None


class MitigationChecklistUpdateRequest(BaseModel):
    step_index: int = Field(..., ge=0)
    done: bool


class RiskReassessRequest(BaseModel):
    reason: Optional[str] = Field(default="", max_length=1000)
    likelihood: Optional[int] = Field(default=None, ge=1, le=5)
    impact: Optional[int] = Field(default=None, ge=1, le=5)


class MitigationToTaskRequest(BaseModel):
    step_index: int = Field(..., ge=0)
    confirmed: bool = False
    priority: str = Field(default="P1")
    due_date: Optional[str] = None
