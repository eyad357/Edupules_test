"""
Edupules — Person 2 / Module 1 Enterprise: Advisor Student Snapshot
======================================================================
"Advisor" here is the existing `Advisor` model/role already in the
system (app/models/models.py) — the same role the rest of Edupules
already treats as the Teaching-Assistant-facing advising role
(Student.advisor_id -> Advisor.id). No new role, table, or permission
concept is introduced.

Authorization: a snapshot may only be produced for students that are
actually assigned to the requesting advisor (Student.advisor_id ==
advisor.id), read directly off the existing relationship — Module 1
does not maintain its own assignment list.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.models import Student, Advisor, InterventionPlan
from app.models.sprint4_models import AcademicRiskRecord
from app.services.module1_academic_intelligence import AcademicIntelligenceService, _get_student_or_raise
from app.services.module1_insights_service import AcademicInsightsService

_PRIORITY_BY_RISK = {"critical": "P1", "high": "P2", "medium": "P3", "low": "P4"}


class AdvisorAuthorizationError(PermissionError):
    """Raised when the requesting advisor is not assigned to the student."""


def _assert_advisor_owns_student(db: Session, advisor_id: int, student_id: int) -> Student:
    student = _get_student_or_raise(db, student_id)
    if student.advisor_id != advisor_id:
        raise AdvisorAuthorizationError(
            f"Advisor {advisor_id} is not assigned to student {student_id}"
        )
    return student


class AdvisorSnapshotService:

    @classmethod
    def get_student_snapshot(cls, db: Session, advisor_id: int, student_id: int) -> Dict[str, Any]:
        _assert_advisor_owns_student(db, advisor_id, student_id)

        summary = AcademicIntelligenceService.get_academic_summary(db, student_id)
        risk = AcademicIntelligenceService.get_risk_summary(db, student_id)
        semesters = AcademicIntelligenceService.get_semester_intelligence(db, student_id)
        insights = AcademicInsightsService.generate_insights(db, student_id)

        recent_performance = semesters[-3:] if semesters else []

        active_plans = (
            db.query(InterventionPlan)
            .filter(
                InterventionPlan.student_id == student_id,
                InterventionPlan.advisor_id == advisor_id,
                InterventionPlan.status.in_(["pending", "active"]),
            )
            .all()
        )
        recorded_interventions = [
            {"id": p.id, "title": p.title, "status": str(p.status), "priority": str(p.priority), "deadline": p.deadline}
            for p in active_plans
        ]
        suggested_interventions = [i["recommendation"] for i in insights]

        discussion_topics = [i["reason"] for i in insights] or [
            "No rule-based flags this cycle — general progress check-in."
        ]

        priority = _PRIORITY_BY_RISK.get((risk["current_risk_level"] or "").lower(), "P4")

        meeting_prep = cls._meeting_prep_text(summary, risk, recent_performance, discussion_topics)

        return {
            "student_id": student_id,
            "student_summary": summary,
            "top_academic_risks": risk["risk_factors"],
            "current_standing": summary["academic_standing"],
            "recent_performance": recent_performance,
            "suggested_discussion_topics": discussion_topics,
            "recommended_interventions": {
                "recorded": recorded_interventions,
                "suggested": suggested_interventions,
            },
            "priority_level": priority,
            "meeting_preparation_summary": meeting_prep,
        }

    @classmethod
    def list_students_requiring_attention(cls, db: Session, advisor_id: int) -> List[Dict[str, Any]]:
        """
        One batched query across all advisees instead of N per-student
        lookups (previous naive approach would issue one AcademicRiskRecord
        query per advisee).
        """
        advisor = db.query(Advisor).filter(Advisor.id == advisor_id).first()
        if not advisor:
            raise ValueError(f"Advisor {advisor_id} not found")

        advisee_ids = [s.id for s in advisor.advisees]
        if not advisee_ids:
            return []

        risk_rows = (
            db.query(AcademicRiskRecord)
            .filter(
                AcademicRiskRecord.student_id.in_(advisee_ids),
                AcademicRiskRecord.is_current == True,
            )
            .all()
        )
        risk_by_student = {r.student_id: r for r in risk_rows}

        order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        results = []
        for s in advisor.advisees:
            r = risk_by_student.get(s.id)
            risk_level = (r.risk_level if r else "low") or "low"
            results.append({
                "student_id": s.id,
                "student_number": s.student_number,
                "risk_level": risk_level,
                "priority_level": _PRIORITY_BY_RISK.get(risk_level.lower(), "P4"),
                "academic_standing": s.academic_standing,
                "cgpa": float(s.cgpa) if s.cgpa is not None else None,
            })

        results.sort(key=lambda x: order.get((x["risk_level"] or "low").lower(), 3))
        return results

    @staticmethod
    def _meeting_prep_text(summary, risk, recent_performance, discussion_topics) -> str:
        latest = recent_performance[-1] if recent_performance else None
        lines = [
            f"CGPA {summary['cgpa']:.2f}, standing: {summary['academic_standing']}, "
            f"risk: {risk['current_risk_level']}.",
        ]
        if latest:
            lines.append(
                f"Most recent term GPA: {latest['semester_gpa']:.2f} "
                f"(trend: {latest['trend']})."
            )
        if discussion_topics:
            lines.append("Suggested talking points: " + "; ".join(discussion_topics[:3]))
        return " ".join(lines)
