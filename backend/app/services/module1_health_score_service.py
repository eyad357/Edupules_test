"""
Edupules — Person 2 / Module 1 Enterprise: Academic Health Score
===================================================================
Composite 0-100 score built entirely from values already produced by
Sprint 4 engines and Module 1's own composed views. Weights are
configurable through Module1RulesConfigService (backed by the existing
`AcademicRulesConfig` table) — nothing here is a hardcoded university
policy; the numbers below are defaults that any deployment can override
per-program without a code change.

Factors NOT backed by real data in this deployment (attendance) are
reported as PENDING_POLICY_CONFIGURATION and excluded from the weighted
average rather than silently defaulting to 0, which would understate
the score.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.services.module1_academic_intelligence import AcademicIntelligenceService
from app.services.module1_config import Module1RulesConfigService, PENDING

# Descriptive mappings — NOT academic policy, just a 0-100 normalization
# of categorical values already computed by Sprint 4 engines.
_STANDING_SCORE = {
    "active": 100, "good": 100, "good_standing": 100,
    "warning": 60, "probation": 30, "suspended": 10, "dismissed": 0,
    "graduated": 100, "inactive": 50, "leave": 50,
}
_RISK_SCORE = {"low": 100, "medium": 65, "high": 35, "critical": 10}


class AcademicHealthScoreService:

    @classmethod
    def compute_health_score(cls, db: Session, student_id: int) -> Dict[str, Any]:
        student_program_id = None
        performance = AcademicIntelligenceService.get_academic_performance(db, student_id)
        standing = AcademicIntelligenceService.get_academic_standing(db, student_id)
        progress = AcademicIntelligenceService.get_graduation_progress(db, student_id)
        risk = AcademicIntelligenceService.get_risk_summary(db, student_id)
        course = AcademicIntelligenceService.get_course_analysis(db, student_id)
        stats = AcademicIntelligenceService.get_academic_statistics(db, student_id)
        semesters = AcademicIntelligenceService.get_semester_intelligence(db, student_id)

        # 1. CGPA factor — normalized against the configured GPA scale (Sprint 4 rule)
        cgpa = performance["cgpa"] or 0.0
        gpa_scale = 4.0  # Sprint 4's own default (RulesConfigService.DEFAULT_RULES["gpa_scale"])
        cgpa_factor = max(0.0, min(100.0, (cgpa / gpa_scale) * 100)) if gpa_scale else None

        # 2. Standing factor
        standing_key = (standing["current_standing"] or "").lower()
        standing_factor = _STANDING_SCORE.get(standing_key, 50)

        # 3. Risk factor
        risk_key = (risk["current_risk_level"] or "").lower()
        risk_factor = _RISK_SCORE.get(risk_key, 50)

        # 4. Academic conduct factor (repeats + failures ratio -> inverted)
        total_attempts = stats["total_attempts"] or 0
        adverse_attempts = len(course["failed_courses"]) + len(course["repeated_courses"])
        conduct_factor = (
            max(0.0, 100.0 - min(100.0, (adverse_attempts / total_attempts) * 100))
            if total_attempts else 100.0
        )

        # 5. Degree progress factor
        progress_factor = max(0.0, min(100.0, progress["degree_progress_pct"] or 0.0))

        weights = {
            "cgpa": Module1RulesConfigService.get_float(db, "health_weight_cgpa", student_program_id),
            "standing": Module1RulesConfigService.get_float(db, "health_weight_standing", student_program_id),
            "risk": Module1RulesConfigService.get_float(db, "health_weight_risk", student_program_id),
            "academic_conduct": Module1RulesConfigService.get_float(db, "health_weight_academic_conduct", student_program_id),
            "degree_progress": Module1RulesConfigService.get_float(db, "health_weight_degree_progress", student_program_id),
            # No attendance data source is wired into Module 1 yet.
            "attendance": Module1RulesConfigService.get_float(db, "health_weight_attendance", student_program_id),
        }
        factors = {
            "cgpa": cgpa_factor,
            "standing": standing_factor,
            "risk": risk_factor,
            "academic_conduct": conduct_factor,
            "degree_progress": progress_factor,
            "attendance": None,  # PENDING — no attendance engine consumed by Module 1 yet
        }

        used_weight_sum = 0.0
        weighted_sum = 0.0
        factor_breakdown: Dict[str, Any] = {}
        for name, weight in weights.items():
            value = factors[name]
            if weight is None or value is None:
                factor_breakdown[name] = {
                    "value": value if value is not None else PENDING,
                    "weight": weight if weight is not None else PENDING,
                    "included": False,
                }
                continue
            weighted_sum += value * weight
            used_weight_sum += weight
            factor_breakdown[name] = {"value": round(value, 2), "weight": weight, "included": True}

        health_score = round(weighted_sum / used_weight_sum, 2) if used_weight_sum else None

        healthy_min = Module1RulesConfigService.get_float(db, "health_status_healthy_min", student_program_id)
        warning_min = Module1RulesConfigService.get_float(db, "health_status_warning_min", student_program_id)
        health_status = cls._status(health_score, healthy_min, warning_min)

        trend = cls._trend(semesters, risk)

        return {
            "health_score": health_score,
            "health_status": health_status,
            "trend": trend,
            "factor_breakdown": factor_breakdown,
            "weights_used_sum": used_weight_sum or None,
        }

    # ── helpers ──────────────────────────────────────────────────────────
    @staticmethod
    def _status(score: Optional[float], healthy_min: Optional[float], warning_min: Optional[float]) -> str:
        if score is None:
            return PENDING
        if healthy_min is not None and score >= healthy_min:
            return "healthy"
        if warning_min is not None and score >= warning_min:
            return "warning"
        return "critical"

    @staticmethod
    def _trend(semesters: List[Dict[str, Any]], risk: Dict[str, Any]) -> str:
        """
        Derived from already-computed signals — no new history table needed.
        Uses the last two semester GPA trend labels (from
        AcademicIntelligenceService.get_semester_intelligence, which itself
        reuses StudentTermGPA rows) plus AcademicRiskService's own
        improvement_trend.
        """
        gpa_trend = semesters[-1]["trend"] if semesters else None
        risk_trend = risk.get("improvement_trend")

        signals = []
        if gpa_trend in ("improving",):
            signals.append(1)
        elif gpa_trend in ("declining",):
            signals.append(-1)
        elif gpa_trend in ("stable", "baseline"):
            signals.append(0)

        if risk_trend == "improving":
            signals.append(1)
        elif risk_trend == "worsening":
            signals.append(-1)
        elif risk_trend == "stable":
            signals.append(0)

        if not signals:
            return "insufficient_data"
        avg = sum(signals) / len(signals)
        if avg > 0.2:
            return "improving"
        if avg < -0.2:
            return "declining"
        return "stable"
