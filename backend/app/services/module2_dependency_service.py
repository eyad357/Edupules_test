"""
Edupules — Person 2 / Module 2: Course Dependency Intelligence
=================================================================
Reuses the existing `CoursePrerequisite` / `CoursePostrequisite` tables
(Sprint 1 curriculum data) and the existing `CourseAttemptRepository`
(Sprint 4 repository layer) to build a prerequisite/dependency graph
for a student.

Relationship to the existing `PrerequisiteService` (app/services/
enterprise_services.py): that service performs an official, persisted
prerequisite check at registration time (writes a
`PrerequisiteValidation` audit row). This engine performs the same
prerequisite-satisfaction definition (a course's prerequisites are
satisfied when the student has a `passed` attempt for each hard
prerequisite) but read-only and in bulk, for planning purposes across
potentially dozens of candidate courses at once. It intentionally does
not call the writing service, so recommendation/roadmap page views
don't flood the `prerequisite_validations` audit table with speculative
checks — that table remains solely for actual registration-time
validation, which is unchanged and untouched.

No GPA, CGPA, or degree-progress math lives here — only prerequisite
graph traversal.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set

from sqlalchemy.orm import Session

from app.models.models import Student, Course
from app.models.academic_models import CoursePrerequisite, CoursePostrequisite
from app.repositories.sprint4_repositories import CourseAttemptRepository


class CourseDependencyService:

    @classmethod
    def _passed_course_ids(cls, db: Session, student_id: int) -> Set[int]:
        return {a.course_id for a in CourseAttemptRepository(db).get_passed(student_id)}

    @classmethod
    def _prereq_map(cls, db: Session, course_ids: Optional[List[int]] = None) -> Dict[int, List[CoursePrerequisite]]:
        q = db.query(CoursePrerequisite)
        if course_ids:
            q = q.filter(CoursePrerequisite.course_id.in_(course_ids))
        rows = q.all()
        out: Dict[int, List[CoursePrerequisite]] = {}
        for r in rows:
            out.setdefault(r.course_id, []).append(r)
        return out

    @classmethod
    def _postreq_map(cls, db: Session, course_ids: Optional[List[int]] = None) -> Dict[int, List[CoursePostrequisite]]:
        q = db.query(CoursePostrequisite)
        if course_ids:
            q = q.filter(CoursePostrequisite.course_id.in_(course_ids))
        rows = q.all()
        out: Dict[int, List[CoursePostrequisite]] = {}
        for r in rows:
            out.setdefault(r.course_id, []).append(r)
        return out

    @classmethod
    def check_eligibility(cls, db: Session, student_id: int, course_id: int,
                           passed_ids: Optional[Set[int]] = None) -> Dict[str, Any]:
        """
        Read-only prerequisite check for one course, using the same
        satisfaction definition as PrerequisiteService.validate
        (prerequisite satisfied <=> student has a passed attempt for it).
        Honors logic_group/logic_type (AND/OR) already present on
        CoursePrerequisite rows.
        """
        if passed_ids is None:
            passed_ids = cls._passed_course_ids(db, student_id)

        prereqs = db.query(CoursePrerequisite).filter(CoursePrerequisite.course_id == course_id).all()
        if not prereqs:
            return {"is_eligible": True, "missing": [], "satisfied": []}

        groups: Dict[int, List[CoursePrerequisite]] = {}
        for p in prereqs:
            groups.setdefault(p.logic_group or 1, []).append(p)

        missing: List[Dict[str, Any]] = []
        satisfied: List[Dict[str, Any]] = []
        group_results = []
        for _, members in groups.items():
            logic_type = (members[0].logic_type or "AND").upper()
            member_satisfied = [m.prerequisite_id in passed_ids for m in members]
            group_ok = all(member_satisfied) if logic_type == "AND" else any(member_satisfied)
            group_results.append(group_ok)
            for m, ok in zip(members, member_satisfied):
                entry = {"course_id": m.prerequisite_id, "prereq_type": m.prereq_type}
                (satisfied if ok else missing).append(entry)

        return {
            "is_eligible": all(group_results),
            "missing": missing,
            "satisfied": satisfied,
        }

    @classmethod
    def get_dependency_analysis(cls, db: Session, student_id: int) -> Dict[str, Any]:
        student = db.query(Student).filter(Student.id == student_id).first()
        if not student:
            raise ValueError(f"Student {student_id} not found")

        passed_ids = cls._passed_course_ids(db, student_id)

        program_courses = db.query(Course).filter(
            Course.program_id == student.program_id, Course.is_active == True,
        ).all() if student.program_id else db.query(Course).filter(Course.is_active == True).all()

        remaining_courses = [c for c in program_courses if c.id not in passed_ids]
        remaining_ids = [c.id for c in remaining_courses]

        postreq_map = cls._postreq_map(db, [c.id for c in program_courses])

        unlocked: List[Dict[str, Any]] = []
        blocked: List[Dict[str, Any]] = []
        for c in remaining_courses:
            elig = cls.check_eligibility(db, student_id, c.id, passed_ids)
            entry = {
                "course_id": c.id, "course_code": c.code, "course_name": c.name,
                "category": c.category, "credits": c.credits,
            }
            if elig["is_eligible"]:
                unlocked.append(entry)
            else:
                entry["missing_prerequisites"] = elig["missing"]
                blocked.append(entry)

        unlocks_count: Dict[int, int] = {}
        for c in remaining_courses:
            posts = postreq_map.get(c.id, [])
            unlocks_count[c.id] = sum(1 for p in posts if p.postreq_id in remaining_ids)

        bottlenecks = sorted(
            (
                {"course_id": cid, "course_code": next((c.code for c in remaining_courses if c.id == cid), None),
                 "unlocks_count": cnt}
                for cid, cnt in unlocks_count.items() if cnt > 0
            ),
            key=lambda x: x["unlocks_count"], reverse=True,
        )[:10]

        critical_path = cls._critical_path(remaining_courses, postreq_map, remaining_ids)

        return {
            "unlocked_courses": unlocked,
            "blocked_courses": blocked,
            "graduation_bottlenecks": bottlenecks,
            "critical_path": critical_path,
            "hidden_dependencies": cls._hidden_dependencies(db, remaining_courses, passed_ids),
        }

    @staticmethod
    def _critical_path(remaining_courses: List[Course], postreq_map: Dict[int, List[CoursePostrequisite]],
                        remaining_ids: List[int]) -> List[Dict[str, Any]]:
        """
        Longest chain of remaining courses connected by postrequisite edges —
        the sequence most likely to determine minimum time-to-graduation.
        Memoized DFS longest-path over the remaining-course subgraph (the
        curriculum graph is a DAG by construction; cycle prevention is
        already enforced elsewhere, e.g. sprint2_services.PrerequisiteService.detect_cycles).
        """
        by_id = {c.id: c for c in remaining_courses}
        memo: Dict[int, List[int]] = {}

        def longest_from(cid: int, seen: frozenset) -> List[int]:
            if cid in memo:
                return memo[cid]
            if cid in seen:
                return []  # defensive cycle guard
            best: List[int] = []
            for p in postreq_map.get(cid, []):
                if p.postreq_id in by_id:
                    candidate = longest_from(p.postreq_id, seen | {cid})
                    if len(candidate) > len(best):
                        best = candidate
            result = [cid] + best
            memo[cid] = result
            return result

        longest: List[int] = []
        for cid in remaining_ids:
            path = longest_from(cid, frozenset())
            if len(path) > len(longest):
                longest = path

        return [
            {"course_id": cid, "course_code": by_id[cid].code, "course_name": by_id[cid].name}
            for cid in longest if cid in by_id
        ]

    @staticmethod
    def _hidden_dependencies(db: Session, remaining_courses: List[Course], passed_ids: Set[int]) -> List[Dict[str, Any]]:
        """
        Flags remaining courses whose prerequisite chain is more than one
        level deep (i.e. the course has a prerequisite that itself has an
        unmet prerequisite) — easy for a student to miss when only looking
        at a course's direct prerequisites.
        """
        remaining_ids = {c.id for c in remaining_courses}
        prereq_map = CourseDependencyService._prereq_map(db, [c.id for c in remaining_courses])
        hidden = []
        for c in remaining_courses:
            direct = prereq_map.get(c.id, [])
            for p in direct:
                if p.prerequisite_id in remaining_ids:
                    transitive = prereq_map.get(p.prerequisite_id, [])
                    unmet_transitive = [t for t in transitive if t.prerequisite_id not in passed_ids]
                    if unmet_transitive:
                        hidden.append({
                            "course_id": c.id, "course_code": c.code,
                            "depends_on_incomplete_course_id": p.prerequisite_id,
                        })
        return hidden
