# MANIFEST — Person 2 / Module 2: Recommendation Engine

Additive-only delivery. Module 1 (baseline + Enterprise v2) is
untouched — zero lines changed in any Module 1 file. One existing file
(`backend/main.py`) receives a 2-line addition (one import, one
`include_router` call), identical in spirit to how Module 1 was mounted.

## New files

| Path | Purpose |
|---|---|
| `backend/app/services/module2_config.py` | `Module2RulesConfigService` — reuses the existing `AcademicRulesConfig` table for recommendation-engine policy keys (credit-hour caps, pacing assumption, scoring thresholds). No new table. |
| `backend/app/services/module2_dependency_service.py` | `CourseDependencyService` — prerequisite/postrequisite graph analysis (unlocked, blocked, bottlenecks, critical path, hidden dependencies), built on the existing `CoursePrerequisite`/`CoursePostrequisite` tables. |
| `backend/app/services/module2_course_recommendation_service.py` | `CourseRecommendationService` — ranked, explainable course recommendations (Parts 1-3 of the spec). |
| `backend/app/services/module2_semester_planner_service.py` | `SemesterPlanningService` — aggressive/balanced/conservative semester packages; persists via the existing `AdvisingPlan`/`AdvisingPlanItem` models. |
| `backend/app/services/module2_roadmap_service.py` | `AcademicRoadmapService` — fast-track/balanced/low-risk graduation roadmap projections. |
| `backend/app/services/module2_summer_service.py` | `SummerPlanningService` — summer-term course recommendations. |
| `backend/app/services/module2_whatif_service.py` | `WhatIfSimulationService` — read-only what-if simulation. Contains an explicit no-write guarantee (see `RECOMMENDATION_ENGINE_REPORT.md`). |
| `backend/app/services/module2_history_service.py` | `RecommendationHistoryService` — reads previously saved AI-generated `AdvisingPlan` rows. |
| `backend/app/schemas/module2_schemas.py` | Pydantic response models for all 13 Module 2 endpoints. |
| `backend/app/routers/module2_router.py` | `module2_router` — 13 endpoints, fully documented (summary + description + responses on every one). |
| `tests/test_module2_recommendation_engine.py` | 14 unit tests. |
| `tests/test_module2_integration.py` | 10 tests (real `TestClient` against `main.app`) including backward-compatibility checks. |

## Modified files

| Path | Change |
|---|---|
| `backend/main.py` | Added `from app.routers.module2_router import module2_router` and `app.include_router(module2_router, prefix="/api/v1/recommendation-engine", tags=[...])`. No other line touched — Module 1's mount line is untouched above it. |

## Explicitly NOT touched

- Every Module 1 file (`module1_*.py`) — zero lines changed
- `app/services/sprint4_services.py` (GPAEngine, DegreeProgressService, GraduationEligibilityService, AcademicStandingService, AcademicRiskService, RulesConfigService, GradeProcessingService) — read-only calls only, zero lines changed
- `app/services/enterprise_services.py` (`PrerequisiteService` and its `PrerequisiteValidation` audit table) — Module 2's dependency engine reuses the same `CoursePrerequisite` data and satisfaction definition but does not call or modify this service; see `IMPLEMENTATION_REPORT.md` for why they are deliberately kept separate
- `app/routers/academic_router.py` (the existing manual advising-plan CRUD API) — Module 2 writes to the same `AdvisingPlan`/`AdvisingPlanItem` tables directly via its own service, but does not call or modify this router
- No new database table, no new migration, no new model
- No GPA, CGPA, degree-progress, standing, or risk calculation added anywhere

## Database

**No migration in this delivery.** Every persistent write Module 2
performs (`SemesterPlanningService.save_plan`) uses the existing
`AdvisingPlan`/`AdvisingPlanItem` tables, already created by an earlier
sprint's migration. Confirmed by inspection: those tables already have
every column Module 2 needs (`is_ai_generated`, `ai_model_version`,
`priority_rank`, `reason`, `is_mandatory`).

## File tree as delivered

```
Edupules_Person2_Module2_Recommendation_Engine.tar.gz
├── APPLY_INSTRUCTIONS.md
├── MANIFEST.md
├── PERSON2_MODULE2_DELIVERY.md
├── VALIDATION_CHECKLIST.md
├── IMPLEMENTATION_REPORT.md
├── OPENAPI_REPORT.md
├── INTEGRATION_TEST_REPORT.md
├── RECOMMENDATION_ENGINE_REPORT.md
├── backend/
│   ├── main.py                                              (modified, 2-line diff)
│   └── app/
│       ├── services/
│       │   ├── module2_config.py                            (new)
│       │   ├── module2_dependency_service.py                (new)
│       │   ├── module2_course_recommendation_service.py     (new)
│       │   ├── module2_semester_planner_service.py          (new)
│       │   ├── module2_roadmap_service.py                   (new)
│       │   ├── module2_summer_service.py                    (new)
│       │   ├── module2_whatif_service.py                    (new)
│       │   └── module2_history_service.py                   (new)
│       ├── schemas/module2_schemas.py                        (new)
│       └── routers/module2_router.py                         (new)
└── tests/
    ├── test_module2_recommendation_engine.py                 (new, 14 tests)
    └── test_module2_integration.py                           (new, 13 tests)
```
