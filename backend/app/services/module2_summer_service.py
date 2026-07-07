"""
Edupules — Person 2 / Module 2: Summer Planning Engine
=========================================================
Filters CourseRecommendationService's output down to courses actually
offered in a summer term (AcademicTerm.is_summer == True, an existing
field), respecting the summer credit-hour cap from
Module2RulesConfigService. No separate recommendation logic — this is
a view over the same recommendation list Part 1 already produces.
"""

from __future__ import annotations

from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.models.academic_models import AcademicTerm, CourseOffering
from app.services.module1_academic_intelligence import _get_student_or_raise
from app.services.module2_course_recommendation_service import CourseRecommendationService
from app.services.module2_config import Module2RulesConfigService


class SummerPlanningService:

    @classmethod
    def get_summer_plan(cls, db: Session, student_id: int) -> Dict[str, Any]:
        student = _get_student_or_raise(db, student_id)

        summer_terms = db.query(AcademicTerm).filter(AcademicTerm.is_summer == True).all()
        summer_term_ids = {t.id for t in summer_terms}

        offered_course_ids = set()
        if summer_term_ids:
            offerings = db.query(CourseOffering).filter(
                CourseOffering.term_id.in_(summer_term_ids), CourseOffering.is_open == True,
            ).all()
            offered_course_ids = {o.course_id for o in offerings}

        rec_result = CourseRecommendationService.get_recommendations(db, student_id)
        max_summer_credits = Module2RulesConfigService.get_int(db, "module2_max_credits_summer", student.program_id)

        summer_candidates = [
            r for r in rec_result["recommendations"] if r["course_id"] in offered_course_ids
        ] if offered_course_ids else []

        selected: List[Dict[str, Any]] = []
        total = 0
        for rec in summer_candidates:
            if max_summer_credits is not None and total + rec["credits"] > max_summer_credits:
                continue
            selected.append(rec)
            total += rec["credits"]

        return {
            "student_id": student_id,
            "has_summer_offerings": bool(offered_course_ids),
            "max_summer_credits": max_summer_credits,
            "total_credits": total,
            "recommended_summer_courses": selected,
            "rationale": (
                "Summer courses prioritized are the same ranked recommendations "
                "from the core recommendation engine (retakes and graduation "
                "blockers first), restricted to courses with an open summer "
                "CourseOffering and capped at the configured summer credit limit."
            ),
        }
