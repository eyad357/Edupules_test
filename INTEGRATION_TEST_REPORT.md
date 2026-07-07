# INTEGRATION TEST REPORT — Person 2 / Module 2: Recommendation Engine

## Approach

Same approach as Module 1: tests/test_module2_integration.py uses
fastapi.testclient.TestClient against the real main.app, with get_db
and get_current_user swapped via app.dependency_overrides (FastAPI's
own supported mechanism) — no monkeypatching of router internals.
Business-logic dependencies specific to each endpoint (Module 1 read
methods, GPAEngine, GradeProcessingService, Module2RulesConfigService)
are patched per-test at their real import path, so the actual route
function, actual dependency graph, and actual Pydantic response
validation all execute for real.

## Results

```
$ pytest tests/test_module2_integration.py -v
test_recommendations_404_for_unknown_student PASSED
test_recommendations_happy_path PASSED
test_semester_plan_invalid_strategy_returns_422 PASSED
test_roadmap_happy_path PASSED
test_simulate_register_course PASSED
test_simulate_unknown_scenario_returns_400 PASSED
test_recommendation_comparison_404_when_plans_missing PASSED
test_module1_still_mounted PASSED
test_sprint4_still_mounted PASSED
test_module2_all_13_endpoints_present PASSED

10 passed
```

## What each test validates

| Test | Validates |
|---|---|
| test_recommendations_404_for_unknown_student | Proper 404 (not 500) for a nonexistent student. |
| test_recommendations_happy_path | The full recommendation response satisfies RecommendationsRead's schema end to end through the real endpoint. |
| test_semester_plan_invalid_strategy_returns_422 | FastAPI's Query(pattern=...) validation rejects an invalid strategy value before it reaches the service. |
| test_roadmap_happy_path | Roadmap projection arithmetic (ceil(30/15) == 2) is correct through the real endpoint. |
| test_simulate_register_course | The what-if endpoint's request/response schemas round-trip correctly, and the CGPA arithmetic from RECOMMENDATION_ENGINE_REPORT.md's worked example is reproduced through the real HTTP layer. |
| test_simulate_unknown_scenario_returns_400 | Unsupported scenario names are rejected with a client error, not a 500. |
| test_recommendation_comparison_404_when_plans_missing | Comparing two nonexistent plan IDs returns 404. |
| test_module1_still_mounted | Backward compatibility: Module 1's 16 endpoints are still present after mounting Module 2. |
| test_sprint4_still_mounted | Backward compatibility: Sprint 4's routes are still present. |
| test_module2_all_13_endpoints_present | Guards against an accidental route removal in a future change. |

## A real bug these tests found (and fixed before packaging)

test_simulate_register_course initially failed with a 500:
"TypeError: unsupported operand type(s) for +: 'float' and 'decimal.Decimal'".
The test had mocked GPAEngine.calculate_cgpa to return plain Python
floats, but the real method's contract returns Decimal values (as
correctly reflected in the unit-test suite, which used Decimal from
the start). This was a test-fixture bug, not a production bug —
WhatIfSimulationService correctly assumes Decimal inputs because
that's what GPAEngine.calculate_cgpa actually returns — but it is
exactly the kind of type-contract mismatch that only an integration
test running the real conversion logic (not a hand-rolled unit-test
mock matching whatever the test author assumed) would catch. Fixed by
correcting the test fixture to use Decimal, matching the real contract;
the production code required no change.

## Coverage gaps (honest accounting)

- These tests run against MagicMock-backed sessions, not a real
  Postgres instance — they validate routing, DI, and schema
  correctness, not SQL correctness. The underlying Sprint 4/Module 1
  read paths are already covered by their own test suites.
- SemesterPlanningService.save_plan (the one real database write in
  this module) is unit-tested via test_module2_recommendation_engine.py's
  mock-based tests for compare_plans, but the save-and-persist path
  itself is not exercised against a live Postgres instance in this
  environment (none is available here — see Module 1's equivalent note
  in its own INTEGRATION_TEST_REPORT.md). It was verified by code
  review against the exact AdvisingPlan/AdvisingPlanItem column names
  in app/models/academic_models.py.
- The dependency-graph algorithms (critical path, bottlenecks, hidden
  dependencies) are unit-tested with small hand-constructed graphs
  (test_module2_recommendation_engine.py::TestCourseDependencyService)
  but not integration-tested against a large realistic curriculum graph
  in this environment.
