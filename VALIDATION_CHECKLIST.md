# VALIDATION CHECKLIST — Person 2 / Module 1 Enterprise v2

## Requirement → implementation trace

| # | Requirement | Delivered as | Status |
|---|---|---|---|
| 1 | Academic KPI Layer (completion rate, credit efficiency, success/failure rate, repeat/withdrawal ratio, semester productivity, avg credits/semester, momentum, stability) | `AcademicKPIService.compute_kpis` | ✅ |
| 1 | "Do NOT duplicate GPA calculations" | KPI service takes GPA/credit numbers only from `AcademicIntelligenceService`'s own already-composed dicts | ✅ |
| 2 | Academic Health Score 0-100, configurable weighted factors | `AcademicHealthScoreService.compute_health_score` | ✅ |
| 2 | Health Status (Healthy/Warning/Critical) | `_status()`, thresholds from `Module1RulesConfigService` | ✅ |
| 2 | Trend (Improving/Stable/Declining) | `_trend()`, derived from existing semester-trend + risk `improvement_trend` signals | ✅ |
| 2 | "Never hardcode university policies" | All weights/thresholds read via `Module1RulesConfigService` (backed by `AcademicRulesConfig`); attendance factor explicitly `PENDING_POLICY_CONFIGURATION` | ✅ |
| 3 | Advisor Student Snapshot API | `AdvisorSnapshotService.get_student_snapshot` + router endpoint | ✅ |
| 3 | "Advisor == TA, do not introduce new role" | Uses existing `Advisor` model (`Student.advisor_id`); zero new role/table | ✅ |
| 3 | Students requiring attention | `AdvisorSnapshotService.list_students_requiring_attention` (batched query) | ✅ |
| 4 | Smart rule-based insights (not AI) with reason/evidence/severity/recommendation/confidence/source | `AcademicInsightsService` — 5 deterministic rules | ✅ |
| 4 | "Never fabricate information" | Every rule cites its exact source table/engine in the `source` field; rules return nothing when evidence is insufficient (tested explicitly) | ✅ |
| 5 | Trends: CGPA / Semester GPA / Credit / Performance / Failure / Recovery / Standing Timeline / Risk Timeline | `AcademicTrendsService.get_trends` — all 8 series present | ✅ |
| 6 | selectinload/joinedload/pagination/avoid N+1 | `get_course_analysis` batched (was N+1, now 1 query); `get_academic_timeline_summary` offset pagination; advisor attention list batched across advisees | ✅ (see note below on selectinload) |
| 7 | Full OpenAPI documentation | All 16 endpoints have `summary`, `description`, `responses` | ✅ — see `OPENAPI_REPORT.md` |
| 8 | Integration tests validating router/service/DB/Sprint-4-compatibility | `tests/test_module1_integration.py`, 9 tests via real `TestClient` | ✅ — see `INTEGRATION_TEST_REPORT.md` |
| 9 | Audit logging, reuse existing infra, no second system | `Module1AuditService` wraps `AuditService.log()` / `AcademicAuditEntry`; 4 additive enum values via migration 013 | ✅ |
| 9 | Audit event fields: timestamp, user, role, action, target student, correlation ID | `AcademicAuditEntry` already has a timestamp column and `student_id`; `actor_id`/`actor_role` passed through; correlation ID generated per-request (see note below) | ✅ (with one documented compromise, see Known Limitations) |
| 10 | Benchmark & performance report | `PERFORMANCE_BENCHMARK_REPORT.md` | ✅ |
| — | Never invent university policies; PENDING_POLICY_CONFIGURATION | Preserved from v1 (`major_gpa`); extended to health-score `attendance` factor | ✅ |
| — | Continue from current implementation, no redesign, no rewrite | v1's `module1_academic_intelligence.py` kept; only 1 method patched for N+1, 1 method gained a param | ✅ |
| — | No duplicated Sprint 4 logic | Confirmed: no file in this delivery computes GPA, CGPA, standing, degree progress, or risk — all read via `AcademicIntelligenceService` or the Sprint 4 services directly | ✅ |
| — | Backward compatibility | `test_module1_integration.py::TestBackwardCompatibility` — Sprint 4 and Enterprise routers confirmed still mounted after this delivery | ✅ |

## Note on selectinload/joinedload

The Sprint 4 / Enterprise base queries this module reads from
(`StudentCourseAttempt`, `StudentTermGPA`, etc.) are simple filtered
selects, not deep relationship graphs, so there was no N+1 *relationship*
loading pattern to fix with `selectinload`/`joinedload` inside Module 1's
own new code — the actual N+1 problem found and fixed was a **separate
query issued in application code per row** (`get_course_analysis`'s old
per-attempt `Course` lookup), which is the higher-impact class of N+1 in
this codebase and the one addressed. If a future Person 2 module adds
its own relationship-heavy models, `selectinload`/`joinedload` should be
applied there directly.

## Known limitations (documented, not hidden)

1. **Correlation ID storage** — `AcademicAuditEntry` (the reused table)
   has no dedicated `correlation_id` column. Rather than adding one
   (a schema change beyond the minimal enum extension already
   justified for reuse), the correlation ID is embedded in the
   existing free-text `reason` column as `"Correlation-Id: <uuid>"`.
   This satisfies "every audit event should include ... Correlation
   ID" without a second schema change. If dedicated correlation-ID
   querying at scale becomes a real need, add a nullable
   `correlation_id` column to `AcademicAuditEntry` in its own migration
   — that is a one-line additive schema change, not something this
   delivery does preemptively.
2. **Major GPA** — still `PENDING_POLICY_CONFIGURATION`, inherited
   unchanged from v1 (no major-scoped course mapping exists yet).
3. **Health Score `attendance` factor** — `PENDING_POLICY_CONFIGURATION`
   for the same reason: no attendance data source is wired into
   Module 1's read scope in this deployment.
4. **Advisor snapshot "recorded" interventions** — only surfaces
   `InterventionPlan` rows already created by the existing
   intervention feature; Module 1 does not create new intervention
   plans (that remains an advisor/registrar action through the
   existing intervention endpoints).
