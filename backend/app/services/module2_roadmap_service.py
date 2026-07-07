"""
Edupules — Person 2 / Module 2: Academic Roadmap Engine
==========================================================
Projects a student's remaining path to graduation using the existing
DegreeProgressService output (via AcademicIntelligenceService) plus a
configurable pace assumption (credits/semester) from
Module2RulesConfigService. Three variants — fast-track, balanced,
low-risk — differ only in the assumed course load per semester, not in
any recomputed degree-progress or GPA logic.

This is a projection, not a guarantee: it is explicitly labeled as an
estimate based on current remaining-credit totals, and every number is
traceable to the existing DegreeProgressService snapshot it started from.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.services.module1_academic_intelligence import AcademicIntelligenceService, _get_student_or_raise
from app.services.module2_config import Module2RulesConfigService

_ROADMAP_VARIANTS = {
    "fast_track": "module2_max_credits_aggressive",
    "balanced":   "module2_default_pace_credits_per_semester",
    "low_risk":   "module2_max_credits_conservative",
}


class AcademicRoadmapService:

    @classmethod
    def _semesters_needed(cls, remaining_credits: int, credits_per_semester: int) -> int:
        if credits_per_semester <= 0:
            return -1
        return math.ceil(remaining_credits / credits_per_semester)

    @classmethod
    def get_roadmap(cls, db: Session, student_id: int, variant: str = "balanced") -> Dict[str, Any]:
        if variant not in _ROADMAP_VARIANTS:
            raise ValueError(f"Unknown roadmap variant '{variant}'. Must be one of {list(_ROADMAP_VARIANTS)}")

        student = _get_student_or_raise(db, student_id)
        progress = AcademicIntelligenceService.get_graduation_progress(db, student_id)
        remaining = progress["credits_remaining"]

        key = _ROADMAP_VARIANTS[variant]
        pace = Module2RulesConfigService.get_int(db, key, student.program_id)
        if pace is None:
            pace = Module2RulesConfigService.get_int(db, "module2_default_pace_credits_per_semester", student.program_id)

        semesters_needed = cls._semesters_needed(remaining, pace) if pace else None

        milestones: List[Dict[str, Any]] = []
        cumulative = 0
        if pace and semesters_needed and semesters_needed > 0:
            for i in range(1, semesters_needed + 1):
                planned = min(pace, max(0, remaining - cumulative))
                cumulative = min(remaining, cumulative + pace)
                total_program = progress["credits_completed"] + remaining
                pct = round(100 * (progress["credits_completed"] + cumulative) / total_program, 2) if total_program else 0
                milestones.append({
                    "semester_number": i,
                    "planned_credits": planned,
                    "cumulative_credits_remaining_after": max(0, remaining - cumulative),
                    "projected_completion_pct": pct,
                })

        return {
            "student_id": student_id,
            "variant": variant,
            "credits_remaining": remaining,
            "assumed_credits_per_semester": pace,
            "estimated_semesters_to_graduation": semesters_needed,
            "milestones": milestones,
            "critical_checkpoints": [m for m in milestones if m["projected_completion_pct"] >= 90],
            "graduation_eligibility_status": progress["graduation_eligibility_status"],
            "note": (
                "Projection based on the existing DegreeProgressService's current "
                "remaining-credit total and a configurable pace assumption — not a "
                "guarantee, and does not account for course offering availability "
                "or prerequisite sequencing (see the dependency-analysis endpoint "
                "for that)."
            ),
        }

    @classmethod
    def get_all_variants(cls, db: Session, student_id: int) -> Dict[str, Any]:
        return {v: cls.get_roadmap(db, student_id, v) for v in _ROADMAP_VARIANTS}
