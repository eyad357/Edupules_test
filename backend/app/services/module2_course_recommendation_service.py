"""
Edupules — Person 2 / Module 2: Course Recommendation Engine
===============================================================
PURE COMPOSITION over:
  - CourseDependencyService   (this module — prerequisite graph)
  - AcademicIntelligenceService (Module 1 — course/credit/graduation/risk state)
  - Module2RulesConfigService (policy thresholds, PENDING when unconfigured)

No GPA/CGPA/degree-progress/risk value is computed here — every number
used to score a recommendation is read from an existing engine's output.
"Recommendation Score" and "Confidence Score" are new to Module 2, but
are explicitly *ranking heuristics over existing data*, not academic
policy values — they never claim to be a university-defined number the
way CGPA or standing thresholds are.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.models import Student, Course
from app.services.module1_academic_intelligence import AcademicIntelligenceService, _get_student_or_raise
from app.services.module2_dependency_service import CourseDependencyService
from app.services.module2_config import Module2RulesConfigService, PENDING

_PRIORITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}


def _recommendation(
    *, course, rec_type, priority, score, confidence, reason, evidence,
    expected_benefits, possible_risks, difficulty, prerequisite_status,
    dependency_analysis, graduation_impact, gpa_impact, cgpa_impact,
    credit_hour_impact, semester_load_impact,
) -> Dict[str, Any]:
    return {
        "course_id": course.id, "course_code": course.code, "course_name": course.name,
        "credits": course.credits, "category": course.category,
        "recommendation_type": rec_type,
        "priority": priority,
        "recommendation_score": score,
        "confidence_score": confidence,
        "reason": reason,
        "evidence": evidence,
        "expected_benefits": expected_benefits,
        "possible_risks": possible_risks,
        "estimated_difficulty": difficulty,
        "prerequisite_status": prerequisite_status,
        "dependency_analysis": dependency_analysis,
        "graduation_impact": graduation_impact,
        "expected_gpa_impact": gpa_impact,
        "expected_cgpa_impact": cgpa_impact,
        "credit_hour_impact": credit_hour_impact,
        "semester_load_impact": semester_load_impact,
    }


class CourseRecommendationService:

    @classmethod
    def get_recommendations(cls, db: Session, student_id: int) -> Dict[str, Any]:
        student = _get_student_or_raise(db, student_id)
        program_id = student.program_id

        dep = CourseDependencyService.get_dependency_analysis(db, student_id)
        course_analysis = AcademicIntelligenceService.get_course_analysis(db, student_id)
        progress = AcademicIntelligenceService.get_graduation_progress(db, student_id)
        risk = AcademicIntelligenceService.get_risk_summary(db, student_id)

        unlocked_ids = {u["course_id"] for u in dep["unlocked_courses"]}
        unlocks_by_course = {b["course_id"]: b["unlocks_count"] for b in dep["graduation_bottlenecks"]}

        courses_by_id = {
            c.id: c for c in db.query(Course).filter(Course.id.in_(unlocked_ids)).all()
        } if unlocked_ids else {}

        recommendations: List[Dict[str, Any]] = []

        # 1. Repeat-first recommendations: failed courses not yet passed
        failed_codes = {c["course_code"] for c in course_analysis["failed_courses"] if c["course_code"]}
        max_attempts_critical = Module2RulesConfigService.get_int(db, "module2_max_attempts_before_critical", program_id)
        for fc in course_analysis["failed_courses"]:
            course = courses_by_id.get(fc.get("course_id")) or db.query(Course).filter(
                Course.code == fc["course_code"]
            ).first() if fc.get("course_code") else None
            if not course:
                continue
            attempt_no = fc.get("attempt_number", 1)
            is_critical = (max_attempts_critical is not None and attempt_no >= max_attempts_critical)
            recommendations.append(_recommendation(
                course=course, rec_type="retake_recommendation",
                priority="critical" if is_critical else "high",
                score=90 if is_critical else 75, confidence=85,
                reason=f"{course.code} was previously failed and is required for graduation progress.",
                evidence={"previous_result": "failed", "attempt_number": attempt_no},
                expected_benefits=["Removes a graduation blocker", "Improves CGPA if repeat policy counts best/latest attempt"],
                possible_risks=["Another failed attempt would further delay graduation"] if is_critical else [],
                difficulty="unknown — PENDING_POLICY_CONFIGURATION (no course difficulty rating configured)",
                prerequisite_status=CourseDependencyService.check_eligibility(db, student_id, course.id),
                dependency_analysis={"unlocks_count": unlocks_by_course.get(course.id, 0)},
                graduation_impact="removes_blocker",
                gpa_impact="positive_if_passed", cgpa_impact="positive_if_passed",
                credit_hour_impact=course.credits, semester_load_impact="counts_toward_load",
            ))

        # 2. Required graduation (core) courses that are unlocked now
        for u in dep["unlocked_courses"]:
            if u["category"] != "core":
                continue
            course = courses_by_id.get(u["course_id"])
            if not course:
                continue
            unlocks = unlocks_by_course.get(course.id, 0)
            score = min(100, 60 + unlocks * 5)
            recommendations.append(_recommendation(
                course=course, rec_type="graduation_optimization",
                priority="high" if unlocks >= 2 else "medium",
                score=score, confidence=80,
                reason=f"{course.code} is a required core course with prerequisites satisfied.",
                evidence={"category": "core", "unlocks_count": unlocks},
                expected_benefits=["Direct progress toward core requirement completion"] + (
                    [f"Unlocks {unlocks} additional future course(s)"] if unlocks else []
                ),
                possible_risks=[],
                difficulty="unknown — PENDING_POLICY_CONFIGURATION",
                prerequisite_status={"is_eligible": True},
                dependency_analysis={"unlocks_count": unlocks},
                graduation_impact="reduces_remaining_core_requirement",
                gpa_impact="unknown", cgpa_impact="unknown",
                credit_hour_impact=course.credits, semester_load_impact="counts_toward_load",
            ))

        # 3. Prerequisite-unlock recommendations: highest-unlock-count electives/others
        for u in dep["unlocked_courses"]:
            course = courses_by_id.get(u["course_id"])
            if not course or course.category == "core":
                continue
            unlocks = unlocks_by_course.get(course.id, 0)
            if unlocks == 0:
                continue
            recommendations.append(_recommendation(
                course=course, rec_type="prerequisite_unlock",
                priority="medium" if unlocks >= 3 else "low",
                score=min(100, 50 + unlocks * 8), confidence=70,
                reason=f"Taking {course.code} unlocks {unlocks} future course(s).",
                evidence={"unlocks_count": unlocks},
                expected_benefits=[f"Opens {unlocks} additional course(s) for future semesters"],
                possible_risks=["Lower priority than core requirements if credit load is limited"],
                difficulty="unknown — PENDING_POLICY_CONFIGURATION",
                prerequisite_status={"is_eligible": True},
                dependency_analysis={"unlocks_count": unlocks},
                graduation_impact="unlocks_future_courses",
                gpa_impact="unknown", cgpa_impact="unknown",
                credit_hour_impact=course.credits, semester_load_impact="counts_toward_load",
            ))

        # 4. Elective recommendations for remaining elective slots
        elective_cat = (progress.get("category_breakdown") or {}).get("elective", {})
        if isinstance(elective_cat, dict) and elective_cat.get("remaining", 0) > 0:
            for u in dep["unlocked_courses"]:
                course = courses_by_id.get(u["course_id"])
                if not course or "elective" not in (course.category or ""):
                    continue
                recommendations.append(_recommendation(
                    course=course, rec_type="elective_recommendation",
                    priority="low", score=45, confidence=60,
                    reason=f"{course.code} is an eligible elective and elective credit is still remaining.",
                    evidence={"electives_remaining_credits": elective_cat.get("remaining")},
                    expected_benefits=["Progresses elective requirement"],
                    possible_risks=[],
                    difficulty="unknown — PENDING_POLICY_CONFIGURATION",
                    prerequisite_status={"is_eligible": True},
                    dependency_analysis={"unlocks_count": unlocks_by_course.get(course.id, 0)},
                    graduation_impact="reduces_remaining_elective_requirement",
                    gpa_impact="unknown", cgpa_impact="unknown",
                    credit_hour_impact=course.credits, semester_load_impact="counts_toward_load",
                ))

        # 5. Risk reduction recommendation (non-course, but explains WHY load should be reduced)
        risk_advisory = None
        if (risk.get("current_risk_level") or "").lower() in ("high", "critical"):
            risk_advisory = {
                "recommendation_type": "risk_reduction",
                "priority": "critical" if risk["current_risk_level"].lower() == "critical" else "high",
                "recommendation_score": 80, "confidence_score": 75,
                "reason": "Current academic risk level suggests a reduced course load this term.",
                "evidence": {"current_risk_level": risk["current_risk_level"], "risk_factors": risk["risk_factors"]},
                "expected_benefits": ["Reduces overload-driven risk of further failures"],
                "possible_risks": ["May slightly extend time-to-graduation if load is reduced"],
                "recommendation": "Prefer the conservative semester plan this term.",
            }

        # Postponed courses = blocked courses (prereqs not yet met)
        postponed = [
            {
                "course_id": b["course_id"], "course_code": b["course_code"], "course_name": b["course_name"],
                "reason": "Prerequisite(s) not yet satisfied.",
                "missing_prerequisites": b["missing_prerequisites"],
            }
            for b in dep["blocked_courses"]
        ]

        recommendations.sort(key=lambda r: (_PRIORITY_ORDER.get(r["priority"], 9), -r["recommendation_score"]))

        return {
            "student_id": student_id,
            "recommendations": recommendations,
            "postponed_courses": postponed,
            "risk_advisory": risk_advisory,
            "graduation_bottlenecks": dep["graduation_bottlenecks"],
            "critical_path": dep["critical_path"],
        }
