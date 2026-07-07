"""
Edupules — Person 2 / Module 2: Recommendation Engine — Schemas
==================================================================
Response models for the Module 2 Recommendation Engine endpoints.
Nested evidence/analysis fields are intentionally Dict[str, Any] —
same rationale as Module 1's schemas: the underlying data already has
its own validated shape at the point it was computed (Sprint 4 /
Module 1 engines, or this module's own dependency-graph computation);
re-declaring every nested key here would duplicate validation that
already happened upstream.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from datetime import datetime
from pydantic import BaseModel, ConfigDict


class RecommendationItemRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    course_id: int
    course_code: Optional[str] = None
    course_name: Optional[str] = None
    credits: Optional[int] = None
    category: Optional[str] = None
    recommendation_type: str
    priority: str
    recommendation_score: float
    confidence_score: float
    reason: str
    evidence: Dict[str, Any]
    expected_benefits: List[str]
    possible_risks: List[str]
    estimated_difficulty: str
    prerequisite_status: Dict[str, Any]
    dependency_analysis: Dict[str, Any]
    graduation_impact: str
    expected_gpa_impact: str
    expected_cgpa_impact: str
    credit_hour_impact: Optional[int] = None
    semester_load_impact: str


class RecommendationsRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    student_id: int
    recommendations: List[RecommendationItemRead]
    postponed_courses: List[Dict[str, Any]]
    risk_advisory: Optional[Dict[str, Any]] = None
    graduation_bottlenecks: List[Dict[str, Any]]
    critical_path: List[Dict[str, Any]]


class SemesterPlanRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    student_id: int
    strategy: str
    max_credits: Optional[int] = None
    total_credits: int
    courses: List[RecommendationItemRead]
    excluded_due_to_credit_cap: List[RecommendationItemRead]
    risk_advisory: Optional[Dict[str, Any]] = None


class AllStrategiesRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    aggressive: SemesterPlanRead
    balanced: SemesterPlanRead
    conservative: SemesterPlanRead


class SavedPlanRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    student_id: int
    term_id: int
    status: str
    total_credits: int
    max_credits: int
    is_ai_generated: bool
    ai_model_version: Optional[str] = None
    created_at: datetime


class RoadmapMilestone(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    semester_number: int
    planned_credits: int
    cumulative_credits_remaining_after: int
    projected_completion_pct: float


class RoadmapRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    student_id: int
    variant: str
    credits_remaining: int
    assumed_credits_per_semester: Optional[int] = None
    estimated_semesters_to_graduation: Optional[int] = None
    milestones: List[RoadmapMilestone]
    critical_checkpoints: List[RoadmapMilestone]
    graduation_eligibility_status: str
    note: str


class AllRoadmapVariantsRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    fast_track: RoadmapRead
    balanced: RoadmapRead
    low_risk: RoadmapRead


class DependencyAnalysisRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    unlocked_courses: List[Dict[str, Any]]
    blocked_courses: List[Dict[str, Any]]
    graduation_bottlenecks: List[Dict[str, Any]]
    critical_path: List[Dict[str, Any]]
    hidden_dependencies: List[Dict[str, Any]]


class SummerPlanRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    student_id: int
    has_summer_offerings: bool
    max_summer_credits: Optional[int] = None
    total_credits: int
    recommended_summer_courses: List[RecommendationItemRead]
    rationale: str


class WhatIfRequest(BaseModel):
    scenario: str  # register_course | fail_course | repeat_course | withdraw_course | credit_load
    hypothetical_grade: Optional[str] = None
    credit_hours: Optional[int] = None
    total_credit_hours: Optional[int] = None


class WhatIfResultRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, extra="allow")

    scenario: str
    assumptions: List[str] = []
    directional_impact: Dict[str, Any]


class RecommendationHistoryEntryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    plan_id: int
    term_id: int
    status: str
    total_credits: int
    max_credits: int
    ai_model_version: Optional[str] = None
    created_at: datetime
    course_ids: List[int]


class PlanComparisonRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    plan_a: Dict[str, Any]
    plan_b: Dict[str, Any]
    common_courses: List[int]
    only_in_plan_a: List[int]
    only_in_plan_b: List[int]
    credit_hour_difference: int
