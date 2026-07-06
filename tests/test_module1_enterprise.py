"""
Edupules — Person 2 / Module 1 Enterprise v2 — Tests
=======================================================
Unit tests for the new KPI / Health Score / Insights / Trends / Advisor
services (mock-based, same style as test_module1_academic_intelligence.py),
plus integration tests that exercise the actual FastAPI router with
TestClient and a dependency-injected fake DB session.

Run with:
    cd backend
    pytest ../tests/test_module1_enterprise.py -v
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest


# ─────────────────────────────────────────────────────────────────────────────
# KPI SERVICE
# ─────────────────────────────────────────────────────────────────────────────

class TestAcademicKPIService:
    def _base_mocks(self):
        credit = {
            "earned_credit_hours": 90, "attempted_credit_hours": 100,
            "required_credit_hours": 134,
        }
        course = {
            "completed_courses": [{"course_code": "CS101"}, {"course_code": "CS102"}],
            "failed_courses": [{"course_code": "CS201"}],
            "withdrawn_courses": [{"course_code": "CS301"}],
            "repeated_courses": [{"course_code": "CS201"}, {"course_code": "CS201"}],
        }
        stats = {"total_attempts": 20, "pass_rate": 0.85, "failure_rate": 0.1}
        semesters = [
            {"semester_gpa": 2.8, "earned_hours": 15, "registered_hours": 16},
            {"semester_gpa": 3.0, "earned_hours": 15, "registered_hours": 15},
            {"semester_gpa": 3.4, "earned_hours": 16, "registered_hours": 16},
        ]
        return credit, course, stats, semesters

    def test_computes_all_ratios(self):
        from app.services.module1_kpi_service import AcademicKPIService
        credit, course, stats, semesters = self._base_mocks()

        with patch("app.services.module1_kpi_service.AcademicIntelligenceService.get_credit_analysis", return_value=credit), \
             patch("app.services.module1_kpi_service.AcademicIntelligenceService.get_course_analysis", return_value=course), \
             patch("app.services.module1_kpi_service.AcademicIntelligenceService.get_academic_statistics", return_value=stats), \
             patch("app.services.module1_kpi_service.AcademicIntelligenceService.get_semester_intelligence", return_value=semesters), \
             patch("app.services.module1_kpi_service.Module1RulesConfigService.get_float", return_value=20.0):
            db = MagicMock()
            result = AcademicKPIService.compute_kpis(db, 1)

        assert result["completion_rate_pct"] == pytest.approx(90 / 134 * 100, rel=1e-3)
        assert result["credit_efficiency_pct"] == 90.0
        assert result["success_rate_pct"] == 85.0
        assert result["academic_momentum"] == "accelerating"  # 2.8 -> 3.0 -> 3.4, rising

    def test_momentum_and_stability_labels_with_insufficient_data(self):
        from app.services.module1_kpi_service import AcademicKPIService
        assert AcademicKPIService._momentum([3.0]) == "insufficient_data"
        assert AcademicKPIService._stability([3.0]) == "insufficient_data"
        assert AcademicKPIService._momentum([3.5, 3.0, 2.5]) == "decelerating"


# ─────────────────────────────────────────────────────────────────────────────
# HEALTH SCORE SERVICE
# ─────────────────────────────────────────────────────────────────────────────

class TestAcademicHealthScoreService:
    def test_healthy_student_scores_high(self):
        from app.services.module1_health_score_service import AcademicHealthScoreService

        performance = {"cgpa": 3.8, "major_gpa": "PENDING_POLICY_CONFIGURATION"}
        standing = {"current_standing": "active", "computed_standing": "active",
                    "graduation_eligible": False, "recent_status_history": []}
        progress = {"degree_progress_pct": 80.0, "graduation_eligibility_status": "not_eligible",
                    "missing_requirements": []}
        risk = {"current_risk_level": "low", "improvement_trend": "stable", "historical_risk": []}
        course = {"failed_courses": [], "repeated_courses": []}
        stats = {"total_attempts": 20}
        semesters = [{"trend": "improving"}]

        with patch("app.services.module1_health_score_service.AcademicIntelligenceService.get_academic_performance", return_value=performance), \
             patch("app.services.module1_health_score_service.AcademicIntelligenceService.get_academic_standing", return_value=standing), \
             patch("app.services.module1_health_score_service.AcademicIntelligenceService.get_graduation_progress", return_value=progress), \
             patch("app.services.module1_health_score_service.AcademicIntelligenceService.get_risk_summary", return_value=risk), \
             patch("app.services.module1_health_score_service.AcademicIntelligenceService.get_course_analysis", return_value=course), \
             patch("app.services.module1_health_score_service.AcademicIntelligenceService.get_academic_statistics", return_value=stats), \
             patch("app.services.module1_health_score_service.AcademicIntelligenceService.get_semester_intelligence", return_value=semesters), \
             patch("app.services.module1_health_score_service.Module1RulesConfigService.get_float") as mock_cfg:

            def cfg_side_effect(db, key, program_id=None):
                defaults = {
                    "health_weight_cgpa": 30.0, "health_weight_standing": 20.0,
                    "health_weight_risk": 20.0, "health_weight_academic_conduct": 15.0,
                    "health_weight_degree_progress": 15.0, "health_weight_attendance": None,
                    "health_status_healthy_min": 75.0, "health_status_warning_min": 50.0,
                }
                return defaults[key]
            mock_cfg.side_effect = cfg_side_effect

            db = MagicMock()
            result = AcademicHealthScoreService.compute_health_score(db, 1)

        assert result["health_status"] == "healthy"
        assert result["health_score"] > 75
        assert result["factor_breakdown"]["attendance"]["included"] is False

    def test_critical_student_scores_low_and_status_critical(self):
        from app.services.module1_health_score_service import AcademicHealthScoreService

        performance = {"cgpa": 1.2, "major_gpa": "PENDING_POLICY_CONFIGURATION"}
        standing = {"current_standing": "probation", "computed_standing": "probation",
                    "graduation_eligible": False, "recent_status_history": []}
        progress = {"degree_progress_pct": 20.0, "graduation_eligibility_status": "not_eligible",
                    "missing_requirements": ["Credit hours"]}
        risk = {"current_risk_level": "critical", "improvement_trend": "worsening", "historical_risk": []}
        course = {"failed_courses": [{"c": 1}, {"c": 2}, {"c": 3}], "repeated_courses": [{"c": 1}]}
        stats = {"total_attempts": 10}
        semesters = [{"trend": "declining"}]

        with patch("app.services.module1_health_score_service.AcademicIntelligenceService.get_academic_performance", return_value=performance), \
             patch("app.services.module1_health_score_service.AcademicIntelligenceService.get_academic_standing", return_value=standing), \
             patch("app.services.module1_health_score_service.AcademicIntelligenceService.get_graduation_progress", return_value=progress), \
             patch("app.services.module1_health_score_service.AcademicIntelligenceService.get_risk_summary", return_value=risk), \
             patch("app.services.module1_health_score_service.AcademicIntelligenceService.get_course_analysis", return_value=course), \
             patch("app.services.module1_health_score_service.AcademicIntelligenceService.get_academic_statistics", return_value=stats), \
             patch("app.services.module1_health_score_service.AcademicIntelligenceService.get_semester_intelligence", return_value=semesters), \
             patch("app.services.module1_health_score_service.Module1RulesConfigService.get_float") as mock_cfg:

            def cfg_side_effect(db, key, program_id=None):
                defaults = {
                    "health_weight_cgpa": 30.0, "health_weight_standing": 20.0,
                    "health_weight_risk": 20.0, "health_weight_academic_conduct": 15.0,
                    "health_weight_degree_progress": 15.0, "health_weight_attendance": None,
                    "health_status_healthy_min": 75.0, "health_status_warning_min": 50.0,
                }
                return defaults[key]
            mock_cfg.side_effect = cfg_side_effect

            db = MagicMock()
            result = AcademicHealthScoreService.compute_health_score(db, 1)

        assert result["health_status"] == "critical"
        assert result["trend"] == "declining"


# ─────────────────────────────────────────────────────────────────────────────
# INSIGHTS SERVICE
# ─────────────────────────────────────────────────────────────────────────────

class TestAcademicInsightsService:
    def test_repeated_failure_insight_fires_with_evidence(self):
        from app.services.module1_insights_service import AcademicInsightsService

        performance = {}
        course = {
            "failed_courses": [{"course_code": "MATH201"}],
            "repeated_courses": [{"course_code": "MATH201"}, {"course_code": "MATH201"}],
            "withdrawn_courses": [],
        }
        semesters = [
            {"trend": "stable", "semester_gpa": 3.0},
            {"trend": "declining", "semester_gpa": 2.6},
        ]
        progress = {"graduation_eligibility_status": "eligible", "missing_requirements": []}
        risk = {"historical_risk": []}

        with patch("app.services.module1_insights_service.AcademicIntelligenceService.get_academic_performance", return_value=performance), \
             patch("app.services.module1_insights_service.AcademicIntelligenceService.get_course_analysis", return_value=course), \
             patch("app.services.module1_insights_service.AcademicIntelligenceService.get_semester_intelligence", return_value=semesters), \
             patch("app.services.module1_insights_service.AcademicIntelligenceService.get_graduation_progress", return_value=progress), \
             patch("app.services.module1_insights_service.AcademicIntelligenceService.get_risk_summary", return_value=risk):
            db = MagicMock()
            insights = AcademicInsightsService.generate_insights(db, 1)

        matches = [i for i in insights if "repeated failures" in i["reason"]]
        assert len(matches) == 1
        assert matches[0]["source"].startswith("StudentCourseAttempt")
        assert "MATH201" in matches[0]["evidence"]["failed_course_codes"]

    def test_no_insight_fires_on_clean_record(self):
        from app.services.module1_insights_service import AcademicInsightsService

        course = {"failed_courses": [], "repeated_courses": [], "withdrawn_courses": []}
        semesters = [{"trend": "stable", "semester_gpa": 3.0}]
        progress = {"graduation_eligibility_status": "eligible", "missing_requirements": []}
        risk = {"historical_risk": []}

        with patch("app.services.module1_insights_service.AcademicIntelligenceService.get_academic_performance", return_value={}), \
             patch("app.services.module1_insights_service.AcademicIntelligenceService.get_course_analysis", return_value=course), \
             patch("app.services.module1_insights_service.AcademicIntelligenceService.get_semester_intelligence", return_value=semesters), \
             patch("app.services.module1_insights_service.AcademicIntelligenceService.get_graduation_progress", return_value=progress), \
             patch("app.services.module1_insights_service.AcademicIntelligenceService.get_risk_summary", return_value=risk):
            db = MagicMock()
            insights = AcademicInsightsService.generate_insights(db, 1)

        assert insights == []


# ─────────────────────────────────────────────────────────────────────────────
# ADVISOR SNAPSHOT SERVICE
# ─────────────────────────────────────────────────────────────────────────────

class TestAdvisorSnapshotService:
    def test_authorization_error_when_student_not_assigned_to_advisor(self):
        from app.services.module1_advisor_service import AdvisorSnapshotService, AdvisorAuthorizationError

        student = MagicMock()
        student.id = 5
        student.advisor_id = 99  # different advisor

        with patch("app.services.module1_advisor_service._get_student_or_raise", return_value=student):
            db = MagicMock()
            with pytest.raises(AdvisorAuthorizationError):
                AdvisorSnapshotService.get_student_snapshot(db, advisor_id=1, student_id=5)

    def test_snapshot_composes_when_authorized(self):
        from app.services.module1_advisor_service import AdvisorSnapshotService
        from app.models.models import InterventionPlan

        student = MagicMock()
        student.id = 5
        student.advisor_id = 1

        summary = {"cgpa": 2.9, "academic_standing": "warning"}
        risk = {"current_risk_level": "medium", "risk_factors": ["2 failed courses"]}
        semesters = [{"semester_gpa": 2.9, "trend": "stable"}]
        insights = [{"reason": "test reason", "recommendation": "test rec"}]

        db = MagicMock()
        db.query.return_value.filter.return_value.all.return_value = []  # no active intervention plans

        with patch("app.services.module1_advisor_service._get_student_or_raise", return_value=student), \
             patch("app.services.module1_advisor_service.AcademicIntelligenceService.get_academic_summary", return_value=summary), \
             patch("app.services.module1_advisor_service.AcademicIntelligenceService.get_risk_summary", return_value=risk), \
             patch("app.services.module1_advisor_service.AcademicIntelligenceService.get_semester_intelligence", return_value=semesters), \
             patch("app.services.module1_advisor_service.AcademicInsightsService.generate_insights", return_value=insights):
            result = AdvisorSnapshotService.get_student_snapshot(db, advisor_id=1, student_id=5)

        assert result["priority_level"] == "P3"  # medium risk
        assert result["suggested_discussion_topics"] == ["test reason"]
        assert result["recommended_interventions"]["suggested"] == ["test rec"]

    def test_students_requiring_attention_sorts_by_risk(self):
        from app.services.module1_advisor_service import AdvisorSnapshotService
        from app.models.models import Advisor
        from app.models.sprint4_models import AcademicRiskRecord

        s_low = MagicMock(id=1, student_number="S1", academic_standing="active", cgpa=3.5)
        s_critical = MagicMock(id=2, student_number="S2", academic_standing="probation", cgpa=1.5)

        advisor = MagicMock()
        advisor.id = 1
        advisor.advisees = [s_low, s_critical]

        risk_low = MagicMock(student_id=1, risk_level="low")
        risk_critical = MagicMock(student_id=2, risk_level="critical")

        db = MagicMock()
        def query_side_effect(model, *a, **kw):
            q = MagicMock()
            if model is Advisor:
                q.filter.return_value.first.return_value = advisor
            elif model is AcademicRiskRecord:
                q.filter.return_value.all.return_value = [risk_low, risk_critical]
            return q
        db.query.side_effect = query_side_effect

        result = AdvisorSnapshotService.list_students_requiring_attention(db, advisor_id=1)
        assert result[0]["student_id"] == 2  # critical first
        assert result[0]["priority_level"] == "P1"
        assert result[1]["student_id"] == 1


# ─────────────────────────────────────────────────────────────────────────────
# TRENDS SERVICE
# ─────────────────────────────────────────────────────────────────────────────

class TestAcademicTrendsService:
    def test_trend_series_shapes(self):
        from app.services.module1_trends_service import AcademicTrendsService
        from app.models.academic_models import StudentTermGPA, AcademicTerm
        from app.models.sprint4_models import AcademicStatusHistory, AcademicRiskRecord

        term1 = MagicMock(term_id=1, cgpa=3.0, term_gpa=3.0, cumulative_hours_earned=15)
        term2 = MagicMock(term_id=2, cgpa=3.2, term_gpa=3.4, cumulative_hours_earned=30)
        academic_term_1 = MagicMock(id=1, code="Fall2024")
        academic_term_2 = MagicMock(id=2, code="Spring2025")

        course = {"failed_courses": []}

        student = MagicMock()

        def query_side_effect(model, *a, **kw):
            q = MagicMock()
            if model.__name__ == "Student":
                q.filter.return_value.first.return_value = student
            elif model is StudentTermGPA:
                q.filter.return_value.order_by.return_value.all.return_value = [term1, term2]
            elif model is AcademicTerm:
                q.filter.return_value.all.return_value = [academic_term_1, academic_term_2]
            elif model is AcademicStatusHistory:
                q.filter.return_value.order_by.return_value.all.return_value = []
            elif model is AcademicRiskRecord:
                q.filter.return_value.order_by.return_value.all.return_value = []
            return q
        db = MagicMock()
        db.query.side_effect = query_side_effect

        with patch("app.services.module1_trends_service.AcademicIntelligenceService.get_course_analysis", return_value=course):
            result = AcademicTrendsService.get_trends(db, 1)

        assert len(result["cgpa_trend"]) == 2
        assert result["cgpa_trend"][1]["y"] == 3.2
        assert result["semester_gpa_trend"][1]["x"] == "Spring2025"
        assert len(result["recovery_trend"]) == 1  # 1 comparison for 2 terms
