"""
Edupules — Person 2 / Module 1 Enterprise v2 — Integration Tests
===================================================================
Exercises the ACTUAL FastAPI app object (main.app) with TestClient,
overriding `get_db` and `get_current_user` so no real Postgres instance
is required, while still validating:

  - The router is correctly mounted and reachable through the real app
  - Request -> Pydantic response_model validation actually succeeds
    (this catches schema/service field-name mismatches that a pure
    service-level unit test would not)
  - 404 behavior for unknown students
  - Backward compatibility: pre-existing Sprint 4 endpoints are still
    registered and reachable after Module 1 Enterprise v2 is mounted

Run with:
    cd backend
    pytest ../tests/test_module1_integration.py -v
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient


def _student_row(id=1, cgpa=3.2, program_id=1, track_id=None, academic_standing="active",
                  is_eligible_for_graduation=False, student_number="CS20210001", advisor_id=None):
    s = MagicMock()
    s.id = id
    s.cgpa = cgpa
    s.program_id = program_id
    s.track_id = track_id
    s.academic_standing = academic_standing
    s.is_eligible_for_graduation = is_eligible_for_graduation
    s.student_number = student_number
    s.advisor_id = advisor_id
    return s


@pytest.fixture
def client_and_db():
    import main
    from app.db.database import get_db

    fake_db = MagicMock()
    # Broad default: every query resolves to an empty/None result unless a
    # specific test overrides db.query.side_effect for its own scenario.
    default_query = MagicMock()
    default_query.filter.return_value = default_query
    default_query.order_by.return_value = default_query
    default_query.limit.return_value = default_query
    default_query.offset.return_value = default_query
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


class TestModule1RouterIntegration:
    def test_academic_summary_returns_404_for_unknown_student(self, client_and_db):
        client, fake_db = client_and_db
        resp = client.get("/api/v1/academic-intelligence/students/9999/academic-summary")
        assert resp.status_code == 404

    def test_academic_summary_happy_path_matches_response_model(self, client_and_db):
        client, fake_db = client_and_db
        student = _student_row()

        def query_side_effect(model, *a, **kw):
            q = MagicMock()
            q.filter.return_value = q
            q.order_by.return_value = q
            q.limit.return_value = q
            q.offset.return_value = q
            name = getattr(model, "__name__", "")
            if name == "Student":
                q.first.return_value = student
                q.all.return_value = [student]
            else:
                q.first.return_value = None
                q.all.return_value = []
            return q
        fake_db.query.side_effect = query_side_effect

        with patch(
            "app.services.module1_academic_intelligence.AcademicStandingService.determine_standing",
            return_value="active",
        ), patch(
            "app.services.module1_academic_intelligence.AcademicIntelligenceService.get_graduation_progress",
            return_value={
                "degree_progress_pct": 65.0, "credits_completed": 87, "credits_remaining": 47,
                "mandatory_courses_remaining": 2, "electives_remaining_credits": 6,
                "department_requirements_remaining": {}, "graduation_eligibility_status": "not_eligible",
                "missing_requirements": [], "category_breakdown": {},
            },
        ), patch(
            "app.services.module1_academic_intelligence.AcademicIntelligenceService.get_risk_summary",
            return_value={
                "current_risk_level": "low", "current_risk_score": 0.1, "risk_factors": [],
                "recommendations": [], "historical_risk": [], "improvement_trend": None,
            },
        ):
            resp = client.get("/api/v1/academic-intelligence/students/1/academic-summary")

        assert resp.status_code == 200
        body = resp.json()
        assert body["student_id"] == 1
        assert body["cgpa"] == 3.2
        assert body["academic_standing"] == "active"

    def test_kpi_endpoint_returns_valid_shape(self, client_and_db):
        client, fake_db = client_and_db
        student = _student_row()

        def query_side_effect(model, *a, **kw):
            q = MagicMock()
            q.filter.return_value = q
            q.order_by.return_value = q
            name = getattr(model, "__name__", "")
            if name == "Student":
                q.first.return_value = student
            else:
                q.first.return_value = None
            q.all.return_value = []
            return q
        fake_db.query.side_effect = query_side_effect

        with patch("app.services.module1_config.Module1RulesConfigService.get_float", return_value=20.0):
            resp = client.get("/api/v1/academic-intelligence/students/1/kpi")

        assert resp.status_code == 200
        body = resp.json()
        assert "academic_momentum" in body
        assert "flags" in body

    def test_insights_endpoint_returns_empty_list_on_clean_record(self, client_and_db):
        client, fake_db = client_and_db
        student = _student_row()

        def query_side_effect(model, *a, **kw):
            q = MagicMock()
            q.filter.return_value = q
            q.order_by.return_value = q
            name = getattr(model, "__name__", "")
            if name == "Student":
                q.first.return_value = student
            else:
                q.first.return_value = None
            q.all.return_value = []
            return q
        fake_db.query.side_effect = query_side_effect

        resp_patch_target = "app.services.module1_insights_service.AcademicIntelligenceService.get_graduation_progress"
        risk_patch_target = "app.services.module1_insights_service.AcademicIntelligenceService.get_risk_summary"
        with patch(resp_patch_target, return_value={
            "degree_progress_pct": 65.0, "credits_completed": 87, "credits_remaining": 47,
            "mandatory_courses_remaining": 2, "electives_remaining_credits": 6,
            "department_requirements_remaining": {}, "graduation_eligibility_status": "eligible",
            "missing_requirements": [], "category_breakdown": {},
        }), patch(risk_patch_target, return_value={
            "current_risk_level": "low", "current_risk_score": 0.1, "risk_factors": [],
            "recommendations": [], "historical_risk": [], "improvement_trend": None,
        }):
            resp = client.get("/api/v1/academic-intelligence/students/1/insights")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_advisor_snapshot_returns_403_when_student_not_assigned(self, client_and_db):
        client, fake_db = client_and_db
        student = _student_row(advisor_id=999)  # assigned to a different advisor

        def query_side_effect(model, *a, **kw):
            q = MagicMock()
            q.filter.return_value = q
            name = getattr(model, "__name__", "")
            if name == "Student":
                q.first.return_value = student
            else:
                q.first.return_value = None
            q.all.return_value = []
            return q
        fake_db.query.side_effect = query_side_effect

        resp = client.get("/api/v1/academic-intelligence/advisors/1/students/1/snapshot")
        assert resp.status_code == 403

    def test_students_requiring_attention_404_for_unknown_advisor(self, client_and_db):
        client, fake_db = client_and_db
        resp = client.get("/api/v1/academic-intelligence/advisors/9999/students-requiring-attention")
        assert resp.status_code == 404


class TestBackwardCompatibility:
    """Ensure mounting Module 1 Enterprise v2 did not disturb Sprint 4 routes."""

    def test_sprint4_router_still_mounted(self):
        import main
        schema = main.app.openapi()
        sprint4_paths = [p for p in schema["paths"] if p.startswith("/api/v1/academic/")]
        assert len(sprint4_paths) > 0, "Sprint 4 academic router must still be registered"

    def test_enterprise_router_still_mounted(self):
        import main
        schema = main.app.openapi()
        enterprise_paths = [p for p in schema["paths"] if p.startswith("/api/v1/enterprise/")]
        assert len(enterprise_paths) > 0, "Enterprise router must still be registered"

    def test_module1_all_16_endpoints_present(self):
        import main
        schema = main.app.openapi()
        m1_paths = [p for p in schema["paths"] if "academic-intelligence" in p]
        assert len(m1_paths) == 16
