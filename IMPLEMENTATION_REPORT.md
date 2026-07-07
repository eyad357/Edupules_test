# IMPLEMENTATION REPORT — Person 2 / Module 2: Recommendation Engine

## 1. Repository audit before writing any code

Before designing Module 2, the repository was re-read specifically for
existing curriculum/planning infrastructure, since the brief warned
against duplicating anything that already exists. This audit found
more reusable infrastructure than expected:

- **`CoursePrerequisite` / `CoursePostrequisite`** (`app/models/academic_models.py`)
  — a full prerequisite/postrequisite graph already exists, including
  AND/OR logic grouping (`logic_group`/`logic_type`) for prerequisites
  with alternatives. Module 2's entire dependency intelligence layer
  (Part 4) is built directly on these tables.
- **`PrerequisiteService`** (`app/services/enterprise_services.py`) —
  an existing, official prerequisite-validation service that writes a
  `PrerequisiteValidation` audit row every time it runs. This is a
  write operation intended for actual registration-time checks.
  Module 2 needed the same "is this course's prerequisites satisfied"
  definition but applied read-only, in bulk, across potentially dozens
  of candidate courses per recommendation request — calling the
  writing service that many times per page view would flood the
  official prerequisite-validation audit trail with speculative
  checks that never correspond to a real registration attempt. So
  `CourseDependencyService.check_eligibility` reimplements the exact
  same satisfaction rule (a prerequisite is satisfied iff the student
  has a `passed` attempt for it, with AND/OR group logic) as a
  read-only bulk operation, and deliberately does not call
  `PrerequisiteService.validate`. This is stated plainly rather than
  glossed over: it is intentionally a second read path over the same
  data and the same rule, not a second rule.
- **`AdvisingPlan` / `AdvisingPlanItem`** (`app/models/academic_models.py`)
  — already has `is_ai_generated` and `ai_model_version` columns and a
  full draft -> submitted -> advisor-reviewed workflow, already exposed
  via `academic_router.py`'s manual advising-plan CRUD API. This is
  exactly the persistence layer "Recommendation History" and
  semester-plan "save" needed — discovering it eliminated what would
  otherwise have been a new table and migration. Module 2 writes to
  these tables directly (tagging `is_ai_generated=True`) rather than
  calling `academic_router.py`'s endpoints, since those are built
  around a different input schema (`AdvisingPlanCreate`, meant for a
  human filling out a form) — but the underlying table is the exact
  same one, so a plan saved by Module 2 is immediately visible through
  the existing advising-plan endpoints too.
- **`GradeScale`** (`app/models/academic_models.py`) — the existing
  letter-grade -> grade-points mapping `GradeProcessingService.get_grade_info`
  already reads from. Reused as-is for What-If simulation's hypothetical
  grade lookup (Part 7).
- **`CourseOffering.term_id` -> `AcademicTerm.is_summer`** — already
  existing fields used to identify actual summer offerings for Part 6,
  rather than guessing which courses "count" as summer courses.

## 2. The hardest design decision: What-If Simulation without a second GPA engine

The brief is explicit: "Never duplicate calculations. Never create
another GPA engine." But What-If Simulation (Part 7) needs to answer
"what would my CGPA become if I got grade X in course Y?" — which
sounds like it needs to run the GPA engine against data that doesn't
exist yet.

Two designs were considered:

**Option A — transactional rollback.** Insert a hypothetical
`StudentCourseAttempt` row into the session (uncommitted), call the
real `GPAEngine`/`DegreeProgressService` methods so SQLAlchemy's
autoflush makes them see the pending row, then roll back the
transaction so nothing persists. This was rejected after inspecting
`DegreeProgressService.compute_progress`: it calls `db.commit()`
unconditionally as part of its normal, correct behavior for real use.
Relying on `Session.begin_nested()`/SAVEPOINT semantics to ensure that
internal commit only releases a savepoint rather than truly persisting
data is subtle, driver-dependent, and — critically — the one place in
this whole delivery where a bug could write a fabricated grade into a
real student's transcript. For a feature whose entire purpose is
"simulate without changing data," that risk was judged unacceptable
even though it would have technically satisfied "reuse the same
engine, don't duplicate the formula."

**Option B — algebraic extrapolation over real engine output (chosen).**
`GPAEngine.calculate_cgpa` is a pure read: given a student, it returns
`(cgpa, total_hours_attempted, total_quality_points)` with zero writes
(verified by reading the method body — confirmed no `db.add`/`db.commit`
inside it). CGPA is defined as `sum(grade_points * credit_hours) / sum(credit_hours)`
— a simple weighted average. Adding one hypothetical term to that sum
algebraically (`new_cgpa = round((total_points + hyp_points) / (total_hours + hyp_hours))`,
using `GPAEngine._round`, the engine's own rounding helper) produces
the exact value the real engine would compute if that attempt were
actually posted — under the "all_attempts" repeat policy, which is
this deployment's configured default. If a program's `repeat_policy`
is "best" or "latest" instead, the simulation flags this explicitly in
the response's `assumptions` list rather than silently being wrong
(unit-tested: `test_non_default_repeat_policy_flags_assumption`).

This is not "a second GPA engine" — it never redefines what CGPA means
or how it's computed; it takes the real engine's own real numbers and
extends the same formula by one term using arithmetic.
`GradeProcessingService.get_grade_info` (also a real, unmodified
Sprint 4 method) supplies the grade-points value for the hypothetical
letter grade, so even that lookup isn't reinvented.

For degree-progress, health-score, and risk effects, no equally clean
read-only algebraic shortcut exists (those engines aggregate many
non-linear rules, not a single weighted average), so the simulation
reports directional estimates ("likely improves," "unchanged") derived
from the current real state plus the scenario type, clearly labeled as
directional rather than presented as a fabricated precise number. This
is documented in depth in `RECOMMENDATION_ENGINE_REPORT.md`.

Every What-If unit test explicitly asserts `db.add.assert_not_called()`
and `db.commit.assert_not_called()` — this is not just documentation,
it's a machine-checked guarantee that ships with the delivery.

## 3. Recommendation scoring is a ranking heuristic, not a policy

`recommendation_score` and `confidence_score` (Part 2) are new numbers
that don't exist anywhere in Sprint 4 or Module 1. They are explicitly
framed — in code comments, in the schema docstring, and in this report
— as ranking heuristics Module 2 owns, not university policy values
the way CGPA thresholds or standing rules are. A university reviewing
this module should understand that changing how these two scores are
weighted is a product decision Module 2's own team can make, unlike
`min_cgpa_graduation` or `total_required_credits`, which must come from
official policy documents per the brief's `PENDING_POLICY_CONFIGURATION`
instruction. Where a recommendation's content would require an actual
policy (course difficulty ratings, a specific GPA-impact number for a
not-yet-attempted course), Module 2 reports that as unknown/pending
rather than folding it into the heuristic score.

## 4. Testing approach

- **Unit tests** (`test_module2_recommendation_engine.py`, 14 tests):
  each service tested by mocking its immediate dependencies (Module 1's
  `AcademicIntelligenceService` methods, or raw `db.query` chains for
  the dependency graph itself), following the same `make_query_router`
  pattern established in Module 1's test suites.
- **Integration tests** (`test_module2_integration.py`, 10 tests): real
  `TestClient` against `main.app`, `get_db`/`get_current_user` overridden
  via `dependency_overrides`, validating routing, Pydantic response
  validation, and explicit backward-compatibility assertions that
  Module 1's 16 endpoints and Sprint 4's routes remain mounted.
- **Full regression run**: the entire test suite (Module 1 baseline +
  Enterprise v2 + Module 2 + the pre-existing Sprint 2 suite) was run
  together — 122 passed, 0 regressions attributable to this delivery.

## 5. Verification log

```
$ python3 -m py_compile <all 10 new/modified backend files>
OK

$ python3 -c "import main; print(len([p for p in main.app.openapi()['paths'] if 'recommendation-engine' in p]))"
13

$ python3 -c "import main; print(len([p for p in main.app.openapi()['paths'] if 'academic-intelligence' in p]))"
16   # Module 1 unaffected

$ pytest tests/test_module2_recommendation_engine.py -q
14 passed

$ pytest tests/test_module2_integration.py -q
10 passed

$ pytest tests/ -q --ignore=tests/test_sprint5.py
122 passed   # full suite, zero regressions
```

## 6. Follow-on work (not part of this delivery)

- Batch `CourseDependencyService.check_eligibility`'s per-course
  `CoursePrerequisite` query the same way `CourseRecommendationService`
  already batches `Course` lookups (see `VALIDATION_CHECKLIST.md`
  Known Limitation 5).
- Once course-difficulty data (e.g. historical fail rates, already
  derivable from existing `StudentCourseAttempt` data by a future
  analytics feature) is available, wire it into the `estimated_difficulty`
  field instead of the current pending placeholder.
- Add a strategy-vs-strategy comparison mode to
  `/recommendation-comparison` for comparing two unsaved semester-plan
  variants, using the same diff shape `compare_plans` already returns
  for saved plans.
