"""
Edupules — Person 2 / Module 2: Recommendation History
==========================================================
Reads back plans previously saved by SemesterPlanningService.save_plan
(existing `AdvisingPlan` table, filtered to `is_ai_generated == True`).
No new table — "history" is simply a query over data this module
already writes through the existing model.
"""

from __future__ import annotations

from typing import Any, Dict, List

from sqlalchemy import desc
from sqlalchemy.orm import Session, joinedload

from app.models.academic_models import AdvisingPlan, AdvisingPlanItem
from app.services.module1_academic_intelligence import _get_student_or_raise


class RecommendationHistoryService:

    @classmethod
    def get_history(cls, db: Session, student_id: int, limit: int = 20, offset: int = 0) -> List[Dict[str, Any]]:
        _get_student_or_raise(db, student_id)
        plans = (
            db.query(AdvisingPlan)
            .options(joinedload(AdvisingPlan.items))
            .filter(AdvisingPlan.student_id == student_id, AdvisingPlan.is_ai_generated == True)
            .order_by(desc(AdvisingPlan.created_at))
            .offset(offset)
            .limit(limit)
            .all()
        )
        return [
            {
                "plan_id": p.id, "term_id": p.term_id, "status": str(p.status),
                "total_credits": p.total_credits, "max_credits": p.max_credits,
                "ai_model_version": p.ai_model_version,
                "created_at": p.created_at,
                "course_ids": [i.course_id for i in p.items],
            }
            for p in plans
        ]
