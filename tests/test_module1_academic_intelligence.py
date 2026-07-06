"""
Edupules — Person 2 / Module 1: Student Academic Intelligence — Tests
========================================================================
Unit tests for app.services.module1_academic_intelligence.

Follows the same MagicMock-based unit-test style used in
tests/test_sprint5.py — no live database required.

Run with:
    cd backend
    pytest tests/test_module1_academic_intelligence.py -v
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch
from datetime import datetime, timezone

import pytest


# ─────────────────────────────────────────────────────────────────────────────
# FIXTURES / HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def make_query_router(mapping):
    """
    Build a callable usable as `db.query.side_effect`.

    `mapping` is {ModelClass: list_of_rows}. Returned query mock supports
    .filter(...).all() / .first() / .order_by(...).all() / .first() /
    .order_by(...).limit(...).all() — order_by/limit are no-ops that
    return the same chainable mock so any combination works.
    """
    def _query(model, *args, **kwargs):
        rows = mapping.get(model, [])
        q = MagicMock()
        q.filter.return_value = q
        q.order_by.return_value = q
        q.limit.return_value = q
        q.distinct.return_value = q
        q.all.return_value = list(rows)
        q.first.return_value = rows[0] if rows else None
        q.count.return_value = len(rows)
        return q
    return _query


@pytest.fixture
def mock_student():
    s = MagicMock()
    s.id = 1
    s.student_number = "CS20210001"
    s.cgpa = 3.10
    s.program_id = 1
    s.track_id = None
    s.academic_standing = "active"
    s.is_eligible_for_graduation = False
    s.total_credit_hours_earned = 90
    s.total_credit_hours_attempted = 96
    return s


def _attempt(result, credit_hours=3, attempt_number=1, course_id=1, grade_points=3.0, term_id=1):
    a = MagicMock()
    a.result = result
    a.credit_hours = credit_hours
    a.attempt_number = attempt_number
    a.course_id = course_id
    a.grade_points = grade_points
    a.term_id = term_id
    a.counts_in_cgpa = True
    a.letter_grade = "B"
    a.is_improvement_attempt = attempt_number > 1
    a.id = course_id * 100 + attempt_number
    return a


# ─────────────────────────────────────────────────────────────────────────────
# ACADEMIC PERFORMANCE
# ─────────────────────────────────────────────────────────────────────────────

class TestAcademicPerformance:
    def test_reads_cgpa_from_student_and_marks_major_gpa_pending(self, mock_student):
        from app.models.models import Student
        from app.models.academic_models import StudentTermGPA
        from app.services.module1_academic_intelligence import AcademicIntelligenceService, PENDING

        db = MagicMock()
        db.query.side_effect = make_query_router({
            Student: [mock_student],
            StudentTermGPA: [],
        })

        result = AcademicIntelligenceService.get_academic_performance(db, 1)
        assert result["cgpa"] == 3.10
        assert result["major_gpa"] == PENDING

    def test_missing_student_raises(self):
        from app.models.models import Student
        from app.services.module1_academic_intelligence import AcademicIntelligenceService

        db = MagicMock()
        db.query.side_effect = make_query_router({Student: []})
        with pytest.raises(ValueError):
            AcademicIntelligenceService.get_academic_performance(db, 999)


# ─────────────────────────────────────────────────────────────────────────────
# CREDIT ANALYSIS
# ─────────────────────────────────────────────────────────────────────────────

class TestCreditAnalysis:
    def test_computes_earned_failed_attempted(self, mock_student):
        from app.models.models import Student
        from app.models.academic_models import StudentCourseAttempt, AcademicTerm
        from app.services.module1_academic_intelligence import AcademicIntelligenceService

        attempts = [
            _attempt("passed", credit_hours=3),
            _attempt("passed", credit_hours=3, course_id=2),
            _attempt("failed", credit_hours=3, course_id=3),
        ]
        db = MagicMock()
        db.query.side_effect = make_query_router({
            Student: [mock_student],
            StudentCourseAttempt: attempts,
            AcademicTerm: [],
        })

        with patch(
            "app.services.module1_academic_intelligence.RulesConfigService.get_int",
            return_value=134,
        ), patch(
            "app.services.module1_academic_intelligence._ENTERPRISE_AVAILABLE", False
        ):
            result = AcademicIntelligenceService.get_credit_analysis(db, 1)

        assert result["earned_credit_hours"] == 6
        assert result["failed_credit_hours"] == 3
        assert result["remaining_credit_hours"] == 134 - 6


# ─────────────────────────────────────────────────────────────────────────────
# COURSE ANALYSIS
# ─────────────────────────────────────────────────────────────────────────────

class TestCourseAnalysis:
    def test_categorizes_attempts_correctly(self, mock_student):
        from app.models.models import Student, Course
        from app.models.academic_models import StudentCourseAttempt
        from app.services.module1_academic_intelligence import AcademicIntelligenceService

        attempts = [
            _attempt("passed", course_id=1, attempt_number=1),
            _attempt("failed", course_id=2, attempt_number=1),
            _attempt("withdrawn", course_id=3, attempt_number=1),
            _attempt("in_progress", course_id=4, attempt_number=1),
            _attempt("incomplete", course_id=5, attempt_number=1),
            # repeated course: two attempts for course_id=6
            _attempt("failed", course_id=6, attempt_number=1, grade_points=1.0),
            _attempt("passed", course_id=6, attempt_number=2, grade_points=3.5),
        ]
        db = MagicMock()
        db.query.side_effect = make_query_router({
            Student: [mock_student],
            StudentCourseAttempt: attempts,
            Course: [],
        })

        with patch("app.services.module1_academic_intelligence._ENTERPRISE_AVAILABLE", False):
            result = AcademicIntelligenceService.get_course_analysis(db, 1)

        assert len(result["completed_courses"]) == 2  # course 1 + course 6 latest passed
        assert len(result["failed_courses"]) == 2
        assert len(result["withdrawn_courses"]) == 1
        assert len(result["pending_grades"]) == 1
        assert len(result["incomplete_courses"]) == 1
        assert len(result["repeated_courses"]) == 2  # both attempts of course 6
        # best attempt for course 6 should be the passed one (higher grade points)
        best_course_6 = [b for b in result["best_attempts"] if b["course_code"] is None and b["grade_points"] == 3.5]
        assert len(best_course_6) == 1


# ─────────────────────────────────────────────────────────────────────────────
# ACADEMIC STATISTICS
# ─────────────────────────────────────────────────────────────────────────────

class TestAcademicStatistics:
    def test_pass_fail_rates(self, mock_student):
        from app.models.models import Student
        from app.models.academic_models import StudentCourseAttempt, StudentTermGPA
        from app.services.module1_academic_intelligence import AcademicIntelligenceService

        term_gpas = []
        for gpa in (3.0, 3.5, 2.8):
            r = MagicMock()
            r.term_gpa = gpa
            term_gpas.append(r)

        attempts = [
            _attempt("passed"), _attempt("passed", course_id=2),
            _attempt("failed", course_id=3), _attempt("in_progress", course_id=4),
        ]

        db = MagicMock()
        db.query.side_effect = make_query_router({
            Student: [mock_student],
            StudentTermGPA: term_gpas,
            StudentCourseAttempt: attempts,
        })

        result = AcademicIntelligenceService.get_academic_statistics(db, 1)
        assert result["highest_semester_gpa"] == 3.5
        assert result["lowest_semester_gpa"] == 2.8
        assert result["total_passed_courses"] == 2
        assert result["total_failed_courses"] == 1
        assert result["pass_rate"] == pytest.approx(2 / 3, rel=1e-3)


# ─────────────────────────────────────────────────────────────────────────────
# RISK SUMMARY
# ─────────────────────────────────────────────────────────────────────────────

class TestRiskSummary:
    def test_reuses_existing_current_risk_record_without_recomputing(self, mock_student):
        from app.models.models import Student
        from app.models.sprint4_models import AcademicRiskRecord
        from app.services.module1_academic_intelligence import AcademicIntelligenceService

        current = MagicMock()
        current.risk_level = "medium"
        current.risk_score = 0.35
        current.risk_factors = ["Multiple failed courses (2)"]
        current.recommendations = ["Seek tutoring or academic support services"]

        db = MagicMock()
        db.query.side_effect = make_query_router({
            Student: [mock_student],
            AcademicRiskRecord: [current],
        })

        with patch(
            "app.services.module1_academic_intelligence.AcademicRiskService.assess_risk"
        ) as mock_assess:
            result = AcademicIntelligenceService.get_risk_summary(db, 1)
            mock_assess.assert_not_called()  # must NOT recompute risk — reuse existing engine output

        assert result["current_risk_level"] == "medium"
        assert result["current_risk_score"] == 0.35

    def test_falls_back_to_engine_when_no_current_record(self, mock_student):
        from app.models.models import Student
        from app.models.sprint4_models import AcademicRiskRecord
        from app.services.module1_academic_intelligence import AcademicIntelligenceService

        computed = MagicMock()
        computed.risk_level = "low"
        computed.risk_score = 0.05
        computed.risk_factors = []
        computed.recommendations = ["Continue current academic trajectory"]

        db = MagicMock()
        db.query.side_effect = make_query_router({
            Student: [mock_student],
            AcademicRiskRecord: [],
        })

        with patch(
            "app.services.module1_academic_intelligence.AcademicRiskService.assess_risk",
            return_value=computed,
        ) as mock_assess:
            result = AcademicIntelligenceService.get_risk_summary(db, 1)
            mock_assess.assert_called_once()

        assert result["current_risk_level"] == "low"


# ─────────────────────────────────────────────────────────────────────────────
# ACADEMIC SUMMARY (composition)
# ─────────────────────────────────────────────────────────────────────────────

class TestAcademicSummary:
    def test_summary_composes_without_error(self, mock_student):
        from app.models.models import Student, Course
        from app.models.academic_models import StudentCourseAttempt, StudentTermGPA, AcademicTerm
        from app.models.sprint4_models import (
            DegreeProgressSnapshot, GraduationEligibilityRecord, AcademicRiskRecord,
            AcademicStatusHistory,
        )
        from app.services.module1_academic_intelligence import AcademicIntelligenceService

        progress = MagicMock()
        progress.completion_percentage = 67.0
        progress.earned_credits = 90
        progress.remaining_credits = 44
        progress.missing_core_courses = []
        progress.category_breakdown = {}

        elig = MagicMock()
        elig.eligibility_status = "not_eligible"
        elig.missing_requirements = ["Credit hours: need 134, have 90"]

        risk = MagicMock()
        risk.risk_level = "low"
        risk.risk_score = 0.1
        risk.risk_factors = []
        risk.recommendations = ["Continue current academic trajectory"]

        db = MagicMock()
        db.query.side_effect = make_query_router({
            Student: [mock_student],
            StudentCourseAttempt: [],
            StudentTermGPA: [],
            AcademicTerm: [],
            DegreeProgressSnapshot: [progress],
            GraduationEligibilityRecord: [elig],
            AcademicRiskRecord: [risk],
            AcademicStatusHistory: [],
            Course: [],
        })

        with patch("app.services.module1_academic_intelligence.AcademicStandingService.determine_standing",
                   return_value="active"):
            result = AcademicIntelligenceService.get_academic_summary(db, 1)

        assert result["student_id"] == 1
        assert result["academic_standing"] == "active"
        assert result["degree_progress_pct"] == 67.0
        assert result["current_risk_level"] == "low"
