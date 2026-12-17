"""Pydantic Schemas & Normalizers for AETHERIS Technology Stack Recommendation Agent."""

from __future__ import annotations

from typing import List, Optional
from pydantic import BaseModel, Field


STANDARD_STACK_CATEGORIES = (
    "Frontend",
    "Backend",
    "Database",
    "Frameworks & Libraries",
    "Development Tools",
    "Testing Tools",
    "Deployment & Hosting",
)


class TechStackCategoryRecommendation(BaseModel):
    category: str = Field(..., min_length=1, max_length=120)
    primary_choice: str = Field(..., min_length=1, max_length=200)
    technologies: List[str] = Field(default_factory=list)
    reason: str = Field(default="", max_length=1000)
    alternatives: List[str] = Field(default_factory=list)
    trade_offs: str = Field(default="", max_length=800)
    skill_match_note: str = Field(default="", max_length=500)


class TechStackRecommendationReport(BaseModel):
    architecture_overview: str = Field(..., min_length=5, max_length=2000)
    categories: List[TechStackCategoryRecommendation] = Field(default_factory=list)
    recommended_core_stack: List[str] = Field(default_factory=list)
    skill_gaps_and_learning: List[str] = Field(default_factory=list)
    resource_and_budget_fit: Optional[str] = Field(default="", max_length=800)
