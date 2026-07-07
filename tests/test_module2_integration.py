"""
Edupules — Person 2 / Module 2: Recommendation Engine — Integration Tests
============================================================================
Exercises the ACTUAL FastAPI app (main.app) via TestClient, same pattern
as tests/test_module1_integration.py.

Run with:
    cd backend
    pytest ../tests/test_module2_integration.py -v
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient


def _student_row(id=1, program_id=1, track_id=None):
    s = MagicMock()
    s.id = id
    s.program_id = program_id
    s.track_id = track_id
    s.cgpa = 3.0
    s.academic_standing = "active"
    return s


@pytest.fixture
def client_and_db():
    import main
    from app.db.database import get_db

    fake_db = MagicMock()
    default_query = MagicMock()
    default_query.filter.return_value = default_query
    default_query.order_by.return_value = default_query
    default_query.limit.return_value = default_query
    default_query.offset.return_value = default_query
    default_query.options.return_value = default_query
    default_query.join.return_value = default_query
    default_query.all.return_value = []
    default_query.first.return_value = None
    fake_db.query.return_value = default_query

    def _get_db_override():
        yield fake_db

    main.app.dependency_overrides[get_db] = _get_db_override
    try:
        from app.api.auth import get_current_user
        main.app.dependency_overrides[get_current_user] = lambda: None
    except Exception:
        pass

    client = TestClient(main.app)
    yield client, fake_db
    main.app.dependency_overrides.clear()


def _query_side_effect_with_student(student):
    def _side_effect(model, *a, **kw):
        q = MagicMock()
        q.filter.return_value = q
        q.order_by.return_value = q
        q.options.return_value = q
        q.join.return_value = q
        name = getattr(model, "__name__", "")
        if name == "Student":
            q.first.return_value = student
        else:
            q.first.return_value = None
        q.all.return_value = []
        return q
    return _side_effect


class TestModule2RouterIntegration:
    def test_recommendations_404_for_unknown_student(self, client_and_db):
        client, fake_db = client_and_db
        resp = client.get("/api/v1/recommendation-engine/students/9999/recommendations")
        assert resp.status_code == 404

    def test_recommendations_happy_path(self, client_and_db):
        client, fake_db = client_and_db
        student = _student_row()
        fake_db.query.side_effect = _query_side_effect_with_student(student)

        with patch(
            "app.services.module2_course_recommendation_service.CourseDependencyService.get_dependency_analysis",
            return_value={"unlocked_courses": [], "blocked_courses": [], "graduation_bottlenecks": [], "critical_path": []},
        ), patch(
            "app.services.module1_academic_intelligence.AcademicIntelligenceService.get_course_analysis",
            return_value={"failed_courses": []},
        ), patch(
            "app.services.module1_academic_intelligence.AcademicIntelligenceService.get_graduation_progress",
            return_value={"category_breakdown": {}, "missing_requirements": []},
        ), patch(
            "app.services.module1_academic_intelligence.AcademicIntelligenceService.get_risk_summary",
            return_value={"current_risk_level": "low", "risk_factors": []},
        ):
            resp = client.get("/api/v1/recommendation-engine/students/1/recommendations")

        assert resp.status_code == 200
        body = resp.json()
        assert body["student_id"] == 1
        assert body["recommendations"] == []

    def test_semester_plan_invalid_strategy_returns_422(self, client_and_db):
        client, fake_db = client_and_db
        resp = client.get("/api/v1/recommendation-engine/students/1/semester-plan?strategy=bogus")
        assert resp.status_code == 422  # FastAPI Query pattern validation

    def test_roadmap_happy_path(self, client_and_db):
        client, fake_db = client_and_db
        student = _student_row()
        fake_db.query.side_effect = _query_side_effect_with_student(student)

        with patch(
            "app.services.module1_academic_intelligence.AcademicIntelligenceService.get_graduation_progress",
            return_value={"credits_remaining": 30, "credits_completed": 90, "graduation_eligibility_status": "not_eligible"},
        ), patch(
            "app.services.module2_roadmap_service.Module2RulesConfigService.get_int", return_value=15,
        ):
            resp = client.get("/api/v1/recommendation-engine/students/1/roadmap?variant=balanced")

        assert resp.status_code == 200
        body = resp.json()
        assert body["estimated_semesters_to_graduation"] == 2

    def test_simulate_register_course(self, client_and_db):
        from decimal import Decimal
        client, fake_db = client_and_db
        student = _student_row()
        fake_db.query.side_effect = _query_side_effect_with_student(student)

        with patch("app.services.module2_whatif_service.RulesConfigService.get", return_value="all_attempts"), \
             patch("app.services.module2_whatif_service.GPAEngine.calculate_cgpa",
                   return_value=(Decimal("3.000"), Decimal("60"), Decimal("180.000"))), \
             patch("app.services.module2_whatif_service.GradeProcessingService.get_grade_info",
                   return_value=MagicMock(grade_points=Decimal("4.00"))), \
             patch("app.services.module1_academic_intelligence.AcademicIntelligenceService.get_risk_summary",
                   return_value={"current_risk_level": "low"}), \
             patch("app.services.module1_academic_intelligence.AcademicIntelligenceService.get_graduation_progress",
                   return_value={"degree_progress_pct": 50.0}):
            resp = client.post(
                "/api/v1/recommendation-engine/students/1/simulate",
                json={"scenario": "register_course", "hypothetical_grade": "A", "credit_hours": 3},
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["scenario"] == "register_course"
        assert "directional_impact" in body

    def test_simulate_unknown_scenario_returns_400(self, client_and_db):
        client, fake_db = client_and_db
        student = _student_row()
        fake_db.query.side_effect = _query_side_effect_with_student(student)

        resp = client.post(
            "/api/v1/recommendation-engine/students/1/simulate",
            json={"scenario": "not_a_real_scenario"},
        )
        assert resp.status_code == 400

    def test_recommendation_comparison_404_when_plans_missing(self, client_and_db):
        client, fake_db = client_and_db
        resp = client.get(
            "/api/v1/recommendation-engine/recommendation-comparison?plan_id_a=1&plan_id_b=2"
        )
        assert resp.status_code == 404


class TestModule2BackwardCompatibility:
    def test_module1_still_mounted(self):
        import main
        schema = main.app.openapi()
        m1_paths = [p for p in schema["paths"] if "academic-intelligence" in p]
        assert len(m1_paths) == 16

    def test_sprint4_still_mounted(self):
        import main
        schema = main.app.openapi()
        sprint4_paths = [p for p in schema["paths"] if p.startswith("/api/v1/academic/")]
        assert len(sprint4_paths) > 0

    def test_module2_all_13_endpoints_present(self):
        import main
        schema = main.app.openapi()
        m2_paths = [p for p in schema["paths"] if "recommendation-engine" in p]
        assert len(m2_paths) == 13
