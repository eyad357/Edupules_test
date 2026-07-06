"""
Edupules — Person 2 / Module 1: Student Academic Intelligence — Schemas
========================================================================
Response models for the Module 1 aggregate endpoints.

These are intentionally loose (dict-shaped, Any-typed nested fields)
because every field is sourced from the existing Sprint 4 / Enterprise
tables, whose own strict schemas already validate the underlying data
(app/schemas/sprint4_schemas.py, app/schemas/enterprise_schemas.py).
Re-declaring every nested field here would duplicate validation that
already happens at the point of persistence, which the assignment
explicitly says not to do ("reuse existing ... schemas").
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict


class AcademicPerformanceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    gpa: float
    cgpa: float
    semester_gpa: Optional[float] = None
    semester_gpa_term_id: Optional[int] = None
    major_gpa: str


class CreditAnalysisRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    earned_credit_hours: int
    registered_credit_hours: int
    attempted_credit_hours: int
    remaining_credit_hours: int
    transfer_credit_hours: int
    exempted_credit_hours: int
    failed_credit_hours: int
    required_credit_hours: int


class CourseAnalysisRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    completed_courses: List[Dict[str, Any]]
    failed_courses: List[Dict[str, Any]]
    repeated_courses: List[Dict[str, Any]]
    withdrawn_courses: List[Dict[str, Any]]
    transferred_courses: List[Dict[str, Any]]
    exempted_courses: List[Dict[str, Any]]
    currently_registered_courses: List[Dict[str, Any]]
    pending_grades: List[Dict[str, Any]]
    incomplete_courses: List[Dict[str, Any]]
    latest_attempts: List[Dict[str, Any]]
    best_attempts: List[Dict[str, Any]]


class AcademicStandingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    current_standing: str
    computed_standing: str
    graduation_eligible: bool
    recent_status_history: List[Dict[str, Any]]


class GraduationProgressRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    degree_progress_pct: float
    credits_completed: int
    credits_remaining: int
    mandatory_courses_remaining: int
    electives_remaining_credits: int
    department_requirements_remaining: Dict[str, Any]
    graduation_eligibility_status: str
    missing_requirements: List[str]
    category_breakdown: Dict[str, Any]


class SemesterIntelligenceEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    term_id: int
    term_code: Optional[str] = None
    term_name: Optional[str] = None
    semester_gpa: float
    registered_hours: Optional[int] = None
    earned_hours: Optional[int] = None
    failed_hours: int
    withdrawn_courses_count: int
    repeated_courses_count: int
    academic_standing: Optional[str] = None
    trend: str


class TimelineSummaryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    timeline: List[Dict[str, Any]]
    registrar_actions: List[Dict[str, Any]]
    total_events: int


class AcademicStatisticsRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    highest_semester_gpa: Optional[float] = None
    lowest_semester_gpa: Optional[float] = None
    average_semester_gpa: Optional[float] = None
    total_attempts: int
    total_passed_courses: int
    total_failed_courses: int
    pass_rate: Optional[float] = None
    failure_rate: Optional[float] = None
    course_success_ratio: Optional[float] = None


class RiskSummaryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    current_risk_level: str
    current_risk_score: float
    risk_factors: List[str]
    recommendations: List[str]
    historical_risk: List[Dict[str, Any]]
    improvement_trend: Optional[str] = None


class AcademicSummaryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    student_id: int
    cgpa: float
    semester_gpa: Optional[float] = None
    academic_standing: str
    graduation_eligible: bool
    degree_progress_pct: float
    credits_remaining: int
    current_risk_level: str


class FullAcademicProfileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    student_id: int
    student_number: Optional[str] = None
    program: Optional[str] = None
    track: Optional[str] = None
    academic_performance: AcademicPerformanceRead
    credit_analysis: CreditAnalysisRead
    course_analysis: CourseAnalysisRead
    academic_standing: AcademicStandingRead
    graduation_progress: GraduationProgressRead
    semester_intelligence: List[SemesterIntelligenceEntry]
    academic_statistics: AcademicStatisticsRead
    risk_summary: RiskSummaryRead


# ═══════════════════════════════════════════════════════════════════════════
# ENTERPRISE v2 — KPI / Health Score / Insights / Trends / Advisor
# ═══════════════════════════════════════════════════════════════════════════

class AcademicKPIRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    completion_rate_pct: Optional[float] = None
    credit_efficiency_pct: Optional[float] = None
    success_rate_pct: Optional[float] = None
    failure_rate_pct: Optional[float] = None
    repeat_ratio_pct: Optional[float] = None
    withdrawal_ratio_pct: Optional[float] = None
    semester_productivity_avg_earned_hours: Optional[float] = None
    average_credits_per_semester: Optional[float] = None
    academic_momentum: str
    performance_stability: Optional[str] = None
    flags: Dict[str, bool]


class HealthScoreRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    health_score: Optional[float] = None
    health_status: str
    trend: str
    factor_breakdown: Dict[str, Any]
    weights_used_sum: Optional[float] = None


class InsightRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    reason: str
    evidence: Dict[str, Any]
    severity: str
    recommendation: str
    confidence: str
    source: str


class TrendsRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    cgpa_trend: List[Dict[str, Any]]
    semester_gpa_trend: List[Dict[str, Any]]
    credit_trend: List[Dict[str, Any]]
    performance_trend: List[Dict[str, Any]]
    failure_trend: List[Dict[str, Any]]
    recovery_trend: List[Dict[str, Any]]
    academic_standing_timeline: List[Dict[str, Any]]
    risk_timeline: List[Dict[str, Any]]


class AdvisorStudentSnapshotRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    student_id: int
    student_summary: AcademicSummaryRead
    top_academic_risks: List[str]
    current_standing: str
    recent_performance: List[SemesterIntelligenceEntry]
    suggested_discussion_topics: List[str]
    recommended_interventions: Dict[str, Any]
    priority_level: str
    meeting_preparation_summary: str


class AdvisorAttentionListEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    student_id: int
    student_number: Optional[str] = None
    risk_level: str
    priority_level: str
    academic_standing: Optional[str] = None
    cgpa: Optional[float] = None

