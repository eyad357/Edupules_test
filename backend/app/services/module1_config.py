"""
Edupules — Person 2 / Module 1 Enterprise: Configurable Weights
=================================================================
Reuses the existing `AcademicRulesConfig` table (the same table Sprint 4's
`RulesConfigService` already uses for GPA/standing/graduation thresholds).
No new table, no new model, no migration.

This class only adds a second set of *key names* (health-score weights,
KPI thresholds) on the same generic key/value rule store, exactly the way
`RulesConfigService.DEFAULT_RULES` already works for Sprint 4's own rules.

Any key not present in the database AND not present in DEFAULT_RULES below
resolves to PENDING_POLICY_CONFIGURATION — Module 1 never invents a
university policy value.
"""

from __future__ import annotations

from typing import Optional
from sqlalchemy.orm import Session

from app.models.sprint4_models import AcademicRulesConfig

PENDING = "PENDING_POLICY_CONFIGURATION"


class Module1RulesConfigService:
    """
    Same lookup precedence as Sprint 4's RulesConfigService:
    program-specific row -> global row -> coded default -> PENDING.
    """

    DEFAULT_RULES = {
        # Health Score weights (must sum to 100 across the *enabled* factors)
        "health_weight_cgpa":             "30",
        "health_weight_standing":         "20",
        "health_weight_risk":             "20",
        "health_weight_academic_conduct": "15",   # repeats/failures ratio
        "health_weight_degree_progress":  "15",
        # Not yet backed by any attendance data source in this deployment —
        # intentionally left unconfigured so callers see PENDING rather than 0.
        # "health_weight_attendance": "0",

        # Health status thresholds (0-100 scale)
        "health_status_healthy_min":  "75",
        "health_status_warning_min":  "50",

        # KPI thresholds used only for labeling, never for GPA/CGPA math
        "kpi_withdrawal_ratio_high_pct": "20",
        "kpi_repeat_ratio_high_pct":     "15",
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
    def get_float(cls, db: Session, key: str, program_id: Optional[int] = None) -> Optional[float]:
        val = cls.get(db, key, program_id)
        if val == PENDING:
            return None
        try:
            return float(val)
        except (TypeError, ValueError):
            return None

    @classmethod
    def seed_defaults(cls, db: Session) -> None:
        """Idempotent — same pattern as RulesConfigService.seed_defaults."""
        for key, value in cls.DEFAULT_RULES.items():
            exists = db.query(AcademicRulesConfig).filter(
                AcademicRulesConfig.program_id.is_(None),
                AcademicRulesConfig.rule_key == key,
            ).first()
            if not exists:
                db.add(AcademicRulesConfig(
                    program_id=None,
                    rule_key=key,
                    rule_value=value,
                    description=f"Module 1 default rule for {key}",
                ))
        db.commit()
