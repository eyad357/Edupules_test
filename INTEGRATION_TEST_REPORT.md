# INTEGRATION TEST REPORT — Person 2 / Module 1 Enterprise v2

## Approach

`tests/test_module1_integration.py` uses `fastapi.testclient.TestClient`
against the actual `main.app` object — the same app object `uvicorn`
would serve — rather than calling service functions directly. This is
deliberately a different layer than `test_module1_academic_intelligence.py`
and `test_module1_enterprise.py` (both service-level unit tests): these
tests validate that the router, dependency injection, and Pydantic
response-model validation all work together correctly end to end.

Dependencies are swapped using FastAPI's own supported mechanism,
`app.dependency_overrides`, for exactly two dependencies:

- `get_db` -> yields a `MagicMock()` session (no real Postgres needed)
- `get_current_user` -> returns `None` by default (auth is skipped,
  matching how this router already treats missing auth as "public
  within the app's existing middleware")

No other patching of the router or app internals is used — the actual
route functions, actual dependency graph, and actual Pydantic
`response_model` validation all run for real.

## Results

```
$ pytest tests/test_module1_integration.py -v
test_academic_summary_returns_404_for_unknown_student PASSED
test_academic_summary_happy_path_matches_response_model PASSED
test_kpi_endpoint_returns_valid_shape PASSED
test_insights_endpoint_returns_empty_list_on_clean_record PASSED
test_advisor_snapshot_returns_403_when_student_not_assigned PASSED
test_students_requiring_attention_404_for_unknown_advisor PASSED
test_sprint4_router_still_mounted PASSED
test_enterprise_router_still_mounted PASSED
test_module1_all_16_endpoints_present PASSED

9 passed
```

## What each test actually validates

| Test | Validates |
|---|---|
| `test_academic_summary_returns_404_for_unknown_student` | Router returns a proper HTTP 404 (not a 500) when the student doesn't exist, through the real `_get_student_or_404` path. |
| `test_academic_summary_happy_path_matches_response_model` | The service's returned dict actually satisfies `AcademicSummaryRead`'s Pydantic v2 schema when serialized through the real endpoint — catches field-name mismatches a mocked unit test could miss. |
| `test_kpi_endpoint_returns_valid_shape` | The new `/kpi` endpoint is reachable and its response validates against `AcademicKPIRead`. |
| `test_insights_endpoint_returns_empty_list_on_clean_record` | `/insights` correctly returns `[]` (not an error) when no rule fires. |
| `test_advisor_snapshot_returns_403_when_student_not_assigned` | The advisor ownership check is enforced at the HTTP layer with the correct status code. |
| `test_students_requiring_attention_404_for_unknown_advisor` | Advisor-not-found path returns 404, not 500. |
| `test_sprint4_router_still_mounted` | Backward compatibility: after mounting v2, `/api/v1/academic/...` (Sprint 4) routes are still present in the live app's OpenAPI schema. |
| `test_enterprise_router_still_mounted` | Backward compatibility: `/api/v1/enterprise/...` routes are still present. |
| `test_module1_all_16_endpoints_present` | Confirms v1 (10) + v2 (6) = 16 endpoints, guarding against accidental route removal later. |

## A real bug these tests found

Two tests initially failed with `500` responses. Investigation traced
this to Sprint 4's own `GraduationEligibilityService.evaluate` /
`AcademicRiskService.assess_risk` fallback logic performing a numeric
comparison against a `MagicMock`-typed student attribute the test
fixture hadn't set explicitly. This is documented in full in
`IMPLEMENTATION_REPORT.md` Section 8 — it is not a defect in Module 1's
own code, but it is exactly the kind of gap that only shows up once
you test through the real dependency chain instead of mocking each
layer in isolation, which is the point of having integration tests in
addition to unit tests.

## Coverage gaps (honest accounting)

- These tests run against `MagicMock`-backed sessions, not a real
  Postgres instance — they validate routing, DI, and schema
  correctness, not SQL correctness. SQL correctness for the underlying
  Sprint 4 engines is Sprint 4's own test responsibility.
- No test exercises the real `psycopg2`/Postgres driver or the
  `013_module1_enterprise_audit_actions.sql` migration against a live
  database (no Postgres instance available in this environment). The
  migration was instead verified by static review against the exact
  enum type name (`audit_action`) used by the existing
  `AcademicAuditEntry.action` column definition.
- Advisor `list_students_requiring_attention` batching is unit-tested
  but its query-count claim is validated by code inspection, not a
  live query-log capture — documented in
  `PERFORMANCE_BENCHMARK_REPORT.md`.
