# RECOMMENDATION ENGINE REPORT — Person 2 / Module 2

## Purpose of this document

This report explains, in one place, exactly how each recommendation
and simulation number is derived — what data it comes from, what
arithmetic (if any) Module 2 performs on it, and where the line is
between "reused engine output" and "Module 2's own ranking logic." The
brief demanded explainability and zero black-box scoring; this
document is the evidence that requirement was taken seriously.

## 1. How a course recommendation is scored

`CourseRecommendationService` never invents a course's eligibility —
that comes entirely from `CourseDependencyService.check_eligibility`,
which reads the existing `CoursePrerequisite` table and the student's
real passed-course set (via `CourseAttemptRepository.get_passed`, an
existing Sprint 4 repository method). A course is a recommendation
candidate only if it is currently eligible (or, for retakes, was
previously failed).

Once a candidate is identified, its `recommendation_type`, `priority`,
and `recommendation_score` are assigned by simple, auditable rules —
not a trained model, not a weighted formula with opaque coefficients:

| Recommendation type | Trigger | Priority rule | Score formula |
|---|---|---|---|
| retake_recommendation | Course appears in Module 1's course_analysis.failed_courses | critical if attempt_number >= module2_max_attempts_before_critical (configurable, default 2), else high | 90 if critical else 75 (fixed — a failed graduation requirement is always weighted heavily) |
| graduation_optimization | Course is category == "core" and currently unlocked | high if it unlocks >=2 future courses, else medium | min(100, 60 + unlocks_count * 5) |
| prerequisite_unlock | Non-core course, currently unlocked, unlocks >=1 future course | medium if unlocks >=3, else low | min(100, 50 + unlocks_count * 8) |
| elective_recommendation | Elective course, currently unlocked, elective credit still remaining per Module 1's graduation_progress.category_breakdown | low (fixed) | 45 (fixed) |

Every one of these formulas is visible in
`app/services/module2_course_recommendation_service.py` and is
reproduced verbatim in this table — there is no hidden step between
what's in the code and what's in this report. `confidence_score` is a
fixed per-type constant (85/80/70/60) reflecting how directly each
type is grounded in hard data (a real failed attempt is more certain
than "this elective happens to be eligible").

**This scoring is explicitly not a university policy.** It is Module
2's own ranking heuristic, stated as such in code comments and in
`IMPLEMENTATION_REPORT.md` section 3. A university could reasonably
want different weights; that's a product configuration decision, not a
missing academic rule, which is why it is not gated behind
`PENDING_POLICY_CONFIGURATION` the way `module2_max_attempts_before_critical`
(an actual policy-adjacent threshold) is.

## 2. Dependency Intelligence: exact algorithm, not a heuristic

Unlike scoring, the dependency graph itself is not a heuristic — it is
a direct, deterministic read of the curriculum data:

- **Unlocked / blocked**: for every course not yet passed, check every
  CoursePrerequisite row for that course, grouped by logic_group and
  combined by logic_type (AND/OR) exactly as those columns already
  define. A course is "unlocked" iff every AND-group is fully
  satisfied and every OR-group has at least one satisfied member.
- **Bottlenecks**: for each remaining course, count how many of its
  CoursePostrequisite targets are also still remaining for this
  student. Sorted descending, capped at the top 10.
- **Critical path**: a memoized longest-path DFS over the
  remaining-course subgraph connected by postrequisite edges. Since
  the curriculum graph is a DAG by construction (cycle prevention
  already enforced by sprint2_services.PrerequisiteService.detect_cycles
  at curriculum-authoring time), this always terminates; a defensive
  seen set guards against a corrupted graph regardless.
- **Hidden dependencies**: flags a remaining course whose direct
  prerequisite itself has an unmet prerequisite — i.e. a two-hop chain
  the student could easily miss by only checking the course's own
  listed prerequisites.

None of this is configurable or approximate; it is graph traversal
over real, already-curated data.

## 3. Semester planning and roadmap: policy-bound, not invented

Credit-hour caps for the three semester-plan strategies
(aggressive/balanced/conservative) and the three roadmap variants
(fast_track/balanced/low_risk) are read from `Module2RulesConfigService`,
which is backed by the same `AcademicRulesConfig` table Sprint 4's
`RulesConfigService` and Module 1's `Module1RulesConfigService` already
use. The shipped defaults (21/16/12 credits) are placeholders pending
official values, exactly as the brief's Part 9 requires — a university
can override them per-program without any code change, the same way
Module 1's health-score weights are overridden.

The roadmap's estimated_semesters_to_graduation is
ceil(credits_remaining / assumed_pace) — credits_remaining comes
directly from DegreeProgressService's real snapshot (via Module 1);
assumed_pace is the only new input, and it is explicitly labeled a
pacing assumption, not a prediction — the roadmap response includes a
note field saying exactly this, and does not claim to account for
course-offering availability or prerequisite sequencing (that's what
the dependency-analysis endpoint is for).

## 4. What-If Simulation: the no-write guarantee, in detail

See IMPLEMENTATION_REPORT.md section 2 for the design rationale. This
section documents the guarantee itself precisely:

- WhatIfSimulationService.simulate() calls exactly three Sprint 4 /
  Module 1 read methods: GPAEngine.calculate_cgpa (confirmed read-only
  by source inspection), GradeProcessingService.get_grade_info (a
  db.query(...).first() lookup, no writes), and
  AcademicIntelligenceService.get_risk_summary/get_graduation_progress
  (Module 1's own read views, which themselves only call Sprint 4's
  get-or-compute-once fallback — the one place a write could occur is
  that fallback, which is pre-existing Module 1/Sprint 4 behavior
  unrelated to the hypothetical scenario itself, and only fires when a
  student has no risk/progress record at all yet, independent of
  simulation).
- Every unit test for this service (test_module2_recommendation_engine.py,
  TestWhatIfSimulationService) passes a MagicMock() session and
  asserts, after calling simulate(), that db.add.assert_not_called()
  and db.commit.assert_not_called(). This means: if a future code
  change to this service accidentally introduced a write, these tests
  would fail immediately, in CI, before any real database is touched.

### Worked example

Student's real CGPA data (from GPAEngine.calculate_cgpa):
total_hours_attempted = 60, total_quality_points = 180.000, so
current_cgpa = 180/60 = 3.000.

Scenario: register_course, hypothetical_grade="A", credit_hours=3.
GradeProcessingService.get_grade_info(db, "A", program_id) returns
grade_points = 4.00 (a real GradeScale row).

```
hypothetical_points = 4.00 * 3 = 12.000
new_total_points    = 180.000 + 12.000 = 192.000
new_total_hours     = 60 + 3 = 63
projected_cgpa      = round(192.000 / 63) = 3.048
cgpa_delta          = 3.048 - 3.000 = +0.048
```

This is exactly what GPAEngine.calculate_cgpa would return if that
attempt were actually posted and the method were re-run — because it
literally is the same formula, evaluated with one additional real term
computed the same way the engine itself would compute it.

## 5. What Module 2 does NOT claim

- It does not claim to predict an exact graduation date — only an
  estimated number of remaining semesters under a pacing assumption
  (see section 3).
- It does not claim numeric health-score or risk-score deltas for
  what-if scenarios — only direction, and only after checking the
  current real values first (see section 4 and IMPLEMENTATION_REPORT.md
  section 2).
- It does not claim a course's difficulty or a specific future GPA
  impact when no real data source for either exists — these fields
  report their pending/unknown status explicitly rather than guessing
  (see VALIDATION_CHECKLIST.md Known Limitations 1-2).
- It does not claim recommendation_score/confidence_score are
  university-approved values — they are Module 2's own transparent
  ranking heuristic (section 1), fully re-derivable from the table above.
