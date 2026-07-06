"""
Edupules — Person 2 / Module 1: Student Academic Intelligence
================================================================
PURE COMPOSITION LAYER.

This service does NOT reimplement any GPA, CGPA, degree-progress,
graduation-eligibility, honors, or risk logic. It reads results that
were already computed and persisted by the existing Sprint 4 engines
(app.services.sprint4_services) and Enterprise repositories
(app.repositories.enterprise_repositories), and assembles them into
the aggregate "Academic Intelligence" views required by Module 1.

Where a value depends on a policy that the existing engine does not
expose (e.g. Major GPA, which the current GPAEngine does not compute
because no major-scoped course mapping has been supplied), the field
is returned as the literal string "PENDING_POLICY_CONFIGURATION"
instead of being invented.

Do not add GPA math here. If a number changes, it must change inside
the Sprint 4 engine, not in this file.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Dict, List, Optional

from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.models.models import Student, Course
from app.models.academic_models import (
    AcademicTerm, AcademicProgram, AcademicTrack,
    StudentCourseAttempt, StudentTermGPA, GraduationRequirement,
)
from app.models.sprint4_models import (
    AcademicRulesConfig, AcademicTimelineEvent, AcademicStatusHistory,
    DegreeProgressSnapshot, GraduationEligibilityRecord, HonorsRecord,
    AcademicRiskRecord, RegistrarNote,
)
from app.services.sprint4_services import (
    RulesConfigService,
    AcademicStandingService,
    DegreeProgressService,
    GraduationEligibilityService,
    AcademicRiskService,
)

# Enterprise (transfer credit / exemption) — optional; module degrades
# gracefully if the enterprise tables are not present in a given deployment.
try:
    from app.models.enterprise_models import (
        TransferCredit, AcademicExemption,
        TransferCreditStatusEnum, ExemptionStatusEnum,
    )
    from app.repositories.enterprise_repositories import (
        TransferCreditRepository, ExemptionRepository,
    )
    _ENTERPRISE_AVAILABLE = True
except Exception:  # pragma: no cover - defensive import guard
    _ENTERPRISE_AVAILABLE = False

PENDING = "PENDING_POLICY_CONFIGURATION"


def _f(v: Any, default: float = 0.0) -> float:
    if v is None:
        return default
    return float(v)


def _get_student_or_raise(db: Session, student_id: int) -> Student:
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise ValueError(f"Student {student_id} not found")
    return student


class AcademicIntelligenceService:
    """
    Module 1 — Student Academic Intelligence.
    Every method below reads from existing tables/engines only.
    """

    # ── Academic Performance ────────────────────────────────────────────
    @classmethod
    def get_academic_performance(cls, db: Session, student_id: int) -> Dict[str, Any]:
        student = _get_student_or_raise(db, student_id)

        latest_term_gpa = (
            db.query(StudentTermGPA)
            .filter(StudentTermGPA.student_id == student_id, StudentTermGPA.finalized == True)
            .order_by(desc(StudentTermGPA.term_id))
            .first()
        )

        return {
            "gpa": _f(student.cgpa),
            "cgpa": _f(student.cgpa),
            "semester_gpa": _f(latest_term_gpa.term_gpa) if latest_term_gpa else None,
            "semester_gpa_term_id": latest_term_gpa.term_id if latest_term_gpa else None,
            # The existing GPAEngine does not currently scope quality points by
            # major/program-specific course subsets, so this cannot be derived
            # without inventing a rule. Surfaced as pending rather than guessed.
            "major_gpa": PENDING,
        }

    # ── Credit Analysis ──────────────────────────────────────────────────
    @classmethod
    def get_credit_analysis(cls, db: Session, student_id: int) -> Dict[str, Any]:
        student = _get_student_or_raise(db, student_id)
        attempts = db.query(StudentCourseAttempt).filter(
            StudentCourseAttempt.student_id == student_id
        ).all()

        earned = sum(a.credit_hours or 0 for a in attempts if a.result == "passed")
        failed = sum(a.credit_hours or 0 for a in attempts if a.result == "failed")
        attempted = sum(a.credit_hours or 0 for a in attempts if a.counts_in_cgpa)

        active_term = db.query(AcademicTerm).filter(AcademicTerm.is_active == True).first()
        registered = 0
        if active_term:
            registered = sum(
                a.credit_hours or 0
                for a in attempts
                if a.term_id == active_term.id and a.result == "in_progress"
            )

        required_credits = RulesConfigService.get_int(db, "total_required_credits", student.program_id) or 134
        remaining = max(0, required_credits - earned)

        transfer_hours = exempted_hours = 0
        if _ENTERPRISE_AVAILABLE:
            transfer_hours = sum(
                (t.target_credit_hours or t.source_credit_hours or 0)
                for t in TransferCreditRepository(db).get_approved_for_student(student_id)
            )
            for e in ExemptionRepository(db).get_approved(student_id):
                if e.course_id:
                    c = db.query(Course).filter(Course.id == e.course_id).first()
                    exempted_hours += (c.credits or 0) if c else 0

        return {
            "earned_credit_hours": earned,
            "registered_credit_hours": registered,
            "attempted_credit_hours": attempted,
            "remaining_credit_hours": remaining,
            "transfer_credit_hours": transfer_hours,
            "exempted_credit_hours": exempted_hours,
            "failed_credit_hours": failed,
            "required_credit_hours": required_credits,
        }

    # ── Course Analysis ──────────────────────────────────────────────────
    @classmethod
    def get_course_analysis(cls, db: Session, student_id: int) -> Dict[str, Any]:
        _get_student_or_raise(db, student_id)
        attempts = (
            db.query(StudentCourseAttempt)
            .filter(StudentCourseAttempt.student_id == student_id)
            .order_by(StudentCourseAttempt.course_id, StudentCourseAttempt.attempt_number)
            .all()
        )

        # Perf: one batched Course lookup instead of one query per attempt
        # (previously O(n) queries for n attempts — now O(1) regardless of
        # attempt count). Extended in v2 to also cover exemption course_ids
        # so the whole method issues a single Course query total.
        course_ids = {a.course_id for a in attempts if a.course_id}
        courses_by_id: Dict[int, Course] = {}

        def _brief(a: StudentCourseAttempt) -> Dict[str, Any]:
            c = courses_by_id.get(a.course_id)
            return {
                "attempt_id": a.id,
                "course_code": c.code if c else None,
                "course_name": c.name if c else None,
                "term_id": a.term_id,
                "attempt_number": a.attempt_number,
                "letter_grade": a.letter_grade,
                "grade_points": _f(a.grade_points),
                "credit_hours": a.credit_hours,
                "result": a.result,
                "is_improvement_attempt": a.is_improvement_attempt,
            }

        by_course: Dict[int, List[StudentCourseAttempt]] = {}
        for a in attempts:
            by_course.setdefault(a.course_id, []).append(a)

        transferred: List[Dict[str, Any]] = []
        exempted_raw = []
        if _ENTERPRISE_AVAILABLE:
            exempted_raw = ExemptionRepository(db).get_approved(student_id)
            course_ids |= {e.course_id for e in exempted_raw if e.course_id}

        if course_ids:
            for c in db.query(Course).filter(Course.id.in_(course_ids)).all():
                courses_by_id[c.id] = c

        completed = [_brief(a) for a in attempts if a.result == "passed"]
        failed = [_brief(a) for a in attempts if a.result == "failed"]
        withdrawn = [_brief(a) for a in attempts if a.result == "withdrawn"]
        incomplete = [_brief(a) for a in attempts if a.result == "incomplete"]
        pending_grades = [_brief(a) for a in attempts if a.result == "in_progress"]
        currently_registered = pending_grades  # same underlying state today
        repeated = [_brief(a) for cid, lst in by_course.items() if len(lst) > 1 for a in lst]

        latest_attempts = []
        best_attempts = []
        for cid, lst in by_course.items():
            latest = max(lst, key=lambda x: x.attempt_number)
            latest_attempts.append(_brief(latest))
            graded = [a for a in lst if a.grade_points is not None]
            if graded:
                best = max(graded, key=lambda x: float(x.grade_points))
                best_attempts.append(_brief(best))

        exempted: List[Dict[str, Any]] = []
        if _ENTERPRISE_AVAILABLE:
            for t in TransferCreditRepository(db).get_approved_for_student(student_id):
                transferred.append({
                    "id": t.id,
                    "source_course_name": t.source_course_name,
                    "source_institution": t.source_institution,
                    "mapped_course_id": t.target_course_id,
                    "credit_hours_awarded": t.target_credit_hours or t.source_credit_hours,
                    "status": t.status.value if hasattr(t.status, "value") else t.status,
                })
            for e in exempted_raw:
                c = courses_by_id.get(e.course_id) if e.course_id else None
                exempted.append({
                    "id": e.id,
                    "exemption_type": e.exemption_type.value if hasattr(e.exemption_type, "value") else e.exemption_type,
                    "requirement_desc": e.requirement_desc,
                    "course_code": c.code if c else e.course_code,
                    "credit_hours": c.credits if c else None,
                })

        return {
            "completed_courses": completed,
            "failed_courses": failed,
            "repeated_courses": repeated,
            "withdrawn_courses": withdrawn,
            "transferred_courses": transferred,
            "exempted_courses": exempted,
            "currently_registered_courses": currently_registered,
            "pending_grades": pending_grades,
            "incomplete_courses": incomplete,
            "latest_attempts": latest_attempts,
            "best_attempts": best_attempts,
        }

    # ── Academic Standing ────────────────────────────────────────────────
    @classmethod
    def get_academic_standing(cls, db: Session, student_id: int) -> Dict[str, Any]:
        student = _get_student_or_raise(db, student_id)

        # Recompute from the same rule source the finalize-term pipeline uses,
        # so this view is always consistent with the stored engine output.
        computed_standing = AcademicStandingService.determine_standing(
            db, student_id, Decimal(str(student.cgpa or 0)), student.program_id
        )

        elig_record = (
            db.query(GraduationEligibilityRecord)
            .filter(
                GraduationEligibilityRecord.student_id == student_id,
                GraduationEligibilityRecord.is_current == True,
            )
            .first()
        )
        graduation_eligible = (
            elig_record.eligibility_status == "eligible" if elig_record
            else student.is_eligible_for_graduation
        )

        history = (
            db.query(AcademicStatusHistory)
            .filter(AcademicStatusHistory.student_id == student_id)
            .order_by(desc(AcademicStatusHistory.occurred_at))
            .limit(10)
            .all()
        )

        return {
            "current_standing": student.academic_standing or computed_standing,
            "computed_standing": computed_standing,
            "graduation_eligible": bool(graduation_eligible),
            "recent_status_history": [
                {
                    "old_status": h.old_status,
                    "new_status": h.new_status,
                    "cgpa_at_change": _f(h.cgpa_at_change),
                    "term_gpa_at_change": _f(h.term_gpa_at_change),
                    "occurred_at": h.occurred_at,
                    "reason": h.reason,
                }
                for h in history
            ],
        }

    # ── Graduation Progress ──────────────────────────────────────────────
    @classmethod
    def get_graduation_progress(cls, db: Session, student_id: int) -> Dict[str, Any]:
        student = _get_student_or_raise(db, student_id)

        snap = (
            db.query(DegreeProgressSnapshot)
            .filter(DegreeProgressSnapshot.student_id == student_id)
            .order_by(desc(DegreeProgressSnapshot.version))
            .first()
        )
        if not snap:
            snap = DegreeProgressService.compute_progress(db, student_id)

        elig = (
            db.query(GraduationEligibilityRecord)
            .filter(
                GraduationEligibilityRecord.student_id == student_id,
                GraduationEligibilityRecord.is_current == True,
            )
            .first()
        )
        if not elig:
            elig = GraduationEligibilityService.evaluate(db, student_id)

        cat = snap.category_breakdown or {}
        electives_remaining = sum(
            v.get("remaining", 0) for k, v in cat.items() if "elective" in k
        )
        dept_remaining = {
            k: v.get("remaining", 0)
            for k, v in cat.items()
            if k not in ("core", "graduation_project", "field_training") and "elective" not in k
        }

        return {
            "degree_progress_pct": _f(snap.completion_percentage),
            "credits_completed": snap.earned_credits,
            "credits_remaining": snap.remaining_credits,
            "mandatory_courses_remaining": len(snap.missing_core_courses or []),
            "electives_remaining_credits": electives_remaining,
            "department_requirements_remaining": dept_remaining,
            "graduation_eligibility_status": elig.eligibility_status,
            "missing_requirements": elig.missing_requirements,
            "category_breakdown": cat,
        }

    # ── Semester Intelligence ────────────────────────────────────────────
    @classmethod
    def get_semester_intelligence(cls, db: Session, student_id: int) -> List[Dict[str, Any]]:
        _get_student_or_raise(db, student_id)
        term_gpas = (
            db.query(StudentTermGPA)
            .filter(StudentTermGPA.student_id == student_id)
            .order_by(StudentTermGPA.term_id)
            .all()
        )

        result = []
        prev_gpa: Optional[float] = None
        for rec in term_gpas:
            term = db.query(AcademicTerm).filter(AcademicTerm.id == rec.term_id).first()
            attempts = (
                db.query(StudentCourseAttempt)
                .filter(
                    StudentCourseAttempt.student_id == student_id,
                    StudentCourseAttempt.term_id == rec.term_id,
                )
                .all()
            )
            withdrawn_count = sum(1 for a in attempts if a.result == "withdrawn")
            repeated_count = sum(1 for a in attempts if a.attempt_number > 1)
            failed_hours = sum(a.credit_hours or 0 for a in attempts if a.result == "failed")

            gpa_now = _f(rec.term_gpa)
            if prev_gpa is None:
                trend = "baseline"
            elif gpa_now > prev_gpa:
                trend = "improving"
            elif gpa_now < prev_gpa:
                trend = "declining"
            else:
                trend = "stable"
            prev_gpa = gpa_now

            result.append({
                "term_id": rec.term_id,
                "term_code": term.code if term else None,
                "term_name": term.name if term else None,
                "semester_gpa": gpa_now,
                "registered_hours": rec.term_credit_hours_attempted,
                "earned_hours": rec.term_credit_hours_earned,
                "failed_hours": failed_hours,
                "withdrawn_courses_count": withdrawn_count,
                "repeated_courses_count": repeated_count,
                "academic_standing": rec.academic_standing,
                "trend": trend,
            })
        return result

    # ── Academic Timeline Summary ────────────────────────────────────────
    @classmethod
    def get_academic_timeline_summary(cls, db: Session, student_id: int, limit: int = 100, offset: int = 0) -> Dict[str, Any]:
        _get_student_or_raise(db, student_id)
        events = (
            db.query(AcademicTimelineEvent)
            .filter(AcademicTimelineEvent.student_id == student_id)
            .order_by(desc(AcademicTimelineEvent.occurred_at))
            .offset(offset)
            .limit(limit)
            .all()
        )
        notes = (
            db.query(RegistrarNote)
            .filter(RegistrarNote.student_id == student_id)
            .order_by(desc(RegistrarNote.created_at))
            .limit(20)
            .all()
        )

        timeline = [
            {
                "event_type": e.event_type,
                "title": e.title,
                "description": e.description,
                "term_id": e.term_id,
                "occurred_at": e.occurred_at,
                "payload": e.payload,
            }
            for e in events
        ]
        registrar_actions = [
            {
                "note_type": n.note_type,
                "title": n.title,
                "created_at": n.created_at,
                "is_private": n.is_private,
            }
            for n in notes
        ]
        return {
            "timeline": timeline,
            "registrar_actions": registrar_actions,
            "total_events": len(timeline),
        }

    # ── Academic Statistics ───────────────────────────────────────────────
    @classmethod
    def get_academic_statistics(cls, db: Session, student_id: int) -> Dict[str, Any]:
        _get_student_or_raise(db, student_id)
        term_gpas = (
            db.query(StudentTermGPA)
            .filter(StudentTermGPA.student_id == student_id, StudentTermGPA.finalized == True)
            .all()
        )
        attempts = db.query(StudentCourseAttempt).filter(
            StudentCourseAttempt.student_id == student_id
        ).all()

        gpas = [_f(r.term_gpa) for r in term_gpas]
        total_attempts = len(attempts)
        passed = sum(1 for a in attempts if a.result == "passed")
        failed = sum(1 for a in attempts if a.result == "failed")
        graded_attempts = sum(1 for a in attempts if a.result in ("passed", "failed"))

        return {
            "highest_semester_gpa": max(gpas) if gpas else None,
            "lowest_semester_gpa": min(gpas) if gpas else None,
            "average_semester_gpa": round(sum(gpas) / len(gpas), 3) if gpas else None,
            "total_attempts": total_attempts,
            "total_passed_courses": passed,
            "total_failed_courses": failed,
            "pass_rate": round(passed / graded_attempts, 4) if graded_attempts else None,
            "failure_rate": round(failed / graded_attempts, 4) if graded_attempts else None,
            "course_success_ratio": round(passed / total_attempts, 4) if total_attempts else None,
        }

    # ── Risk Summary ──────────────────────────────────────────────────────
    @classmethod
    def get_risk_summary(cls, db: Session, student_id: int) -> Dict[str, Any]:
        _get_student_or_raise(db, student_id)
        current = (
            db.query(AcademicRiskRecord)
            .filter(AcademicRiskRecord.student_id == student_id, AcademicRiskRecord.is_current == True)
            .first()
        )
        if not current:
            current = AcademicRiskService.assess_risk(db, student_id)

        history = (
            db.query(AcademicRiskRecord)
            .filter(AcademicRiskRecord.student_id == student_id)
            .order_by(AcademicRiskRecord.assessed_at)
            .all()
        )
        scores = [_f(h.risk_score) for h in history]
        improvement_trend = None
        if len(scores) >= 2:
            improvement_trend = "improving" if scores[-1] < scores[-2] else (
                "worsening" if scores[-1] > scores[-2] else "stable"
            )

        return {
            "current_risk_level": current.risk_level,
            "current_risk_score": _f(current.risk_score),
            "risk_factors": current.risk_factors,
            "recommendations": current.recommendations,
            "historical_risk": [
                {"assessed_at": h.assessed_at, "risk_level": h.risk_level, "risk_score": _f(h.risk_score)}
                for h in history
            ],
            "improvement_trend": improvement_trend,
        }

    # ── Full Profile (composition of everything above) ───────────────────
    @classmethod
    def get_full_academic_profile(cls, db: Session, student_id: int) -> Dict[str, Any]:
        student = _get_student_or_raise(db, student_id)
        prog = db.query(AcademicProgram).filter(AcademicProgram.id == student.program_id).first() \
            if student.program_id else None
        track = db.query(AcademicTrack).filter(AcademicTrack.id == student.track_id).first() \
            if student.track_id else None

        return {
            "student_id": student_id,
            "student_number": student.student_number,
            "program": prog.name if prog else None,
            "track": track.name if track else None,
            "academic_performance": cls.get_academic_performance(db, student_id),
            "credit_analysis": cls.get_credit_analysis(db, student_id),
            "course_analysis": cls.get_course_analysis(db, student_id),
            "academic_standing": cls.get_academic_standing(db, student_id),
            "graduation_progress": cls.get_graduation_progress(db, student_id),
            "semester_intelligence": cls.get_semester_intelligence(db, student_id),
            "academic_statistics": cls.get_academic_statistics(db, student_id),
            "risk_summary": cls.get_risk_summary(db, student_id),
        }

    @classmethod
    def get_academic_summary(cls, db: Session, student_id: int) -> Dict[str, Any]:
        """A condensed, dashboard-friendly subset of the full profile."""
        student = _get_student_or_raise(db, student_id)
        performance = cls.get_academic_performance(db, student_id)
        standing = cls.get_academic_standing(db, student_id)
        progress = cls.get_graduation_progress(db, student_id)
        risk = cls.get_risk_summary(db, student_id)

        return {
            "student_id": student_id,
            "cgpa": performance["cgpa"],
            "semester_gpa": performance["semester_gpa"],
            "academic_standing": standing["current_standing"],
            "graduation_eligible": standing["graduation_eligible"],
            "degree_progress_pct": progress["degree_progress_pct"],
            "credits_remaining": progress["credits_remaining"],
            "current_risk_level": risk["current_risk_level"],
        }
