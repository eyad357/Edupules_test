# MANIFEST — Person 2 / Module 1 Enterprise v2: Student Academic Intelligence

Extends the v1 baseline in place. v1's files are modified additively
(new methods/endpoints appended, one optimization patch); nothing in
v1 is rewritten or removed. Two additional narrow, justified touches
to existing infrastructure are made in this version — both explained
below and both purely additive.

## New files

| Path | Purpose |
|---|---|
| `backend/app/services/module1_config.py` | `Module1RulesConfigService` — reuses the existing `AcademicRulesConfig` table for KPI/health-score weight keys. No new table. |
| `backend/app/services/module1_kpi_service.py` | `AcademicKPIService` — completion rate, credit efficiency, success/failure/repeat/withdrawal ratios, semester productivity, momentum, stability. Analytics only over Module 1's own outputs. |
| `backend/app/services/module1_health_score_service.py` | `AcademicHealthScoreService` — weighted 0-100 Academic Health Score, status, trend. |
| `backend/app/services/module1_insights_service.py` | `AcademicInsightsService` — rule-based explainable insights (reason/evidence/severity/recommendation/confidence/source). |
| `backend/app/services/module1_trends_service.py` | `AcademicTrendsService` — dashboard-ready trend series (CGPA, semester GPA, credits, failures, recovery, standing, risk). |
| `backend/app/services/module1_advisor_service.py` | `AdvisorSnapshotService` — advisor-facing student snapshot + attention list. Reuses the existing `Advisor` model/role; introduces no new role. |
| `backend/app/services/module1_audit.py` | `Module1AuditService` — thin wrapper around the existing `AuditService.log()` / `AcademicAuditEntry` table. No second audit system. |
| `database/013_module1_enterprise_audit_actions.sql` | Additive migration: `ALTER TYPE audit_action ADD VALUE` x4. Adds new enum labels only — no table change, no data touched. |
| `tests/test_module1_enterprise.py` | 10 unit tests for KPI/Health-Score/Insights/Advisor/Trends services. |
| `tests/test_module1_integration.py` | 9 integration tests against the real FastAPI app via `TestClient` (schema validation, 403/404 behavior, backward-compatibility checks). |

## Modified files

| Path | Change | Why |
|---|---|---|
| `backend/app/services/module1_academic_intelligence.py` | `get_course_analysis` now batch-fetches `Course` rows once instead of once per attempt (N+1 fix). `get_academic_timeline_summary` gained an `offset` parameter for pagination. No other line changed — same method signatures, same return shape, same callers. | Performance Optimization requirement (#6). |
| `backend/app/schemas/module1_schemas.py` | 6 new response models appended at the end of the file (`AcademicKPIRead`, `HealthScoreRead`, `InsightRead`, `TrendsRead`, `AdvisorStudentSnapshotRead`, `AdvisorAttentionListEntry`). All v1 schemas unchanged. | New endpoint response models. |
| `backend/app/routers/module1_router.py` | v1's 10 endpoints kept with identical paths/behavior, now with fuller OpenAPI `description`/`responses` and an audit-log call each. 6 new endpoints appended (`/kpi`, `/health-score`, `/insights`, `/trends`, `/advisors/{id}/students/{id}/snapshot`, `/advisors/{id}/students-requiring-attention`). | KPI/Health/Insights/Trends/Advisor endpoints + API docs + audit requirements. |
| `backend/app/models/sprint4_models.py` | `AuditActionEnum` gained 4 new members, **appended after the existing 9** (`MODULE1_VIEW_ACCESSED`, `ADVISOR_SNAPSHOT_ACCESSED`, `HEALTH_SCORE_GENERATED`, `INSIGHTS_GENERATED`). No existing member renamed, reordered, or removed. | The brief explicitly requires reusing the existing audit infrastructure and explicitly forbids a second audit system; the existing enum has no "view accessed" category, so the minimal additive extension was the only way to satisfy both constraints. See `IMPLEMENTATION_REPORT.md` §2 for the full reasoning. |
| `backend/main.py` | No further change beyond v1's 2-line addition — the router object is the same import, just with more routes on it now. | N/A |

## Explicitly NOT touched

- `app/services/sprint4_services.py` — GPAEngine, AcademicStandingService, DegreeProgressService, GraduationEligibilityService, AcademicRiskService, AuditService: all read-only, zero lines changed.
- `app/repositories/enterprise_repositories.py`, `app/models/enterprise_models.py`: zero lines changed.
- No GPA, CGPA, standing, degree-progress, graduation-eligibility, or risk math added anywhere in Module 1.
- No frontend files touched.
- No existing endpoint path, method, or response shape changed for any Sprint 4 or Enterprise route.

## File tree as delivered

```
Edupules_Person2_Module1_Enterprise_v2.tar.gz
├── APPLY_INSTRUCTIONS.md
├── MANIFEST.md
├── PERSON2_MODULE1_ENTERPRISE_DELIVERY.md
├── VALIDATION_CHECKLIST.md
├── IMPLEMENTATION_REPORT.md
├── OPENAPI_REPORT.md
├── INTEGRATION_TEST_REPORT.md
├── PERFORMANCE_BENCHMARK_REPORT.md
├── database/
│   └── 013_module1_enterprise_audit_actions.sql        (new, additive-only migration)
├── backend/
│   ├── main.py                                          (unchanged from v1)
│   └── app/
│       ├── models/sprint4_models.py                     (modified — enum append only)
│       ├── services/
│       │   ├── module1_academic_intelligence.py         (modified — N+1 fix + pagination)
│       │   ├── module1_config.py                        (new)
│       │   ├── module1_kpi_service.py                   (new)
│       │   ├── module1_health_score_service.py           (new)
│       │   ├── module1_insights_service.py                (new)
│       │   ├── module1_trends_service.py                  (new)
│       │   ├── module1_advisor_service.py                 (new)
│       │   └── module1_audit.py                           (new)
│       ├── schemas/module1_schemas.py                    (modified — 6 schemas appended)
│       └── routers/module1_router.py                     (modified — 6 endpoints appended, docs added)
└── tests/
    ├── test_module1_academic_intelligence.py             (unchanged from v1, still 8/8 passing)
    ├── test_module1_enterprise.py                          (new, 10 tests)
    └── test_module1_integration.py                         (new, 9 tests)
```
