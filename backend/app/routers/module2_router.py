"""
Edupules — Person 2 / Module 2: Recommendation Engine — Router
=================================================================
Mount in main.py:
    app.include_router(module2_router, prefix="/api/v1/recommendation-engine")

Every endpoint is a read composition over Module 1 + Sprint 4 engines,
except the `.../save` and history endpoints, which persist through the
EXISTING AdvisingPlan/AdvisingPlanItem models (no new table).

Audit: reuses Module1AuditService.log_view (same MODULE1_VIEW_ACCESSED
audit action, generic view-access category already added in Module 1
Enterprise v2 — no new enum value needed here, since this is the same
"a read-only academic-intelligence view was accessed" category).
"""

from __future__ import annotations

import logging
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.models.models import Student, User
from app.services.module2_course_recommendation_service import CourseRecommendationService
from app.services.module2_dependency_service import CourseDependencyService
from app.services.module2_semester_planner_service import SemesterPlanningService
from app.services.module2_roadmap_service import AcademicRoadmapService
from app.services.module2_summer_service import SummerPlanningService
from app.services.module2_whatif_service import WhatIfSimulationService
from app.services.module2_history_service import RecommendationHistoryService
from app.services.module1_audit import Module1AuditService
from app.schemas.module2_schemas import (
    RecommendationsRead, RecommendationItemRead, SemesterPlanRead, AllStrategiesRead, SavedPlanRead,
    RoadmapRead, AllRoadmapVariantsRead, DependencyAnalysisRead, SummerPlanRead,
    WhatIfRequest, WhatIfResultRead, RecommendationHistoryEntryRead, PlanComparisonRead,
)

try:
    from app.api.auth import get_current_user
except Exception:  # pragma: no cover
    async def get_current_user():  # type: ignore
        return None

logger = logging.getLogger(__name__)

module2_router = APIRouter(tags=["Person 2 — Module 2: Recommendation Engine"])


def _get_student_or_404(db: Session, student_id: int) -> Student:
    s = db.query(Student).filter(Student.id == student_id).first()
    if not s:
        raise HTTPException(status_code=404, detail=f"Student {student_id} not found")
    return s


def _audit(db: Session, student_id: int, view_name: str, current_user: Optional[User]):
    try:
        actor_id = current_user.id if current_user else None
        actor_role = current_user.role.value if current_user and hasattr(current_user.role, "value") else None
        Module1AuditService.log_view(db, student_id=student_id, view_name=view_name,
                                      actor_id=actor_id, actor_role=actor_role)
    except Exception:
        logger.exception("Module 2 audit logging failed for view=%s student=%s", view_name, student_id)


# ═══════════════════════════════════════════════════════════════════════════
# PART 1/2/3 — Course Recommendations (with priority/explainability built in)
# ═══════════════════════════════════════════════════════════════════════════

@module2_router.get(
    "/students/{student_id}/recommendations",
    response_model=RecommendationsRead,
    summary="Ranked, explainable course recommendations for this student",
    description=(
        "Evidence-based course recommendations composed from the existing "
        "dependency graph (CoursePrerequisite/CoursePostrequisite), Module 1's "
        "course/credit/graduation/risk views, and configurable Module 2 policy "
        "thresholds. Each recommendation includes priority, recommendation "
        "score, confidence score, reason, evidence, benefits, risks, "
        "prerequisite status, dependency analysis, and graduation/GPA/credit "
        "impact — never a black-box score with no explanation."
    ),
    responses={200: {"description": "Recommendations returned."}, 404: {"description": "Student not found."}},
)
def get_recommendations(student_id: int, db: Session = Depends(get_db),
                         current_user: Optional[User] = Depends(get_current_user)):
    _get_student_or_404(db, student_id)
    try:
        result = CourseRecommendationService.get_recommendations(db, student_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    _audit(db, student_id, "module2_recommendations", current_user)
    return result


@module2_router.get(
    "/students/{student_id}/recommendations/{course_id}/explanation",
    response_model=RecommendationItemRead,
    summary="Full explanation for one specific course recommendation",
    description="Returns the single recommendation entry for `course_id`, if it appears in the current recommendation list — 404 if the course isn't currently recommended (e.g. already passed or blocked).",
    responses={200: {"description": "Explanation returned."}, 404: {"description": "Student or recommendation not found."}},
)
def get_recommendation_explanation(student_id: int, course_id: int, db: Session = Depends(get_db),
                                    current_user: Optional[User] = Depends(get_current_user)):
    _get_student_or_404(db, student_id)
    result = CourseRecommendationService.get_recommendations(db, student_id)
    match = next((r for r in result["recommendations"] if r["course_id"] == course_id), None)
    if not match:
        raise HTTPException(status_code=404, detail=f"No active recommendation for course {course_id}")
    _audit(db, student_id, "module2_recommendation_explanation", current_user)
    return match


# ═══════════════════════════════════════════════════════════════════════════
# PART 4 — Dependency Intelligence
# ═══════════════════════════════════════════════════════════════════════════

@module2_router.get(
    "/students/{student_id}/dependency-analysis",
    response_model=DependencyAnalysisRead,
    summary="Prerequisite dependency graph: unlocked, blocked, bottlenecks, critical path, hidden dependencies",
    description="Built from the existing CoursePrerequisite/CoursePostrequisite tables — the same prerequisite-satisfaction definition as PrerequisiteService, applied read-only in bulk.",
    responses={200: {"description": "Dependency analysis returned."}, 404: {"description": "Student not found."}},
)
def get_dependency_analysis(student_id: int, db: Session = Depends(get_db),
                             current_user: Optional[User] = Depends(get_current_user)):
    _get_student_or_404(db, student_id)
    try:
        result = CourseDependencyService.get_dependency_analysis(db, student_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    _audit(db, student_id, "module2_dependency_analysis", current_user)
    return result


# ═══════════════════════════════════════════════════════════════════════════
# Semester Planning (balanced/aggressive/conservative)
# ═══════════════════════════════════════════════════════════════════════════

@module2_router.get(
    "/students/{student_id}/semester-plan",
    response_model=SemesterPlanRead,
    summary="Semester course package for a given load strategy",
    description="`strategy` is one of aggressive, balanced, conservative. Credit-hour caps come from Module2RulesConfigService (AcademicRulesConfig table) — never hardcoded.",
    responses={200: {"description": "Plan returned."}, 400: {"description": "Unknown strategy."}, 404: {"description": "Student not found."}},
)
def get_semester_plan(student_id: int,
                       strategy: str = Query("balanced", pattern="^(aggressive|balanced|conservative)$"),
                       db: Session = Depends(get_db),
                       current_user: Optional[User] = Depends(get_current_user)):
    _get_student_or_404(db, student_id)
    try:
        result = SemesterPlanningService.build_plan(db, student_id, strategy)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    _audit(db, student_id, "module2_semester_plan", current_user)
    return result


@module2_router.get(
    "/students/{student_id}/semester-plan/all",
    response_model=AllStrategiesRead,
    summary="All three semester-plan strategies at once, for side-by-side comparison",
    description="Returns aggressive, balanced, and conservative plans in one call so a UI can render them side by side without three separate requests.",
    responses={200: {"description": "Plans returned."}, 404: {"description": "Student not found."}},
)
def get_all_semester_plans(student_id: int, db: Session = Depends(get_db),
                           current_user: Optional[User] = Depends(get_current_user)):
    _get_student_or_404(db, student_id)
    result = SemesterPlanningService.build_all_strategies(db, student_id)
    _audit(db, student_id, "module2_semester_plan_all", current_user)
    return result


@module2_router.post(
    "/students/{student_id}/semester-plan/save",
    response_model=SavedPlanRead,
    status_code=201,
    summary="Persist a generated semester plan as a draft AdvisingPlan",
    description="Reuses the EXISTING AdvisingPlan/AdvisingPlanItem tables and the existing submit/review workflow — tags `is_ai_generated=True`, `ai_model_version='module2-v1'`.",
    responses={201: {"description": "Plan saved."}, 400: {"description": "Unknown strategy."}, 404: {"description": "Student not found."}},
)
def save_semester_plan(student_id: int, term_id: int,
                        strategy: str = Query("balanced", pattern="^(aggressive|balanced|conservative)$"),
                        db: Session = Depends(get_db),
                        current_user: Optional[User] = Depends(get_current_user)):
    _get_student_or_404(db, student_id)
    try:
        plan = SemesterPlanningService.save_plan(db, student_id, term_id, strategy,
                                                  actor_id=(current_user.id if current_user else None))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    _audit(db, student_id, "module2_semester_plan_saved", current_user)
    return plan


# ═══════════════════════════════════════════════════════════════════════════
# PART 5 — Academic Roadmap
# ═══════════════════════════════════════════════════════════════════════════

@module2_router.get(
    "/students/{student_id}/roadmap",
    response_model=RoadmapRead,
    summary="Projected remaining-semester roadmap for a given pacing variant",
    description="`variant` is one of fast_track, balanced, low_risk. Projection is derived from DegreeProgressService's current remaining-credit total; it is explicitly not a guarantee.",
    responses={200: {"description": "Roadmap returned."}, 400: {"description": "Unknown variant."}, 404: {"description": "Student not found."}},
)
def get_roadmap(student_id: int,
                variant: str = Query("balanced", pattern="^(fast_track|balanced|low_risk)$"),
                db: Session = Depends(get_db),
                current_user: Optional[User] = Depends(get_current_user)):
    _get_student_or_404(db, student_id)
    try:
        result = AcademicRoadmapService.get_roadmap(db, student_id, variant)
    except ValueError as e:
        raise HTTPException(status_code=400 if "variant" in str(e) else 404, detail=str(e))
    _audit(db, student_id, "module2_roadmap", current_user)
    return result


@module2_router.get(
    "/students/{student_id}/roadmap/all",
    response_model=AllRoadmapVariantsRead,
    summary="All three roadmap variants at once",
    description="Returns fast_track, balanced, and low_risk projections in one call for side-by-side comparison.",
    responses={200: {"description": "Roadmaps returned."}, 404: {"description": "Student not found."}},
)
def get_all_roadmaps(student_id: int, db: Session = Depends(get_db),
                      current_user: Optional[User] = Depends(get_current_user)):
    _get_student_or_404(db, student_id)
    result = AcademicRoadmapService.get_all_variants(db, student_id)
    _audit(db, student_id, "module2_roadmap_all", current_user)
    return result


@module2_router.get(
    "/students/{student_id}/graduation-planning",
    response_model=RoadmapRead,
    summary="Graduation planning view (alias for the balanced roadmap)",
    description="Convenience endpoint combining current graduation-eligibility status with the balanced roadmap projection — same underlying data as /roadmap?variant=balanced.",
    responses={200: {"description": "Graduation plan returned."}, 404: {"description": "Student not found."}},
)
def get_graduation_planning(student_id: int, db: Session = Depends(get_db),
                            current_user: Optional[User] = Depends(get_current_user)):
    _get_student_or_404(db, student_id)
    result = AcademicRoadmapService.get_roadmap(db, student_id, "balanced")
    _audit(db, student_id, "module2_graduation_planning", current_user)
    return result


# ═══════════════════════════════════════════════════════════════════════════
# PART 6 — Summer Planning
# ═══════════════════════════════════════════════════════════════════════════

@module2_router.get(
    "/students/{student_id}/summer-plan",
    response_model=SummerPlanRead,
    summary="Recommended summer courses, capped at the configured summer credit limit",
    description="Filters the core recommendation list down to courses with an open CourseOffering in a term flagged AcademicTerm.is_summer=True, respecting the configured summer credit-hour cap.",
    responses={200: {"description": "Summer plan returned."}, 404: {"description": "Student not found."}},
)
def get_summer_plan(student_id: int, db: Session = Depends(get_db),
                    current_user: Optional[User] = Depends(get_current_user)):
    _get_student_or_404(db, student_id)
    result = SummerPlanningService.get_summer_plan(db, student_id)
    _audit(db, student_id, "module2_summer_plan", current_user)
    return result


# ═══════════════════════════════════════════════════════════════════════════
# PART 7 — What-If Simulation
# ═══════════════════════════════════════════════════════════════════════════

@module2_router.post(
    "/students/{student_id}/simulate",
    response_model=WhatIfResultRead,
    summary="What-if simulation (register/fail/repeat/withdraw a course, or change credit load)",
    description=(
        "Read-only. Never writes to the database. CGPA projection is an exact "
        "algebraic extension of GPAEngine.calculate_cgpa's own real totals "
        "(not a second GPA engine); degree-progress/health/risk effects are "
        "reported as directional estimates, not fabricated numbers — see "
        "RECOMMENDATION_ENGINE_REPORT.md for the full reasoning."
    ),
    responses={200: {"description": "Simulation result returned."}, 400: {"description": "Unknown scenario."}, 404: {"description": "Student not found."}},
)
def simulate_what_if(student_id: int, request: WhatIfRequest, db: Session = Depends(get_db),
                      current_user: Optional[User] = Depends(get_current_user)):
    _get_student_or_404(db, student_id)
    params = {k: v for k, v in request.model_dump().items() if k != "scenario" and v is not None}
    try:
        result = WhatIfSimulationService.simulate(db, student_id, request.scenario, **params)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    _audit(db, student_id, "module2_whatif_simulation", current_user)
    return result


# ═══════════════════════════════════════════════════════════════════════════
# Recommendation History & Comparison
# ═══════════════════════════════════════════════════════════════════════════

@module2_router.get(
    "/students/{student_id}/recommendation-history",
    response_model=List[RecommendationHistoryEntryRead],
    summary="Previously saved AI-generated semester plans for this student",
    description="Reads the existing AdvisingPlan table filtered to is_ai_generated=True — no separate recommendation log table.",
    responses={200: {"description": "History returned (possibly empty)."}, 404: {"description": "Student not found."}},
)
def get_recommendation_history(student_id: int,
                                limit: int = Query(20, ge=1, le=100),
                                offset: int = Query(0, ge=0),
                                db: Session = Depends(get_db),
                                current_user: Optional[User] = Depends(get_current_user)):
    _get_student_or_404(db, student_id)
    try:
        result = RecommendationHistoryService.get_history(db, student_id, limit=limit, offset=offset)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    _audit(db, student_id, "module2_recommendation_history", current_user)
    return result


@module2_router.get(
    "/recommendation-comparison",
    response_model=PlanComparisonRead,
    summary="Compare two saved AdvisingPlan rows course-by-course",
    description="Diffs two previously saved plans (e.g. two saved semester-plan strategies) by course_id, returning common courses, courses unique to each plan, and the credit-hour difference.",
    responses={200: {"description": "Comparison returned."}, 404: {"description": "One or both plans not found."}},
)
def compare_recommendation_plans(plan_id_a: int, plan_id_b: int, db: Session = Depends(get_db),
                                  current_user: Optional[User] = Depends(get_current_user)):
    try:
        return SemesterPlanningService.compare_plans(db, plan_id_a, plan_id_b)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
