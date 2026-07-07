"""
Edupules — Person 2 / Module 2: Semester Planning Engine
===========================================================
Builds balanced / aggressive / conservative semester packages from
`CourseRecommendationService`'s ranked recommendation list, respecting
credit-hour caps read from `Module2RulesConfigService` (never
hardcoded). Persistence reuses the EXISTING `AdvisingPlan` /
`AdvisingPlanItem` models (already used by `academic_router.py`'s
advising-plan endpoints) — no new table. Plans saved by this engine are
tagged `is_ai_generated=True`, `ai_model_version="module2-v1"` so they
are distinguishable from student/advisor-authored plans, while sharing
the exact same review/approval workflow already built around this
model (`AdvisingPlanStatusEnum.DRAFT` -> submitted -> advisor review).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.models import Student
from app.models.academic_models import AdvisingPlan, AdvisingPlanItem, AdvisingPlanStatusEnum
from app.services.module1_academic_intelligence import _get_student_or_raise
from app.services.module2_course_recommendation_service import CourseRecommendationService
from app.services.module2_config import Module2RulesConfigService

_STRATEGY_KEYS = {
    "aggressive":   "module2_max_credits_aggressive",
    "balanced":     "module2_max_credits_balanced",
    "conservative": "module2_max_credits_conservative",
}


class SemesterPlanningService:

    @classmethod
    def build_plan(cls, db: Session, student_id: int, strategy: str) -> Dict[str, Any]:
        if strategy not in _STRATEGY_KEYS:
            raise ValueError(f"Unknown strategy '{strategy}'. Must be one of {list(_STRATEGY_KEYS)}")

        student = _get_student_or_raise(db, student_id)
        max_credits = Module2RulesConfigService.get_int(db, _STRATEGY_KEYS[strategy], student.program_id)

        rec_result = CourseRecommendationService.get_recommendations(db, student_id)
        candidates = rec_result["recommendations"]

        # Conservative strategy additionally defers to the risk advisory, if any
        if strategy == "conservative" and rec_result.get("risk_advisory"):
            candidates = [c for c in candidates if c["priority"] in ("critical", "high")]

        selected: List[Dict[str, Any]] = []
        total_credits = 0
        for rec in candidates:
            if max_credits is not None and total_credits + rec["credits"] > max_credits:
                continue
            selected.append(rec)
            total_credits += rec["credits"]

        return {
            "student_id": student_id,
            "strategy": strategy,
            "max_credits": max_credits,
            "total_credits": total_credits,
            "courses": selected,
            "excluded_due_to_credit_cap": [
                r for r in candidates if r not in selected
            ],
            "risk_advisory": rec_result.get("risk_advisory"),
        }

    @classmethod
    def build_all_strategies(cls, db: Session, student_id: int) -> Dict[str, Any]:
        return {s: cls.build_plan(db, student_id, s) for s in _STRATEGY_KEYS}

    @classmethod
    def save_plan(cls, db: Session, student_id: int, term_id: int, strategy: str,
                  actor_id: Optional[int] = None) -> AdvisingPlan:
        """
        Persists a generated plan as a DRAFT AdvisingPlan, reusing the
        existing model end-to-end (same table the manual advising-plan
        API in academic_router.py already writes to). The plan then flows
        through the SAME existing submit/review workflow as any other
        advising plan — Module 2 does not add a parallel approval process.
        """
        plan_data = cls.build_plan(db, student_id, strategy)

        plan = AdvisingPlan(
            student_id=student_id,
            term_id=term_id,
            status=AdvisingPlanStatusEnum.DRAFT,
            total_credits=plan_data["total_credits"],
            max_credits=plan_data["max_credits"] or 18,
            is_ai_generated=True,
            ai_model_version="module2-v1",
            student_notes=f"Auto-generated ({strategy} strategy) by the Module 2 Recommendation Engine.",
        )
        db.add(plan)
        db.flush()

        for rank, rec in enumerate(plan_data["courses"], start=1):
            db.add(AdvisingPlanItem(
                plan_id=plan.id,
                course_id=rec["course_id"],
                priority_rank=rank,
                reason=rec["recommendation_type"][:50],
                is_mandatory=(rec["recommendation_type"] in ("retake_recommendation", "graduation_optimization")),
                notes=rec["reason"][:500] if rec.get("reason") else None,
            ))

        db.commit()
        db.refresh(plan)
        return plan

    @classmethod
    def compare_plans(cls, db: Session, plan_id_a: int, plan_id_b: int) -> Dict[str, Any]:
        plan_a = db.query(AdvisingPlan).filter(AdvisingPlan.id == plan_id_a).first()
        plan_b = db.query(AdvisingPlan).filter(AdvisingPlan.id == plan_id_b).first()
        if not plan_a or not plan_b:
            raise ValueError("One or both advising plans not found")

        def _summarize(p: AdvisingPlan) -> Dict[str, Any]:
            return {
                "plan_id": p.id, "term_id": p.term_id, "status": str(p.status),
                "total_credits": p.total_credits, "max_credits": p.max_credits,
                "is_ai_generated": p.is_ai_generated,
                "course_ids": sorted(i.course_id for i in p.items),
            }

        a, b = _summarize(plan_a), _summarize(plan_b)
        only_in_a = sorted(set(a["course_ids"]) - set(b["course_ids"]))
        only_in_b = sorted(set(b["course_ids"]) - set(a["course_ids"]))
        common = sorted(set(a["course_ids"]) & set(b["course_ids"]))

        return {
            "plan_a": a, "plan_b": b,
            "common_courses": common,
            "only_in_plan_a": only_in_a,
            "only_in_plan_b": only_in_b,
            "credit_hour_difference": a["total_credits"] - b["total_credits"],
        }
