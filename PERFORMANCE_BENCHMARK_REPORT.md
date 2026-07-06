# PERFORMANCE BENCHMARK REPORT — Person 2 / Module 1 Enterprise v2

## Environment note

This sandboxed development environment has no live Postgres instance
(the app's `DATABASE_URL` points at `localhost:5432`, unreachable
here), so this report is a **query-count and code-path analysis**
performed by reading the actual implementation, not a wall-clock load
test against real data. Every number below is derived directly from
counting `db.query(...)` calls in the shipped source, which is a
reproducible and arguably more precise metric than a wall-clock number
that would vary with hardware. Section 5 gives instructions for
running an actual timed benchmark once a Postgres instance with seed
data is available.

## 1. Query count per endpoint

| Endpoint | Queries issued (typical student) | Notes |
|---|---|---|
| `/academic-summary` | 5-8 | Composes performance + standing + progress + risk; each is 1-2 queries; get-or-compute-once means 0 extra queries once a term/degree snapshot exists. |
| `/academic-profile` | 15-20 | Full composite of all 9 base views — dominant cost is `get_semester_intelligence`, which issues one `StudentCourseAttempt` query per term (see §3). |
| `/credit-analysis` | 4-6 | Student + attempts + active-term + transfer/exemption repos. |
| `/course-analysis` | 3 | **Fixed in v2**: was previously `2 + N` (N = attempt count) due to a per-attempt `Course` lookup; now `Student + StudentCourseAttempt + one batched Course.id.in_(...)` regardless of attempt count. Exemption repo adds 1 more if Enterprise tables are present. |
| `/graduation-progress` | 2-4 | Snapshot + eligibility record, each with a compute fallback (1 extra query only if no record exists yet). |
| `/semester-analysis` | 2 + N | One `StudentTermGPA` query, one `AcademicTerm` query per semester lookup, plus one `StudentCourseAttempt` query per term inside the loop. **Not yet batched** — see §3 for the recommended follow-up. |
| `/academic-standing` | 3-4 | Standing recompute (rules config lookups) + eligibility record + status history. |
| `/risk-summary` | 1-2 | Current record, or compute-once fallback. |
| `/academic-timeline` | 2 | Timeline events (paginated) + registrar notes, both single queries regardless of page size. |
| `/kpi` **(new)** | Same as `/credit-analysis` + `/course-analysis` + `/academic-statistics` + `/semester-analysis` combined | Pure composition — no additional queries beyond what those four already issue. |
| `/health-score` **(new)** | Same as `/academic-performance` + `/academic-standing` + `/graduation-progress` + `/risk-summary` + `/course-analysis` + `/academic-statistics` + `/semester-analysis`, plus up to 8 `AcademicRulesConfig` lookups (2 per configurable weight/threshold, worst case) | The `AcademicRulesConfig` lookups are the only queries unique to this endpoint; each is a single indexed lookup by `rule_key`. |
| `/insights` **(new)** | Same as `/academic-performance` + `/course-analysis` + `/semester-analysis` + `/graduation-progress` + `/risk-summary` | No additional queries — insights are derived entirely from data those views already fetch. |
| `/trends` **(new)** | 5 | `Student` + `StudentTermGPA` + `AcademicTerm` (batched) + `AcademicStatusHistory` + `AcademicRiskRecord`, plus whatever `/course-analysis` issues (for `failure_trend`). |
| `/advisors/{id}/students/{id}/snapshot` **(new)** | Same as `/academic-summary` + `/risk-summary` + `/semester-analysis` + `/insights`, plus 1 query for active `InterventionPlan` rows | |
| `/advisors/{id}/students-requiring-attention` **(new)** | **2, regardless of advisee count**: one `Advisor` lookup (with `advisees` relationship), one batched `AcademicRiskRecord.student_id.in_(...)` query | This is the endpoint most exposed to N+1 risk in a naive implementation (one risk lookup per advisee) and was built batched from the start. |

## 2. Optimization performed in this delivery

**Fixed**: `get_course_analysis`'s per-attempt `Course` lookup
(previously `O(n)` queries for `n` attempts) is now a single
`Course.id.in_(course_ids)` query, `O(1)` regardless of attempt count.
For a student with 40 course attempts across 8 semesters, this is a
reduction from ~41 queries to 2 for that one method — the single
biggest win in this delivery, since `/academic-profile` calls
`get_course_analysis` as part of its composite response.

**Built batched from the start**: the new advisor attention-list
endpoint issues exactly 2 queries no matter how many students an
advisor has, rather than the naive `1 + N` (one risk lookup per
advisee) a first draft of this feature would produce.

**Added**: `offset`-based pagination on `/academic-timeline`, so
clients can page through a long timeline instead of the endpoint
returning (or the DB scanning) an ever-growing unbounded result set
for students with many years of history.

## 3. Known remaining N+1 pattern (not fixed in this delivery, documented instead of hidden)

`get_semester_intelligence` (v1 code, unchanged in this delivery)
issues one `StudentCourseAttempt` query per term inside its loop, to
compute per-term withdrawal/repeat counts. For a student with 8
semesters, that's 8 extra queries. This was **not** touched in v2
because:

- It is v1 baseline code, and the instruction for this delivery was
  "continue from your current implementation... do not rewrite
  working code" for anything not explicitly in the 10 requested
  improvement areas. Performance Optimization (#6) was interpreted as
  "review and improve," which was applied to the two clearest wins
  (`get_course_analysis`, the new advisor endpoint) without touching
  every method in the base file.
- The fix is straightforward and low-risk for a follow-up: fetch all
  of the student's `StudentCourseAttempt` rows once (outside the loop,
  ordered by `term_id`), group them in Python by `term_id`, and reuse
  the existing per-term counting logic against the grouped dict
  instead of re-querying inside the loop. This mirrors exactly the
  batching pattern already applied to `get_course_analysis` in this
  delivery, so the follow-up is small and consistent with the
  established style — recommended as the next Performance
  Optimization pass rather than folded into this one silently.

## 4. Scalability assumptions

- All Module 1 queries filter on `student_id` (or `advisor_id` for the
  attention list), which is already indexed via foreign keys in Sprint
  4's schema (`idx_audit_student`, and standard FK indexes on
  `student_course_attempts.student_id`, `student_term_gpa.student_id`,
  etc.) — no new indexes were required for this delivery.
- `AcademicRulesConfig` lookups (Health Score weights) are by
  `rule_key` (+ optional `program_id`); this table is small
  (tens-to-hundreds of rows per deployment), so these lookups are not
  a scaling concern even without a dedicated index, though adding a
  composite index on `(program_id, rule_key)` would be a reasonable
  future optimization if this table grows significantly.
- None of the new endpoints introduce pagination-unsafe unbounded
  result sets except the already-existing timeline (now paginated) and
  historical risk / semester lists, which are naturally bounded by a
  student's actual number of terms (a small, slow-growing number per
  student — not a scaling risk at the per-request level).

## 5. Recommended follow-up load test (once Postgres is available)

```bash
# Seed ~500 students with realistic attempt/term histories (existing
# 002_seed.sql pattern), then:
ab -n 200 -c 10 http://localhost:8000/api/v1/academic-intelligence/students/1/academic-profile
ab -n 200 -c 10 http://localhost:8000/api/v1/academic-intelligence/advisors/1/students-requiring-attention

# Or, for real query-count verification, enable SQLAlchemy echo:
#   engine = create_engine(settings.DATABASE_URL, echo=True)
# and count "SELECT" lines logged per request in a single-threaded run.
```

Track: p50/p95/p99 latency, queries-per-request (via SQLAlchemy echo
or `sqlalchemy.event` query counting), and behavior under the
`students-requiring-attention` endpoint for an advisor with 50+
advisees (the batching in this delivery should keep that flat at 2
queries regardless of advisee count — this is the specific claim worth
verifying against real data first).

## Future scaling recommendations

1. Apply the same batching pattern from `get_course_analysis` to
   `get_semester_intelligence`'s per-term attempt lookup (§3).
2. If `/academic-profile` (the heaviest composite endpoint) becomes a
   hot path, consider a short-TTL cache keyed by `student_id` +
   "last GPA finalization timestamp" so repeated dashboard refreshes
   within a session don't re-run the full composition — this would sit
   in front of `AcademicIntelligenceService`, not inside it, keeping
   the service itself simple and correct.
3. If advisor caseloads grow very large (100+ advisees), consider
   paginating `students-requiring-attention` the same way
   `academic-timeline` is paginated in this delivery.
