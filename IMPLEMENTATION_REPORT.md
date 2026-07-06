# IMPLEMENTATION REPORT — Person 2 / Module 1 Enterprise v2

## 1. Starting point

This delivery starts from the accepted v1 baseline (already reviewed
and confirmed as production code): `AcademicIntelligenceService` + 10
endpoints, composing Sprint 4/Enterprise engine output with zero
duplicated GPA/CGPA/standing/risk/eligibility logic. The instruction
was explicit — continue from that baseline, do not redesign, do not
rewrite. Every decision below was made against that constraint.

## 2. The one genuinely hard design decision: audit logging

The brief says two things that are in tension for this specific
codebase:

> "Reuse the existing audit infrastructure if available. Do not build
> a second audit system."

and implicitly, every audit event needs an action type that describes
what happened. The existing `AuditActionEnum` (backing the existing
`academic_audit_entries` table via `AuditService.log()`) has exactly
nine values, all describing **mutations** Sprint 4 already performs
(`grade_changed`, `status_changed`, `progress_updated`, etc.). None of
them describe "a user viewed a read-only report," which is what nearly
all of Module 1's traffic is.

Three options were considered:

1. **Build a second, Module-1-specific audit table.** Rejected —
   directly contradicts "do not build a second audit system," and would
   split a university's audit trail across two places, which is worse
   for compliance/enterprise use, not better.
2. **Force-fit existing values** (e.g. log every profile view as
   `snapshot_created`). Rejected — this would make the existing audit
   trail lie about what actually happened, which is worse than adding
   a small number of new enum labels.
3. **Additively extend `AuditActionEnum`** with 4 new values
   (`module1_view_accessed`, `advisor_snapshot_accessed`,
   `health_score_generated`, `insights_generated`) and ship the matching
   `ALTER TYPE ... ADD VALUE` migration. Chosen.

Option 3 is the only one that is simultaneously "reuse existing
infrastructure," "no second audit system," and "don't lie in the audit
log about what happened." It is the smallest possible change that
satisfies all three: 4 appended enum members (no existing member
touched), one migration file containing only `ADD VALUE` statements
(no table DDL, no data migration), and zero new Python classes for
audit itself (`Module1AuditService` is a thin function wrapper around
the pre-existing `AuditService.log()`).

This is flagged prominently in `MANIFEST.md` and `APPLY_INSTRUCTIONS.md`
precisely because it's the one place this delivery touches a file
outside its own new-file set, and that touch deserves scrutiny rather
than being buried.

## 3. KPI / Health Score / Insights / Trends: composition, not computation

Each of these four new services takes the exact same shape:

```python
class SomeNewService:
    @classmethod
    def compute_x(cls, db, student_id):
        a = AcademicIntelligenceService.get_y(db, student_id)
        b = AcademicIntelligenceService.get_z(db, student_id)
        return {...derive from a, b only...}
```

None of them issue a fresh query against `StudentCourseAttempt` or
`StudentTermGPA` to recompute something Module 1's own v1 layer
already computed — they call the v1 methods and reshape/derive from
the result. This was a deliberate constraint during implementation:
if a KPI or insight needed a number that wasn't already exposed by an
existing `AcademicIntelligenceService` method, the correct fix was to
check whether that data belongs in a v1 method (composition, still no
new business logic) rather than reaching around it.

The one exception is `AcademicTrendsService`, which reads
`StudentTermGPA` and `AcademicStatusHistory` / `AcademicRiskRecord`
history directly — but only to reshape rows Sprint 4 already wrote
(`StudentTermGPA.cgpa`, `.term_gpa`, `.cumulative_hours_earned`) into
`{x, y}` chart points. No arithmetic is performed on them beyond
`float()` casting and array indexing.

## 4. Health Score weight configuration

`Module1RulesConfigService` deliberately does **not** touch or extend
Sprint 4's own `RulesConfigService` class — it's a separate class that
happens to read/write the same `AcademicRulesConfig` table, using its
own key namespace (`health_weight_*`, `health_status_*`, `kpi_*`).
This avoids two things: (a) modifying `sprint4_services.py` at all,
and (b) any risk of a key-name collision with Sprint 4's own
`DEFAULT_RULES` dict (checked explicitly — no overlap).

The `attendance` weight is intentionally left **absent** from
`Module1RulesConfigService.DEFAULT_RULES`, not set to `"0"`. This
matters: if it were `"0"`, the health score would silently treat "no
attendance data" the same as "attendance factor deliberately weighted
to zero," which is a policy decision Module 1 has no authority to
make. Leaving it absent means `get_float()` returns `None`, and the
health-score aggregation loop explicitly excludes it from both the
weighted sum and the weight total — the score is computed only over
factors that actually have both a value and a configured weight.

## 5. Advisor role reuse (not reinvention)

`app/models/models.py` already has a distinct `Advisor` model with
`Student.advisor_id -> Advisor.id` and `Advisor.advisees` (back-populated
relationship) — this is the role the brief refers to when it says
"Advisor == Teaching Assistant (TA)... reuse the existing Advisor
role." Note the codebase's `UserRole` enum *also* has a separate `TA`
value used elsewhere (course-section grading duties, per the existing
`TAGrading`/`TAAttendance` features) — that is a different concern and
was left untouched. `AdvisorSnapshotService` only ever queries the
`Advisor` model and `Student.advisor_id`; no new table, no new foreign
key, no new role enum value.

Authorization is enforced at two layers: `AdvisorSnapshotService`
itself raises `AdvisorAuthorizationError` if
`student.advisor_id != advisor_id` (unit-tested directly), and the
router's `_require_advisor_access` additionally checks the
authenticated user's role/identity before calling the service at all
(integration-tested via the 403 case).

## 6. Performance work actually done (not just claimed)

Before writing the KPI/health-score/insights layers, `get_course_analysis`
in the v1 `module1_academic_intelligence.py` was re-read specifically
for query-count issues, since v1's own docs didn't call this out. It
had exactly one N+1 pattern: a `Course` lookup inside the per-attempt
`_brief()` closure, meaning a student with 40 course attempts issued 40
extra `Course` queries just to build the course/failed/completed/etc.
lists. Fixed by collecting all `course_id`s up front (including
exemption `course_id`s) and issuing one `Course.id.in_(...)` query,
building a dict, and having `_brief()` do a dict lookup instead. This
is now O(1) queries regardless of attempt count. Verified with the
unchanged v1 unit test suite still passing (8/8) — the categorization
output is identical, only the query pattern changed.

The Advisor attention-list endpoint was designed with the same
discipline from the start: one `AcademicRiskRecord.student_id.in_(...)`
query across all of an advisor's advisees, not a loop issuing one
query per student (a naive first draft of this feature would have done
exactly that).

See `PERFORMANCE_BENCHMARK_REPORT.md` for the full query-count-per-
endpoint table and scaling notes.

## 7. Testing approach

- **Unit tests** (`test_module1_enterprise.py`, 10 tests): each new
  service tested in isolation by mocking the `AcademicIntelligenceService`
  methods it calls (not the raw DB), so these tests validate the KPI
  math, health-score weighting logic, insight rule-firing conditions,
  advisor authorization/sorting, and trend-series shaping — independent
  of Sprint 4's own correctness (already covered by v1's tests and
  Sprint 4/5's own test suite).
- **Integration tests** (`test_module1_integration.py`, 9 tests): use
  `fastapi.testclient.TestClient` against the real `main.app`, with
  `get_db` and `get_current_user` overridden via FastAPI's own
  `dependency_overrides` mechanism (no monkeypatching of internals).
  These caught one real gap during development — see §8.
- All 27 Module 1 tests (8 v1 + 10 + 9) pass together in one run.

## 8. A bug the integration tests caught (and how it was fixed)

Two integration tests initially failed with `500` errors: hitting
`/academic-summary` and `/insights` with a DB mock that had no
explicit `AcademicRiskRecord`/`GraduationEligibilityRecord` rows
caused the real Sprint 4 `GraduationEligibilityService.evaluate` /
`AcademicRiskService.assess_risk` fallback path to run against
`MagicMock`-typed student attributes, which then failed on a
`MagicMock >= int` comparison deep inside Sprint 4's own business
logic. This is not a Module 1 bug — it's exactly the documented
"get-or-compute-once" fallback behavior working as designed — but it
meant the test fixture needed to mock at the `AcademicIntelligenceService`
boundary for those two tests rather than trying to fully simulate a
realistic Sprint 4 row set through `MagicMock`. This is called out
explicitly rather than quietly worked around, because it's a good
illustration of why integration tests matter: a unit test mocking only
one layer down would not have caught that the *fallback path* through
two service layers needed attention.

## 9. Verification log

```
$ python3 -m py_compile <all 8 new/modified backend files>
OK

$ python3 -c "from app.models.sprint4_models import AuditActionEnum; print([e.value for e in AuditActionEnum])"
['grade_changed', 'transcript_generated', 'gpa_recalculated', 'status_changed',
 'progress_updated', 'graduation_decision', 'override_applied', 'note_added',
 'snapshot_created', 'module1_view_accessed', 'advisor_snapshot_accessed',
 'health_score_generated', 'insights_generated']
# first 9 unchanged, 4 appended — confirms additive-only enum extension

$ python3 -c "import main; print(len([p for p in main.app.openapi()['paths'] if 'academic-intelligence' in p]))"
16

$ pytest tests/test_module1_academic_intelligence.py -q
8 passed

$ pytest tests/test_module1_enterprise.py -q
10 passed

$ pytest tests/test_module1_integration.py -q
9 passed
```

## 10. Follow-on work (not part of this delivery)

- Add a dedicated `correlation_id` column to `AcademicAuditEntry` if
  audit-log correlation querying becomes a first-class need (currently
  embedded in the `reason` text field — see `VALIDATION_CHECKLIST.md`).
- Once university attendance data is integrated anywhere in Edupules,
  wire it into `Module1RulesConfigService.DEFAULT_RULES["health_weight_attendance"]`
  and a corresponding factor value in `AcademicHealthScoreService` —
  the aggregation logic already handles a newly-configured factor
  without any other change.
- Once major-scoped course categories are defined by policy, resolve
  the `major_gpa` `PENDING_POLICY_CONFIGURATION` the same way — inside
  `GPAEngine` itself, not duplicated in Module 1.
