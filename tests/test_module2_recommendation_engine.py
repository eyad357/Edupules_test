"""
Edupules — Person 2 / Module 2: Recommendation Engine — Unit Tests
=====================================================================
Mock-based unit tests, same style as Module 1's test suites.

Run with:
    cd backend
    pytest ../tests/test_module2_recommendation_engine.py -v
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch
from decimal import Decimal

import pytest


def make_query_router(mapping):
    def _query(model, *a, **kw):
        rows = mapping.get(model, [])
        q = MagicMock()
        q.filter.return_value = q
        q.order_by.return_value = q
        q.limit.return_value = q
        q.offset.return_value = q
        q.options.return_value = q
        q.join.return_value = q
        q.all.return_value = list(rows)
        q.first.return_value = rows[0] if rows else None
        return q
    return _query


def _course(id, code, category="core", credits=3):
    c = MagicMock()
    c.id = id
    c.code = code
    c.name = f"Course {code}"
    c.category = category
    c.credits = credits
    c.is_active = True
    return c


# ─────────────────────────────────────────────────────────────────────────────
# DEPENDENCY SERVICE
# ─────────────────────────────────────────────────────────────────────────────

class TestCourseDependencyService:
    def test_check_eligibility_and_or_logic(self):
        from app.services.module2_dependency_service import CourseDependencyService

        p1 = MagicMock(prerequisite_id=1, prereq_type="hard", logic_group=1, logic_type="AND")
        p2 = MagicMock(prerequisite_id=2, prereq_type="hard", logic_group=1, logic_type="AND")

        db = MagicMock()
        db.query.return_value.filter.return_value.all.return_value = [p1, p2]

        # Only course 1 passed -> AND group fails
        result = CourseDependencyService.check_eligibility(db, student_id=1, course_id=99, passed_ids={1})
        assert result["is_eligible"] is False
        assert {m["course_id"] for m in result["missing"]} == {2}

        # Both passed -> eligible
        result2 = CourseDependencyService.check_eligibility(db, student_id=1, course_id=99, passed_ids={1, 2})
        assert result2["is_eligible"] is True

    def test_or_logic_group(self):
        from app.services.module2_dependency_service import CourseDependencyService

        p1 = MagicMock(prerequisite_id=1, prereq_type="hard", logic_group=1, logic_type="OR")
        p2 = MagicMock(prerequisite_id=2, prereq_type="hard", logic_group=1, logic_type="OR")

        db = MagicMock()
        db.query.return_value.filter.return_value.all.return_value = [p1, p2]

        result = CourseDependencyService.check_eligibility(db, student_id=1, course_id=99, passed_ids={2})
        assert result["is_eligible"] is True  # OR group: only one needed

    def test_critical_path_finds_longest_chain(self):
        from app.services.module2_dependency_service import CourseDependencyService

        c1, c2, c3 = _course(1, "A"), _course(2, "B"), _course(3, "C")
        postreq_map = {
            1: [MagicMock(postreq_id=2)],
            2: [MagicMock(postreq_id=3)],
        }
        path = CourseDependencyService._critical_path([c1, c2, c3], postreq_map, [1, 2, 3])
        assert [p["course_id"] for p in path] == [1, 2, 3]


# ─────────────────────────────────────────────────────────────────────────────
# COURSE RECOMMENDATION SERVICE
# ─────────────────────────────────────────────────────────────────────────────

class TestCourseRecommendationService:
    def test_recommends_failed_course_as_retake(self):
        from app.services.module2_course_recommendation_service import CourseRecommendationService

        student = MagicMock(id=1, program_id=1)
        dep_result = {
            "unlocked_courses": [], "blocked_courses": [],
            "graduation_bottlenecks": [], "critical_path": [],
        }
        course_analysis = {
            "failed_courses": [{"course_id": 5, "course_code": "MATH201", "attempt_number": 1}],
        }
        progress = {"category_breakdown": {}, "missing_requirements": []}
        risk = {"current_risk_level": "low", "risk_factors": []}

        db = MagicMock()
        db.query.return_value.filter.return_value.all.return_value = []
        db.query.return_value.filter.return_value.first.return_value = _course(5, "MATH201")

        with patch("app.services.module2_course_recommendation_service._get_student_or_raise", return_value=student), \
             patch("app.services.module2_course_recommendation_service.CourseDependencyService.get_dependency_analysis", return_value=dep_result), \
             patch("app.services.module2_course_recommendation_service.AcademicIntelligenceService.get_course_analysis", return_value=course_analysis), \
             patch("app.services.module2_course_recommendation_service.AcademicIntelligenceService.get_graduation_progress", return_value=progress), \
             patch("app.services.module2_course_recommendation_service.AcademicIntelligenceService.get_risk_summary", return_value=risk), \
             patch("app.services.module2_course_recommendation_service.CourseDependencyService.check_eligibility", return_value={"is_eligible": True}), \
             patch("app.services.module2_course_recommendation_service.Module2RulesConfigService.get_int", return_value=2):
            result = CourseRecommendationService.get_recommendations(db, 1)

        retakes = [r for r in result["recommendations"] if r["recommendation_type"] == "retake_recommendation"]
        assert len(retakes) == 1
        # attempt_number=1, critical threshold=2 -> 1 >= 2 is False -> priority should be "high", not "critical"
        assert retakes[0]["priority"] == "high"

    def test_risk_advisory_present_when_risk_high(self):
        from app.services.module2_course_recommendation_service import CourseRecommendationService

        student = MagicMock(id=1, program_id=1)
        dep_result = {"unlocked_courses": [], "blocked_courses": [], "graduation_bottlenecks": [], "critical_path": []}
        course_analysis = {"failed_courses": []}
        progress = {"category_breakdown": {}, "missing_requirements": []}
        risk = {"current_risk_level": "critical", "risk_factors": ["3 failed courses"]}

        db = MagicMock()
        with patch("app.services.module2_course_recommendation_service._get_student_or_raise", return_value=student), \
             patch("app.services.module2_course_recommendation_service.CourseDependencyService.get_dependency_analysis", return_value=dep_result), \
             patch("app.services.module2_course_recommendation_service.AcademicIntelligenceService.get_course_analysis", return_value=course_analysis), \
             patch("app.services.module2_course_recommendation_service.AcademicIntelligenceService.get_graduation_progress", return_value=progress), \
             patch("app.services.module2_course_recommendation_service.AcademicIntelligenceService.get_risk_summary", return_value=risk):
            result = CourseRecommendationService.get_recommendations(db, 1)

        assert result["risk_advisory"] is not None
        assert result["risk_advisory"]["priority"] == "critical"


# ─────────────────────────────────────────────────────────────────────────────
# SEMESTER PLANNING SERVICE
# ─────────────────────────────────────────────────────────────────────────────

class TestSemesterPlanningService:
    def _fake_recs(self):
        return {
            "recommendations": [
                {"course_id": 1, "credits": 3, "priority": "high", "recommendation_type": "retake_recommendation", "reason": "r1"},
                {"course_id": 2, "credits": 3, "priority": "medium", "recommendation_type": "elective_recommendation", "reason": "r2"},
                {"course_id": 3, "credits": 3, "priority": "low", "recommendation_type": "elective_recommendation", "reason": "r3"},
            ],
            "risk_advisory": None,
        }

    def test_respects_credit_cap(self):
        from app.services.module2_semester_planner_service import SemesterPlanningService

        student = MagicMock(id=1, program_id=1)
        db = MagicMock()
        with patch("app.services.module2_semester_planner_service._get_student_or_raise", return_value=student), \
             patch("app.services.module2_semester_planner_service.Module2RulesConfigService.get_int", return_value=6), \
             patch("app.services.module2_semester_planner_service.CourseRecommendationService.get_recommendations", return_value=self._fake_recs()):
            plan = SemesterPlanningService.build_plan(db, 1, "conservative")

        assert plan["total_credits"] <= 6
        assert len(plan["courses"]) == 2  # only first 2 fit under a 6-credit cap

    def test_unknown_strategy_raises(self):
        from app.services.module2_semester_planner_service import SemesterPlanningService
        db = MagicMock()
        with pytest.raises(ValueError):
            SemesterPlanningService.build_plan(db, 1, "nonsense")

    def test_compare_plans(self):
        from app.services.module2_semester_planner_service import SemesterPlanningService
        from app.models.academic_models import AdvisingPlan

        item_a1 = MagicMock(course_id=1)
        item_a2 = MagicMock(course_id=2)
        item_b1 = MagicMock(course_id=2)
        item_b2 = MagicMock(course_id=3)

        plan_a = MagicMock(id=10, term_id=1, status="draft", total_credits=6, max_credits=16, is_ai_generated=True, items=[item_a1, item_a2])
        plan_b = MagicMock(id=11, term_id=1, status="draft", total_credits=6, max_credits=16, is_ai_generated=True, items=[item_b1, item_b2])

        db = MagicMock()
        call_results = iter([plan_a, plan_b])

        def query_side_effect(model, *a, **kw):
            q = MagicMock()
            if model is AdvisingPlan:
                q.filter.return_value.first.side_effect = lambda: next(call_results)
            return q
        db.query.side_effect = query_side_effect

        result = SemesterPlanningService.compare_plans(db, 10, 11)
        assert result["common_courses"] == [2]
        assert result["only_in_plan_a"] == [1]
        assert result["only_in_plan_b"] == [3]


# ─────────────────────────────────────────────────────────────────────────────
# ROADMAP SERVICE
# ─────────────────────────────────────────────────────────────────────────────

class TestAcademicRoadmapService:
    def test_computes_semesters_needed(self):
        from app.services.module2_roadmap_service import AcademicRoadmapService

        student = MagicMock(id=1, program_id=1)
        progress = {"credits_remaining": 30, "credits_completed": 90, "graduation_eligibility_status": "not_eligible"}

        db = MagicMock()
        with patch("app.services.module2_roadmap_service._get_student_or_raise", return_value=student), \
             patch("app.services.module2_roadmap_service.AcademicIntelligenceService.get_graduation_progress", return_value=progress), \
             patch("app.services.module2_roadmap_service.Module2RulesConfigService.get_int", return_value=15):
            result = AcademicRoadmapService.get_roadmap(db, 1, "balanced")

        assert result["estimated_semesters_to_graduation"] == 2  # ceil(30/15)
        assert len(result["milestones"]) == 2

    def test_unknown_variant_raises(self):
        from app.services.module2_roadmap_service import AcademicRoadmapService
        db = MagicMock()
        with pytest.raises(ValueError):
            AcademicRoadmapService.get_roadmap(db, 1, "nonsense")


# ─────────────────────────────────────────────────────────────────────────────
# WHAT-IF SIMULATION SERVICE (must never write)
# ─────────────────────────────────────────────────────────────────────────────

class TestWhatIfSimulationService:
    def test_register_course_extrapolates_cgpa_without_writing(self):
        from app.services.module2_whatif_service import WhatIfSimulationService

        student = MagicMock(id=1, program_id=1)
        grade_info = MagicMock(grade_points=Decimal("4.00"))
        risk = {"current_risk_level": "low"}
        progress = {"degree_progress_pct": 50.0}

        db = MagicMock()
        with patch("app.services.module2_whatif_service._get_student_or_raise", return_value=student), \
             patch("app.services.module2_whatif_service.RulesConfigService.get", return_value="all_attempts"), \
             patch("app.services.module2_whatif_service.GPAEngine.calculate_cgpa",
                   return_value=(Decimal("3.000"), Decimal("60"), Decimal("180.000"))), \
             patch("app.services.module2_whatif_service.GradeProcessingService.get_grade_info", return_value=grade_info), \
             patch("app.services.module2_whatif_service.AcademicIntelligenceService.get_risk_summary", return_value=risk), \
             patch("app.services.module2_whatif_service.AcademicIntelligenceService.get_graduation_progress", return_value=progress):
            result = WhatIfSimulationService.simulate(db, 1, "register_course", hypothetical_grade="A", credit_hours=3)

        # New CGPA = (180 + 4*3) / (60+3) = 192/63 = 3.047...
        assert result["projected_cgpa"] == pytest.approx(3.048, abs=0.01)
        assert result["cgpa_delta"] > 0
        # CRITICAL: verify zero write calls were made anywhere on the mock session
        db.add.assert_not_called()
        db.commit.assert_not_called()

    def test_withdraw_course_has_zero_cgpa_effect(self):
        from app.services.module2_whatif_service import WhatIfSimulationService

        student = MagicMock(id=1, program_id=1)
        risk = {"current_risk_level": "low"}
        progress = {"degree_progress_pct": 50.0}

        db = MagicMock()
        with patch("app.services.module2_whatif_service._get_student_or_raise", return_value=student), \
             patch("app.services.module2_whatif_service.RulesConfigService.get", return_value="all_attempts"), \
             patch("app.services.module2_whatif_service.GPAEngine.calculate_cgpa",
                   return_value=(Decimal("3.000"), Decimal("60"), Decimal("180.000"))), \
             patch("app.services.module2_whatif_service.AcademicIntelligenceService.get_risk_summary", return_value=risk), \
             patch("app.services.module2_whatif_service.AcademicIntelligenceService.get_graduation_progress", return_value=progress):
            result = WhatIfSimulationService.simulate(db, 1, "withdraw_course", credit_hours=3)

        assert result["cgpa_delta"] == 0.0
        db.add.assert_not_called()
        db.commit.assert_not_called()

    def test_non_default_repeat_policy_flags_assumption(self):
        from app.services.module2_whatif_service import WhatIfSimulationService

        student = MagicMock(id=1, program_id=1)
        grade_info = MagicMock(grade_points=Decimal("4.00"))
        risk = {"current_risk_level": "low"}
        progress = {"degree_progress_pct": 50.0}

        db = MagicMock()
        with patch("app.services.module2_whatif_service._get_student_or_raise", return_value=student), \
             patch("app.services.module2_whatif_service.RulesConfigService.get", return_value="best"), \
             patch("app.services.module2_whatif_service.GPAEngine.calculate_cgpa",
                   return_value=(Decimal("3.000"), Decimal("60"), Decimal("180.000"))), \
             patch("app.services.module2_whatif_service.GradeProcessingService.get_grade_info", return_value=grade_info), \
             patch("app.services.module2_whatif_service.AcademicIntelligenceService.get_risk_summary", return_value=risk), \
             patch("app.services.module2_whatif_service.AcademicIntelligenceService.get_graduation_progress", return_value=progress):
            result = WhatIfSimulationService.simulate(db, 1, "register_course", hypothetical_grade="A", credit_hours=3)

        assert len(result["assumptions"]) == 1
        assert "best" in result["assumptions"][0]

    def test_unknown_scenario_raises(self):
        from app.services.module2_whatif_service import WhatIfSimulationService
        db = MagicMock()
        student = MagicMock(id=1, program_id=1)
        with patch("app.services.module2_whatif_service._get_student_or_raise", return_value=student):
            with pytest.raises(ValueError):
                WhatIfSimulationService.simulate(db, 1, "nonsense_scenario")
