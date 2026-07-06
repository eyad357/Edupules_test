"""
Edupules — Person 2 / Module 1 Enterprise: Academic KPI Layer
================================================================
PURE ANALYTICS. No GPA/CGPA/credit math is computed here — every ratio
in this file is derived from the outputs of AcademicIntelligenceService,
which itself only reads Sprint 4 engine results.

If GPAEngine's numbers change, these KPIs move with them automatically,
because they are computed from the same composed dictionaries the
Module 1 base endpoints already return — never from a second pass over
raw StudentCourseAttempt rows with independently-invented logic.
"""

from __future__ import annotations

import statistics
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.services.module1_academic_intelligence import AcademicIntelligenceService
from app.services.module1_config import Module1RulesConfigService, PENDING


def _pct(numerator: float, denominator: float) -> Optional[float]:
    if not denominator:
        return None
    return round((numerator / denominator) * 100, 2)


class AcademicKPIService:
    """Advanced academic KPIs — composition only, over Module 1's own outputs."""

    @classmethod
    def compute_kpis(cls, db: Session, student_id: int, program_id: Optional[int] = None) -> Dict[str, Any]:
        credit = AcademicIntelligenceService.get_credit_analysis(db, student_id)
        course = AcademicIntelligenceService.get_course_analysis(db, student_id)
        stats = AcademicIntelligenceService.get_academic_statistics(db, student_id)
        semesters = AcademicIntelligenceService.get_semester_intelligence(db, student_id)

        total_attempts = stats["total_attempts"] or 0
        repeated_attempts = len(course["repeated_courses"])
        withdrawn_count = len(course["withdrawn_courses"])

        completion_rate = _pct(credit["earned_credit_hours"], credit["required_credit_hours"])
        credit_efficiency = _pct(credit["earned_credit_hours"], credit["attempted_credit_hours"])
        success_rate = round(stats["pass_rate"] * 100, 2) if stats["pass_rate"] is not None else None
        failure_rate = round(stats["failure_rate"] * 100, 2) if stats["failure_rate"] is not None else None
        repeat_ratio = _pct(repeated_attempts, total_attempts)
        withdrawal_ratio = _pct(withdrawn_count, total_attempts)

        earned_hours_per_term = [s["earned_hours"] or 0 for s in semesters]
        registered_hours_per_term = [s["registered_hours"] or 0 for s in semesters]
        semester_productivity = (
            round(sum(earned_hours_per_term) / len(earned_hours_per_term), 2)
            if earned_hours_per_term else None
        )
        avg_credits_per_semester = (
            round(sum(registered_hours_per_term) / len(registered_hours_per_term), 2)
            if registered_hours_per_term else None
        )

        gpas = [s["semester_gpa"] for s in semesters if s["semester_gpa"] is not None]
        academic_momentum = cls._momentum(gpas)
        performance_stability = cls._stability(gpas)

        withdrawal_high_threshold = Module1RulesConfigService.get_float(
            db, "kpi_withdrawal_ratio_high_pct", program_id
        )
        repeat_high_threshold = Module1RulesConfigService.get_float(
            db, "kpi_repeat_ratio_high_pct", program_id
        )

        return {
            "completion_rate_pct": completion_rate,
            "credit_efficiency_pct": credit_efficiency,
            "success_rate_pct": success_rate,
            "failure_rate_pct": failure_rate,
            "repeat_ratio_pct": repeat_ratio,
            "withdrawal_ratio_pct": withdrawal_ratio,
            "semester_productivity_avg_earned_hours": semester_productivity,
            "average_credits_per_semester": avg_credits_per_semester,
            "academic_momentum": academic_momentum,
            "performance_stability": performance_stability,
            "flags": {
                "high_withdrawal_ratio": (
                    withdrawal_ratio is not None and withdrawal_high_threshold is not None
                    and withdrawal_ratio >= withdrawal_high_threshold
                ),
                "high_repeat_ratio": (
                    repeat_ratio is not None and repeat_high_threshold is not None
                    and repeat_ratio >= repeat_high_threshold
                ),
            },
        }

    # ── helpers ──────────────────────────────────────────────────────────
    @staticmethod
    def _momentum(gpas: List[float]) -> str:
        """Direction of the last up-to-3 semester GPAs. Descriptive label only."""
        if len(gpas) < 2:
            return "insufficient_data"
        recent = gpas[-3:]
        deltas = [recent[i + 1] - recent[i] for i in range(len(recent) - 1)]
        avg_delta = sum(deltas) / len(deltas)
        if avg_delta > 0.05:
            return "accelerating"
        if avg_delta < -0.05:
            return "decelerating"
        return "steady"

    @staticmethod
    def _stability(gpas: List[float]) -> Optional[str]:
        """Lower semester-to-semester variance => more stable. Descriptive label only."""
        if len(gpas) < 2:
            return "insufficient_data"
        stdev = statistics.pstdev(gpas)
        if stdev < 0.15:
            return "very_stable"
        if stdev < 0.35:
            return "stable"
        if stdev < 0.6:
            return "variable"
        return "highly_variable"
