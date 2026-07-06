"""
Edupules — Person 2 / Module 1 Enterprise: Smart Academic Insights
=====================================================================
Rule-based, explainable insight generation. NOT a machine-learning
model — every insight is a deterministic rule over data already
computed by Module 1 / Sprint 4 engines, so every insight can point to
exactly which table/engine produced the evidence behind it.

Each insight always includes: reason, evidence, severity, recommendation,
confidence, source. Nothing is fabricated — if there isn't enough data
to support a rule firing, the rule simply does not fire.
"""

from __future__ import annotations

from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.services.module1_academic_intelligence import AcademicIntelligenceService


def _insight(reason, evidence, severity, recommendation, confidence, source) -> Dict[str, Any]:
    return {
        "reason": reason,
        "evidence": evidence,
        "severity": severity,       # info | low | medium | high | critical
        "recommendation": recommendation,
        "confidence": confidence,   # low | medium | high
        "source": source,
    }


class AcademicInsightsService:

    @classmethod
    def generate_insights(cls, db: Session, student_id: int) -> List[Dict[str, Any]]:
        insights: List[Dict[str, Any]] = []

        performance = AcademicIntelligenceService.get_academic_performance(db, student_id)
        course = AcademicIntelligenceService.get_course_analysis(db, student_id)
        semesters = AcademicIntelligenceService.get_semester_intelligence(db, student_id)
        progress = AcademicIntelligenceService.get_graduation_progress(db, student_id)
        risk = AcademicIntelligenceService.get_risk_summary(db, student_id)

        insights += cls._repeated_failure_insight(course, semesters)
        insights += cls._graduation_delay_insight(progress)
        insights += cls._risk_escalation_insight(risk)
        insights += cls._improvement_insight(semesters)
        insights += cls._withdrawal_insight(course)

        return insights

    # ── individual rules ─────────────────────────────────────────────────
    @staticmethod
    def _repeated_failure_insight(course: Dict[str, Any], semesters: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        failed = course["failed_courses"]
        repeated = course["repeated_courses"]
        if not failed or len(repeated) < 2:
            return []

        codes = sorted({c["course_code"] for c in failed if c["course_code"]})
        declining = any(s["trend"] == "declining" for s in semesters[-2:]) if len(semesters) >= 2 else False
        if not declining:
            return []

        course_list = ", ".join(codes) if codes else "one or more courses"
        return [_insight(
            reason=f"CGPA impact detected from repeated failures in {course_list}.",
            evidence={
                "failed_course_codes": codes,
                "repeated_attempt_count": len(repeated),
                "recent_semester_trend": [s["trend"] for s in semesters[-2:]],
            },
            severity="high" if len(repeated) >= 4 else "medium",
            recommendation="Recommend academic advising session focused on the repeated course(s); "
                            "consider tutoring, prerequisite review, or a reduced course load next term.",
            confidence="high" if len(semesters) >= 3 else "medium",
            source="StudentCourseAttempt (course-analysis), StudentTermGPA (semester-analysis)",
        )]

    @staticmethod
    def _graduation_delay_insight(progress: Dict[str, Any]) -> List[Dict[str, Any]]:
        missing = progress.get("missing_requirements") or []
        prereq_related = [m for m in missing if isinstance(m, str) and (
            "prerequisite" in m.lower() or "requirement" in m.lower()
        )]
        if progress["graduation_eligibility_status"] == "eligible" or not prereq_related:
            return []

        return [_insight(
            reason="Graduation timeline is affected by outstanding degree requirements.",
            evidence={"missing_requirements": prereq_related},
            severity="medium",
            recommendation="Schedule a degree-audit review with the registrar/advisor to plan the "
                            "remaining requirement(s) into an upcoming term.",
            confidence="high",
            source="GraduationEligibilityService (graduation-progress)",
        )]

    @staticmethod
    def _risk_escalation_insight(risk: Dict[str, Any]) -> List[Dict[str, Any]]:
        history = risk.get("historical_risk") or []
        if len(history) < 3:
            return []
        last_three = history[-3:]
        order = {"low": 0, "medium": 1, "high": 2, "critical": 3}
        scores = [order.get((h.get("risk_level") or "").lower(), 0) for h in last_three]
        consecutively_worsening = scores[0] < scores[1] < scores[2]
        if not consecutively_worsening:
            return []

        return [_insight(
            reason="Risk level increased over three consecutive assessments.",
            evidence={"risk_level_sequence": [h.get("risk_level") for h in last_three]},
            severity="high" if scores[-1] >= order["high"] else "medium",
            recommendation="Escalate to advisor for a proactive check-in before the next assessment cycle.",
            confidence="high",
            source="AcademicRiskService (risk-summary historical_risk)",
        )]

    @staticmethod
    def _improvement_insight(semesters: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        if len(semesters) < 2:
            return []
        recent = semesters[-2:]
        if all(s["trend"] == "improving" for s in recent):
            return [_insight(
                reason="Student shows a consistent improvement trend over the last two terms.",
                evidence={"recent_semester_gpas": [s["semester_gpa"] for s in recent]},
                severity="info",
                recommendation="Positive reinforcement recommended; consider for honors/dean's-list "
                                "review per existing HonorsService thresholds.",
                confidence="medium" if len(semesters) < 4 else "high",
                source="StudentTermGPA (semester-analysis)",
            )]
        return []

    @staticmethod
    def _withdrawal_insight(course: Dict[str, Any]) -> List[Dict[str, Any]]:
        withdrawn = course["withdrawn_courses"]
        if len(withdrawn) < 2:
            return []
        return [_insight(
            reason="Multiple course withdrawals detected in the student's academic history.",
            evidence={"withdrawn_course_codes": [c["course_code"] for c in withdrawn if c["course_code"]]},
            severity="medium",
            recommendation="Discuss course-load planning and time-management support with the student's advisor.",
            confidence="medium",
            source="StudentCourseAttempt (course-analysis)",
        )]
