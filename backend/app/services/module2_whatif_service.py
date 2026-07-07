"""
Edupules — Person 2 / Module 2: What-If Simulation Engine
=============================================================
STRICT NO-WRITE GUARANTEE: this service never calls db.add(), db.commit(),
or any Sprint 4 method that persists data. It only ever reads.

Why not just insert a hypothetical StudentCourseAttempt and call the
real engine? That was considered and rejected: several Sprint 4 engine
methods this simulation would need to call (e.g.
DegreeProgressService.compute_progress) unconditionally call db.commit()
internally as part of their normal, correct behavior for real use. Even
inside a SAVEPOINT, relying on transaction-rollback semantics to keep a
fabricated academic record from ever reaching disk is a real risk for
a feature whose entire job is to simulate — a bug here could corrupt a
real transcript. That risk is not worth taking.

Instead, this engine:
  1. Reads the REAL current CGPA totals via GPAEngine.calculate_cgpa
     (read-only, verified — no db.add/commit in that method).
  2. Reads the REAL grade-points mapping for a hypothetical letter grade
     via GradeProcessingService.get_grade_info (the same table-driven
     lookup Sprint 4 itself uses when a grade is actually posted).
  3. Extends the real CGPA formula algebraically with the hypothetical
     course's contribution, using GPAEngine's own rounding helper
     (GPAEngine._round) — the exact same formula Sprint 4 uses
     (CGPA = Σpoints / Σhours), evaluated with one extra term added by
     simple arithmetic. This is mathematically exact under the
     "all_attempts" repeat policy (the deployment default); if a
     program's repeat_policy is "best" or "latest" instead, the result
     is flagged as an approximation (see `assumptions` in the response).
  4. Never touches DegreeProgressService/AcademicRiskService/HealthScore
     internals directly — instead it re-derives directional (not exact
     numeric) impact estimates from data already read via
     AcademicIntelligenceService, clearly labeled as directional
     estimates, not authoritative engine output.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.services.module1_academic_intelligence import AcademicIntelligenceService, _get_student_or_raise
from app.services.module2_config import Module2RulesConfigService
from app.services.sprint4_services import GPAEngine, GradeProcessingService, RulesConfigService

_SUPPORTED_SCENARIOS = {
    "register_course", "fail_course", "repeat_course", "withdraw_course", "credit_load",
}


class WhatIfSimulationService:

    @classmethod
    def simulate(cls, db: Session, student_id: int, scenario: str, **params) -> Dict[str, Any]:
        if scenario not in _SUPPORTED_SCENARIOS:
            raise ValueError(f"Unknown scenario '{scenario}'. Must be one of {sorted(_SUPPORTED_SCENARIOS)}")

        student = _get_student_or_raise(db, student_id)
        program_id = student.program_id

        repeat_policy = RulesConfigService.get(db, "repeat_policy", program_id)
        assumptions = []
        if repeat_policy != "all_attempts":
            assumptions.append(
                f"This program's repeat_policy is '{repeat_policy}', not the default "
                f"'all_attempts' — the algebraic CGPA extrapolation below assumes "
                f"'all_attempts' and may not exactly match a real posted grade under "
                f"this program's actual repeat policy."
            )

        cgpa, total_hours, total_points = GPAEngine.calculate_cgpa(db, student_id, program_id=program_id)

        if scenario in ("register_course", "fail_course", "repeat_course"):
            letter_grade = params.get("hypothetical_grade", "C")
            credit_hours = Decimal(str(params.get("credit_hours", 3)))
            grade_info = GradeProcessingService.get_grade_info(db, letter_grade, program_id)
            if grade_info is None:
                return {"error": f"No GradeScale entry for letter grade '{letter_grade}'", "scenario": scenario}

            new_points = Decimal(str(grade_info.grade_points)) * credit_hours
            new_total_points = total_points + new_points
            new_total_hours = total_hours + credit_hours
            new_cgpa = GPAEngine._round(new_total_points / new_total_hours) if new_total_hours else cgpa

            result = {
                "scenario": scenario, "hypothetical_grade": letter_grade, "credit_hours": float(credit_hours),
                "current_cgpa": float(cgpa), "projected_cgpa": float(new_cgpa),
                "cgpa_delta": float(new_cgpa - cgpa),
            }

        elif scenario == "withdraw_course":
            credit_hours = Decimal(str(params.get("credit_hours", 3)))
            result = {
                "scenario": scenario, "credit_hours": float(credit_hours),
                "current_cgpa": float(cgpa), "projected_cgpa": float(cgpa),
                "cgpa_delta": 0.0,
                "note": "Withdrawn courses are excluded from CGPA (per GradeProcessingService.CGPA_EXCLUDED_GRADES), so CGPA is unaffected; only credit-hour load changes.",
            }

        elif scenario == "credit_load":
            hypothetical_hours = params.get("total_credit_hours", 18)
            max_recommended = Module2RulesConfigService.get_int(db, "module2_max_credits_aggressive", program_id)
            result = {
                "scenario": scenario, "hypothetical_total_credit_hours": hypothetical_hours,
                "exceeds_configured_maximum": (
                    max_recommended is not None and hypothetical_hours > max_recommended
                ),
                "configured_maximum": max_recommended,
            }
        else:
            result = {"scenario": scenario}

        result["assumptions"] = assumptions
        result["directional_impact"] = cls._directional_impact(db, student_id, scenario, result)
        return result

    @staticmethod
    def _directional_impact(db: Session, student_id: int, scenario: str, numeric_result: Dict[str, Any]) -> Dict[str, str]:
        """
        Qualitative (not numeric) estimate of degree-progress/risk/health-score
        direction, derived from the CURRENT real state (read via
        AcademicIntelligenceService — zero writes) plus the scenario type.
        Deliberately NOT a numeric re-simulation of DegreeProgressService /
        AcademicRiskService / AcademicHealthScoreService — those engines are
        stateful and commit internally, so re-running them against
        hypothetical data is out of scope for a no-write simulation (see
        module docstring). This gives direction, not a fabricated number.
        """
        risk = AcademicIntelligenceService.get_risk_summary(db, student_id)
        progress = AcademicIntelligenceService.get_graduation_progress(db, student_id)

        cgpa_delta = numeric_result.get("cgpa_delta", 0.0)

        if scenario in ("register_course",):
            degree_progress = "increases (one more course toward requirements, pending passing grade)"
        elif scenario == "repeat_course":
            degree_progress = "unchanged until passed; removes a graduation blocker once passed"
        elif scenario == "withdraw_course":
            degree_progress = "unchanged (no credit earned); delays the specific requirement it would have satisfied"
        elif scenario == "fail_course":
            degree_progress = "unchanged (no credit earned); likely increases risk level"
        else:
            degree_progress = "depends on which courses fill the additional load"

        if cgpa_delta > 0.02:
            health_score_direction = "likely improves (CGPA factor increases)"
        elif cgpa_delta < -0.02:
            health_score_direction = "likely declines (CGPA factor decreases)"
        else:
            health_score_direction = "little to no change expected from CGPA alone"

        risk_direction = "unchanged"
        if scenario == "fail_course":
            risk_direction = "likely increases"
        elif scenario == "repeat_course" and cgpa_delta > 0:
            risk_direction = "likely decreases if the repeat is passed"

        return {
            "degree_progress_direction": degree_progress,
            "health_score_direction": health_score_direction,
            "risk_direction": risk_direction,
            "current_risk_level_for_reference": risk["current_risk_level"],
            "current_degree_progress_pct_for_reference": progress["degree_progress_pct"],
        }
