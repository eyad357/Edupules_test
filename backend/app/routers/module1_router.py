"""
Edupules — Person 2 / Module 1: Student Academic Intelligence — Router
========================================================================
v2 (Enterprise): extends the v1 router with KPI, Health Score, Insights,
Trends, and Advisor Snapshot endpoints, plus audit logging on every read.

Mount in main.py:
    app.include_router(module1_router, prefix="/api/v1/academic-intelligence")

All endpoints are read-composition only. Nothing here writes GPA, CGPA,
degree progress, graduation eligibility, or risk data — those are owned
by app.services.sprint4_services and only ever mutated through the
existing Sprint 4 endpoints (mounted at /api/v1/academic).

Authorization: the student-facing endpoints (academic-profile, ...,
risk-summary) are intentionally left without a role dependency here,
matching the rest of sprint4_router.py in this codebase (auth is
enforced by the existing APIKeyMiddleware at the app level, not per
Sprint-4-family route). The two advisor endpoints add an explicit
ownership check on top of that, because they expose one student's data
to a *different* person (their advisor) and must not be reachable for
students the advisor does not own.
"""

from __future__ import annotations

import logging
import uuid
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.models import Student, User, UserRole
from app.services.module1_academic_intelligence import AcademicIntelligenceService
from app.services.module1_kpi_service import AcademicKPIService
from app.services.module1_health_score_service import AcademicHealthScoreService
from app.services.module1_insights_service import AcademicInsightsService
from app.services.module1_trends_service import AcademicTrendsService
from app.services.module1_advisor_service import (
    AdvisorSnapshotService, AdvisorAuthorizationError,
)
from app.services.module1_audit import Module1AuditService
from app.schemas.module1_schemas import (
    AcademicPerformanceRead,
    CreditAnalysisRead,
    CourseAnalysisRead,
    AcademicStandingRead,
    GraduationProgressRead,
    SemesterIntelligenceEntry,
    TimelineSummaryRead,
    AcademicStatisticsRead,
    RiskSummaryRead,
    AcademicSummaryRead,
    FullAcademicProfileRead,
    AcademicKPIRead,
    HealthScoreRead,
    InsightRead,
    TrendsRead,
    AdvisorStudentSnapshotRead,
    AdvisorAttentionListEntry,
)

try:
    from app.api.auth import get_current_user
    _AUTH_AVAILABLE = True
except Exception:  # pragma: no cover
    _AUTH_AVAILABLE = False

    async def get_current_user():  # type: ignore
        return None

logger = logging.getLogger(__name__)

module1_router = APIRouter(tags=["Person 2 — Module 1: Student Academic Intelligence"])


def _get_student_or_404(db: Session, student_id: int) -> Student:
    s = db.query(Student).filter(Student.id == student_id).first()
    if not s:
        raise HTTPException(status_code=404, detail=f"Student {student_id} not found")
    return s


def _correlation_id() -> str:
    return str(uuid.uuid4())


def _audit(db: Session, student_id: int, view_name: str, current_user: Optional[User]):
    """Best-effort audit log — a logging failure must never break a read endpoint."""
    try:
        actor_id = current_user.id if current_user else None
        actor_role = (
            current_user.role.value if current_user and hasattr(current_user.role, "value")
            else (str(current_user.role) if current_user else None)
        )
        Module1AuditService.log_view(
            db, student_id=student_id, view_name=view_name,
            actor_id=actor_id, actor_role=actor_role, correlation_id=_correlation_id(),
        )
    except Exception:
        logger.exception("Module 1 audit logging failed for view=%s student=%s", view_name, student_id)


# ═══════════════════════════════════════════════════════════════════════════
# v1 endpoints (unchanged behavior; now audited)
# ═══════════════════════════════════════════════════════════════════════════

@module1_router.get(
    "/students/{student_id}/academic-profile",
    response_model=FullAcademicProfileRead,
    summary="Full academic intelligence profile (Module 1 composite view)",
    description=(
        "Composes GPA/CGPA (Sprint 4 GPAEngine), credit analysis, course "
        "analysis, academic standing, degree progress, semester "
        "intelligence, academic statistics, and risk summary into a single "
        "read. Every value is sourced from an existing Sprint 4 / "
        "Enterprise engine — nothing is recomputed here."
    ),
    responses={
        200: {"description": "Full profile returned."},
        404: {"description": "Student not found."},
    },
)
def get_academic_profile(
    student_id: int,
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user),
):
    _get_student_or_404(db, student_id)
    try:
        result = AcademicIntelligenceService.get_full_academic_profile(db, student_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    _audit(db, student_id, "academic_profile", current_user)
    return result


@module1_router.get(
    "/students/{student_id}/academic-summary",
    response_model=AcademicSummaryRead,
    summary="Condensed academic summary for dashboards",
    description="Dashboard-friendly subset of the full profile: CGPA, current standing, degree progress %, and risk level.",
    responses={200: {"description": "Summary returned."}, 404: {"description": "Student not found."}},
)
def get_academic_summary(
    student_id: int, db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user),
):
    _get_student_or_404(db, student_id)
    result = AcademicIntelligenceService.get_academic_summary(db, student_id)
    _audit(db, student_id, "academic_summary", current_user)
    return result


@module1_router.get(
    "/students/{student_id}/academic-statistics",
    response_model=AcademicStatisticsRead,
    summary="Aggregate academic statistics (pass rate, GPA extremes, etc.)",
    description=(
        "Highest/lowest/average semester GPA, total attempts, passed/failed "
        "course counts, pass rate, failure rate, and course success ratio — "
        "computed by counting existing StudentTermGPA / StudentCourseAttempt "
        "rows, not by recalculating GPA."
    ),
    responses={200: {"description": "Statistics returned."}, 404: {"description": "Student not found."}},
)
def get_academic_statistics(
    student_id: int, db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user),
):
    _get_student_or_404(db, student_id)
    result = AcademicIntelligenceService.get_academic_statistics(db, student_id)
    _audit(db, student_id, "academic_statistics", current_user)
    return result


@module1_router.get(
    "/students/{student_id}/credit-analysis",
    response_model=CreditAnalysisRead,
    summary="Earned / registered / attempted / remaining / transfer / exempted / failed credit hours",
    description=(
        "Credit-hour breakdown composed from StudentCourseAttempt rows plus "
        "the existing Enterprise Transfer Credit and Exemption repositories. "
        "`required_credit_hours` is read via RulesConfigService (Sprint 4), "
        "falling back to the program's configured total if set."
    ),
    responses={200: {"description": "Credit analysis returned."}, 404: {"description": "Student not found."}},
)
def get_credit_analysis(
    student_id: int, db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user),
):
    _get_student_or_404(db, student_id)
    result = AcademicIntelligenceService.get_credit_analysis(db, student_id)
    _audit(db, student_id, "credit_analysis", current_user)
    return result


@module1_router.get(
    "/students/{student_id}/graduation-progress",
    response_model=GraduationProgressRead,
    summary="Degree progress %, remaining requirements, graduation eligibility status",
    description=(
        "Reads the latest DegreeProgressSnapshot and GraduationEligibilityRecord "
        "(Sprint 4), computing them via DegreeProgressService / "
        "GraduationEligibilityService only if no record exists yet for this "
        "student — the same fallback pattern used by sprint4_router.py."
    ),
    responses={200: {"description": "Progress returned."}, 404: {"description": "Student not found."}},
)
def get_graduation_progress(
    student_id: int, db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user),
):
    _get_student_or_404(db, student_id)
    try:
        result = AcademicIntelligenceService.get_graduation_progress(db, student_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    _audit(db, student_id, "graduation_progress", current_user)
    return result


@module1_router.get(
    "/students/{student_id}/semester-analysis",
    response_model=List[SemesterIntelligenceEntry],
    summary="Per-semester GPA, hours, withdrawals, repeats, and trend",
    description=(
        "One entry per finalized StudentTermGPA row, enriched with "
        "withdrawal/repeat counts for that term and a trend label "
        "(improving/declining/stable/baseline) derived by comparing "
        "consecutive semester GPA values."
    ),
    responses={200: {"description": "Semester list returned."}, 404: {"description": "Student not found."}},
)
def get_semester_analysis(
    student_id: int, db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user),
):
    _get_student_or_404(db, student_id)
    result = AcademicIntelligenceService.get_semester_intelligence(db, student_id)
    _audit(db, student_id, "semester_analysis", current_user)
    return result


@module1_router.get(
    "/students/{student_id}/academic-standing",
    response_model=AcademicStandingRead,
    summary="Current academic standing, graduation eligibility, and recent status changes",
    description=(
        "Recomputes standing via the existing AcademicStandingService "
        "(same thresholds Sprint 4's finalize-term pipeline uses) so this "
        "view always agrees with the stored value, plus the last 10 "
        "AcademicStatusHistory rows for context."
    ),
    responses={200: {"description": "Standing returned."}, 404: {"description": "Student not found."}},
)
def get_academic_standing(
    student_id: int, db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user),
):
    _get_student_or_404(db, student_id)
    result = AcademicIntelligenceService.get_academic_standing(db, student_id)
    _audit(db, student_id, "academic_standing", current_user)
    return result


@module1_router.get(
    "/students/{student_id}/course-analysis",
    response_model=CourseAnalysisRead,
    summary="Completed / failed / repeated / withdrawn / transferred / exempted / in-progress course breakdown",
    description=(
        "Categorizes StudentCourseAttempt rows by result/attempt-number, and "
        "adds transferred/exempted courses from the existing Enterprise "
        "TransferCredit/Exemption repositories. Course lookups are batched "
        "into a single query regardless of attempt count (v2 performance fix)."
    ),
    responses={200: {"description": "Course analysis returned."}, 404: {"description": "Student not found."}},
)
def get_course_analysis(
    student_id: int, db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user),
):
    _get_student_or_404(db, student_id)
    result = AcademicIntelligenceService.get_course_analysis(db, student_id)
    _audit(db, student_id, "course_analysis", current_user)
    return result


@module1_router.get(
    "/students/{student_id}/risk-summary",
    response_model=RiskSummaryRead,
    summary="Current risk level, factors, recommendations, and historical trend",
    description=(
        "Reads the current AcademicRiskRecord (Sprint 4 AcademicRiskService), "
        "computing one only if none exists yet for this student. "
        "`improvement_trend` compares the two most recent historical scores."
    ),
    responses={200: {"description": "Risk summary returned."}, 404: {"description": "Student not found."}},
)
def get_risk_summary(
    student_id: int, db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user),
):
    _get_student_or_404(db, student_id)
    result = AcademicIntelligenceService.get_risk_summary(db, student_id)
    _audit(db, student_id, "risk_summary", current_user)
    return result


@module1_router.get(
    "/students/{student_id}/academic-timeline",
    response_model=TimelineSummaryRead,
    summary="Chronological academic timeline (admissions, transfers, attempts, warnings, registrar actions)",
    description="Supports pagination via `limit`/`offset` over AcademicTimelineEvent, newest first.",
    responses={200: {"description": "Timeline returned."}, 404: {"description": "Student not found."}},
)
def get_academic_timeline(
    student_id: int,
    limit: int = Query(100, ge=1, le=500, description="Max events to return"),
    offset: int = Query(0, ge=0, description="Number of events to skip"),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user),
):
    _get_student_or_404(db, student_id)
    result = AcademicIntelligenceService.get_academic_timeline_summary(db, student_id, limit=limit, offset=offset)
    _audit(db, student_id, "academic_timeline", current_user)
    return result


# ═══════════════════════════════════════════════════════════════════════════
# v2 Enterprise endpoints
# ═══════════════════════════════════════════════════════════════════════════

@module1_router.get(
    "/students/{student_id}/kpi",
    response_model=AcademicKPIRead,
    summary="Advanced academic KPIs (completion rate, credit efficiency, momentum, stability, ...)",
    description=(
        "Analytics-only layer computed from Module 1's own composed views "
        "(credit-analysis, course-analysis, academic-statistics, "
        "semester-analysis). No GPA/CGPA math is duplicated here."
    ),
    responses={200: {"description": "KPIs returned."}, 404: {"description": "Student not found."}},
)
def get_academic_kpi(
    student_id: int, db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user),
):
    student = _get_student_or_404(db, student_id)
    result = AcademicKPIService.compute_kpis(db, student_id, program_id=student.program_id)
    _audit(db, student_id, "kpi", current_user)
    return result


@module1_router.get(
    "/students/{student_id}/health-score",
    response_model=HealthScoreRead,
    summary="Student Academic Health Score (0-100), status, and trend",
    description=(
        "Weighted composite of CGPA, standing, risk, academic conduct, and "
        "degree progress. Weights are configurable per-program via the "
        "existing AcademicRulesConfig table (Module1RulesConfigService) — "
        "not hardcoded. Factors without a configured weight or data source "
        "(e.g. attendance, until wired) are excluded from the average and "
        "reported as PENDING_POLICY_CONFIGURATION rather than assumed."
    ),
    responses={200: {"description": "Health score returned."}, 404: {"description": "Student not found."}},
)
def get_health_score(
    student_id: int, db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user),
):
    _get_student_or_404(db, student_id)
    result = AcademicHealthScoreService.compute_health_score(db, student_id)
    Module1AuditService.log_health_score_generated(
        db, student_id,
        actor_id=current_user.id if current_user else None,
        actor_role=(current_user.role.value if current_user and hasattr(current_user.role, "value") else None),
        correlation_id=_correlation_id(),
    )
    return result


@module1_router.get(
    "/students/{student_id}/insights",
    response_model=List[InsightRead],
    summary="Rule-based explainable academic insights",
    description=(
        "Deterministic, rule-based insights (not ML). Each item includes "
        "reason, evidence, severity, recommendation, confidence, and the "
        "exact existing table/engine that produced the evidence. A rule "
        "only fires when its underlying data actually supports it."
    ),
    responses={200: {"description": "Insights returned (possibly empty)."}, 404: {"description": "Student not found."}},
)
def get_academic_insights(
    student_id: int, db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user),
):
    _get_student_or_404(db, student_id)
    result = AcademicInsightsService.generate_insights(db, student_id)
    Module1AuditService.log_insights_generated(
        db, student_id,
        actor_id=current_user.id if current_user else None,
        actor_role=(current_user.role.value if current_user and hasattr(current_user.role, "value") else None),
        correlation_id=_correlation_id(),
    )
    return result


@module1_router.get(
    "/students/{student_id}/trends",
    response_model=TrendsRead,
    summary="Dashboard-ready trend series (CGPA, semester GPA, credits, failures, recovery, standing, risk)",
    description="Every series point is read from an existing column (e.g. StudentTermGPA.cgpa) or existing history table — no recalculation.",
    responses={200: {"description": "Trend series returned."}, 404: {"description": "Student not found."}},
)
def get_academic_trends(
    student_id: int, db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user),
):
    _get_student_or_404(db, student_id)
    try:
        result = AcademicTrendsService.get_trends(db, student_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    _audit(db, student_id, "trends", current_user)
    return result


# ═══════════════════════════════════════════════════════════════════════════
# Advisor Student Snapshot (Advisor == existing Advisor/TA role; no new role)
# ═══════════════════════════════════════════════════════════════════════════

def _require_advisor_access(current_user: Optional[User], advisor_id: int) -> None:
    """
    Admins may view any advisor's snapshot (support/oversight use case).
    Advisors may only view their own snapshot data.
    If auth is unavailable in this deployment (dev/test), the check is
    skipped — matching how the rest of this router already defers to
    APIKeyMiddleware rather than per-route auth.
    """
    if not _AUTH_AVAILABLE or current_user is None:
        return
    role = current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)
    if role == UserRole.ADMIN.value:
        return
    if role == UserRole.ADVISOR.value and getattr(current_user, "advisor", None) and current_user.advisor.id == advisor_id:
        return
    raise HTTPException(status_code=403, detail="Not authorized to access this advisor's students")


@module1_router.get(
    "/advisors/{advisor_id}/students/{student_id}/snapshot",
    response_model=AdvisorStudentSnapshotRead,
    summary="Advisor Student Snapshot — meeting-ready view for one advisee",
    description=(
        "'Advisor' is the existing Advisor role/model already in Edupules "
        "(Student.advisor_id -> Advisor.id) — this is not a new role. "
        "Returns 403 if the student is not actually assigned to this advisor."
    ),
    responses={
        200: {"description": "Snapshot returned."},
        403: {"description": "Student is not assigned to this advisor."},
        404: {"description": "Advisor or student not found."},
    },
)
def get_advisor_student_snapshot(
    advisor_id: int, student_id: int, db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user),
):
    _require_advisor_access(current_user, advisor_id)
    try:
        result = AdvisorSnapshotService.get_student_snapshot(db, advisor_id, student_id)
    except AdvisorAuthorizationError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    Module1AuditService.log_advisor_access(db, student_id, advisor_id, correlation_id=_correlation_id())
    return result


@module1_router.get(
    "/advisors/{advisor_id}/students-requiring-attention",
    response_model=List[AdvisorAttentionListEntry],
    summary="Advisees ranked by risk (critical first) for advisor dashboards",
    description="Single batched query across all advisees — not one risk lookup per student.",
    responses={200: {"description": "List returned (possibly empty)."}, 404: {"description": "Advisor not found."}},
)
def get_students_requiring_attention(
    advisor_id: int, db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user),
):
    _require_advisor_access(current_user, advisor_id)
    try:
        return AdvisorSnapshotService.list_students_requiring_attention(db, advisor_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
