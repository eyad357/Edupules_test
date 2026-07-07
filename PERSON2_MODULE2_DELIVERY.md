# PERSON 2 — MODULE 2 DELIVERY: Recommendation Engine

## Summary

Module 2 is an evidence-based, explainable Recommendation Engine built
entirely as a composition layer over Module 1 and Sprint 4. It adds no
second GPA/CGPA engine, no second degree-progress engine, and no
duplicated academic-standing or risk logic — every recommendation
traces back to data already computed by an existing engine or to a
prerequisite graph already stored in the curriculum tables.

## What was built, mapped to the spec

**Part 1 — Course Recommendation Engine.** `CourseRecommendationService`
produces retake, graduation-optimization, prerequisite-unlock, and
elective recommendations, each ranked and explained. Best/postponed/
repeat-first/required/elective distinctions come directly from
`CourseDependencyService`'s eligibility check plus Module 1's
`course_analysis`/`graduation_progress` outputs — nothing invented.

**Part 2 — Priority Engine.** Every recommendation carries priority
(critical/high/medium/low), a 0-100 recommendation score, a 0-100
confidence score, reason, evidence, expected benefits, possible risks,
estimated difficulty, prerequisite status, dependency analysis,
graduation impact, expected GPA/CGPA impact, credit-hour impact, and
semester-load impact. Difficulty is honestly reported as a pending
placeholder where no course-difficulty data source exists in this
deployment (see Known Limitations).

**Part 3 — Recommendation Types.** All ten categories from the spec
are represented across the recommendation, risk-advisory, and
semester-planning outputs (graduation optimization, GPA improvement
via risk/health-score linkage, risk reduction, credit optimization via
semester-planning caps, prerequisite unlock, schedule optimization via
semester-plan strategies, summer recommendation, retake recommendation,
elective recommendation, strategic recommendation via roadmap variants).

**Part 4 — Dependency Intelligence.** `CourseDependencyService` builds
the full graph from the existing `CoursePrerequisite`/
`CoursePostrequisite` tables: unlocked courses, blocked courses with
missing-prerequisite detail, a bottleneck ranking (courses unlocking
the most future courses), a critical path (longest remaining-course
chain), and hidden (transitive) dependency detection.

**Part 5 — Academic Roadmap.** `AcademicRoadmapService` projects
remaining semesters in three variants (fast_track/balanced/low_risk),
each a pacing assumption over the same real `credits_remaining` from
`DegreeProgressService`, with milestones and critical checkpoints.

**Part 6 — Summer Planning.** `SummerPlanningService` filters the same
core recommendation list to courses with an open `CourseOffering` in a
term flagged `is_summer=True`, capped at a configurable summer credit
limit.

**Part 7 — What-If Simulation.** `WhatIfSimulationService` supports
register/fail/repeat/withdraw/credit-load scenarios with a strict
no-write guarantee — verified by a unit test asserting zero
`db.add`/`db.commit` calls occur during simulation. CGPA projection is
an exact algebraic extension of `GPAEngine.calculate_cgpa`'s own real
totals; see `RECOMMENDATION_ENGINE_REPORT.md` for why this design was
chosen over a transactional-rollback approach.

**Part 8 — Explainable Recommendations.** Every recommendation
includes reason, evidence, dependencies, priority reasoning (via
score/priority fields), expected benefits, possible drawbacks, and —
for what-if results — explicit assumptions where a program's policy
diverges from the deployment default. No endpoint returns a bare
number with no explanation.

**Part 9 — Policy Engine.** `Module2RulesConfigService` follows the
same pattern as Module 1's `Module1RulesConfigService`: reads the
existing `AcademicRulesConfig` table under a new key namespace,
falling back to `PENDING_POLICY_CONFIGURATION` for anything not
explicitly configured. No university rule is invented.

**Part 10 — Enterprise APIs.** All 10 requested API categories are
covered by the 13 endpoints listed in `APPLY_INSTRUCTIONS.md`.

## What was deliberately NOT built

- A second GPA/CGPA engine, degree-progress engine, standing engine, or
  risk engine
- A second prerequisite-validation/audit system (dependency checks
  reuse the same table/definition as the existing `PrerequisiteService`,
  read-only, without touching its audit trail — see
  `IMPLEMENTATION_REPORT.md`)
- A new "recommendation log" table — recommendation history/comparison
  read and write through the already-existing `AdvisingPlan` model
- Any actual database write during what-if simulation
- Any AI/ML model — every recommendation and insight is a deterministic
  rule over existing data

## Verification performed before packaging

- `py_compile` on every new/modified file
- Full `main.app` import with both Module 1 and Module 2 routers
  mounted; confirmed 13 Module 2 paths + 16 Module 1 paths in
  `app.openapi()`, with zero missing endpoint descriptions
- `pytest tests/test_module2_recommendation_engine.py` -> 14 passed
- `pytest tests/test_module2_integration.py` -> 10 passed (including a
  live-app assertion that Module 1's 16 endpoints and Sprint 4's
  routes are still mounted)
- Full regression run of the entire test suite (Module 1 + Module 2 +
  Sprint 2) -> 122 passed, 0 regressions
- Extracted the actual tarball into a byte-exact fresh clone and
  re-ran the full verification from scratch (see
  `INTEGRATION_TEST_REPORT.md`)
