"""
Edupules — Person 2 / Module 2: Recommendation Engine — Configurable Policy
==============================================================================
Same reuse pattern as Module 1's Module1RulesConfigService: reads/writes the
existing `AcademicRulesConfig` table (the same table Sprint 4's own
RulesConfigService uses), under a Module-2-specific key namespace
(`module2_*`). No new table, no new model, no migration.

Any key not present in the database AND not present in DEFAULT_RULES
resolves to PENDING_POLICY_CONFIGURATION — Module 2 never invents a
university policy (credit-hour caps, pace assumptions, etc.).
"""

from __future__ import annotations

from typing import Optional
from sqlalchemy.orm import Session

from app.models.sprint4_models import AcademicRulesConfig

PENDING = "PENDING_POLICY_CONFIGURATION"


class Module2RulesConfigService:

    DEFAULT_RULES = {
        # Credit-hour caps per semester-load strategy (used by SemesterPlanningService)
        "module2_max_credits_aggressive":    "21",
        "module2_max_credits_balanced":      "16",
        "module2_max_credits_conservative":  "12",
        "module2_min_credits_full_time":     "12",
        "module2_max_credits_summer":        "9",

        # Roadmap pacing assumption (credits/semester), used only as a
        # fallback when a student has no personal semester-load history yet
        "module2_default_pace_credits_per_semester": "15",

        # Recommendation scoring thresholds (labeling only, not GPA math)
        "module2_score_threshold_high":   "75",
        "module2_score_threshold_medium": "50",

        # Retake policy: how many attempts before a repeat is "critical"
        "module2_max_attempts_before_critical": "2",
    }

    @classmethod
    def get(cls, db: Session, key: str, program_id: Optional[int] = None) -> str:
        if program_id:
            row = db.query(AcademicRulesConfig).filter(
                AcademicRulesConfig.program_id == program_id,
                AcademicRulesConfig.rule_key == key,
            ).first()
            if row:
                return row.rule_value

        row = db.query(AcademicRulesConfig).filter(
            AcademicRulesConfig.program_id.is_(None),
            AcademicRulesConfig.rule_key == key,
        ).first()
        if row:
            return row.rule_value

        return cls.DEFAULT_RULES.get(key, PENDING)

    @classmethod
    def get_int(cls, db: Session, key: str, program_id: Optional[int] = None) -> Optional[int]:
        val = cls.get(db, key, program_id)
        if val == PENDING:
            return None
        try:
            return int(float(val))
        except (TypeError, ValueError):
            return None

    @classmethod
    def get_float(cls, db: Session, key: str, program_id: Optional[int] = None) -> Optional[float]:
        val = cls.get(db, key, program_id)
        if val == PENDING:
            return None
        try:
            return float(val)
        except (TypeError, ValueError):
            return None
