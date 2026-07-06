"""
Edupules — Person 2 / Module 1 Enterprise: Academic Trends Layer
===================================================================
Reshapes already-computed Sprint 4 / Module 1 data into dashboard-ready
time series. No new calculation of GPA, CGPA, credit hours, or risk —
every point in every series is read straight from an existing column
(e.g. StudentTermGPA.cgpa, which GPAEngine already writes on every term
finalization) or from Module 1's own composed views.
"""

from __future__ import annotations

from typing import Any, Dict, List

from sqlalchemy.orm import Session
from sqlalchemy import desc

from app.models.academic_models import StudentTermGPA, AcademicTerm
from app.models.sprint4_models import AcademicStatusHistory, AcademicRiskRecord
from app.services.module1_academic_intelligence import AcademicIntelligenceService, _get_student_or_raise


class AcademicTrendsService:

    @classmethod
    def get_trends(cls, db: Session, student_id: int) -> Dict[str, Any]:
        _get_student_or_raise(db, student_id)

        term_rows = (
            db.query(StudentTermGPA)
            .filter(StudentTermGPA.student_id == student_id, StudentTermGPA.finalized == True)
            .order_by(StudentTermGPA.term_id)
            .all()
        )
        term_ids = [r.term_id for r in term_rows]
        terms_by_id = {}
        if term_ids:
            for t in db.query(AcademicTerm).filter(AcademicTerm.id.in_(term_ids)).all():
                terms_by_id[t.id] = t

        def _label(term_id):
            t = terms_by_id.get(term_id)
            return t.code if t else str(term_id)

        cgpa_trend = [{"x": _label(r.term_id), "term_id": r.term_id, "y": float(r.cgpa or 0)} for r in term_rows]
        semester_gpa_trend = [{"x": _label(r.term_id), "term_id": r.term_id, "y": float(r.term_gpa or 0)} for r in term_rows]
        credit_trend = [{"x": _label(r.term_id), "term_id": r.term_id, "y": r.cumulative_hours_earned or 0} for r in term_rows]

        course = AcademicIntelligenceService.get_course_analysis(db, student_id)
        failed_by_term: Dict[int, int] = {}
        for c in course["failed_courses"]:
            failed_by_term[c["term_id"]] = failed_by_term.get(c["term_id"], 0) + 1
        failure_trend = [{"x": _label(r.term_id), "term_id": r.term_id, "y": failed_by_term.get(r.term_id, 0)} for r in term_rows]

        # Recovery trend: did term GPA rise the term immediately after a decline?
        recovery_trend = []
        for i in range(1, len(term_rows)):
            prev, cur = term_rows[i - 1], term_rows[i]
            declined_before = float(prev.term_gpa or 0) < (
                float(term_rows[i - 2].term_gpa or 0) if i >= 2 else float(prev.term_gpa or 0)
            )
            recovered = float(cur.term_gpa or 0) > float(prev.term_gpa or 0)
            recovery_trend.append({
                "x": _label(cur.term_id),
                "term_id": cur.term_id,
                "y": 1 if (declined_before and recovered) else 0,
            })

        standing_history = (
            db.query(AcademicStatusHistory)
            .filter(AcademicStatusHistory.student_id == student_id)
            .order_by(AcademicStatusHistory.occurred_at)
            .all()
        )
        standing_timeline = [
            {"x": h.occurred_at.isoformat() if h.occurred_at else None, "y": h.new_status}
            for h in standing_history
        ]

        risk_history = (
            db.query(AcademicRiskRecord)
            .filter(AcademicRiskRecord.student_id == student_id)
            .order_by(AcademicRiskRecord.assessed_at)
            .all()
        )
        risk_timeline = [
            {"x": r.assessed_at.isoformat() if r.assessed_at else None, "y": r.risk_level, "score": float(r.risk_score or 0)}
            for r in risk_history
        ]

        performance_trend = semester_gpa_trend  # same series, exposed under a second name per spec wording

        return {
            "cgpa_trend": cgpa_trend,
            "semester_gpa_trend": semester_gpa_trend,
            "credit_trend": credit_trend,
            "performance_trend": performance_trend,
            "failure_trend": failure_trend,
            "recovery_trend": recovery_trend,
            "academic_standing_timeline": standing_timeline,
            "risk_timeline": risk_timeline,
        }
