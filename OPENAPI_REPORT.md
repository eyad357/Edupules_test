# OPENAPI REPORT — Person 2 / Module 2: Recommendation Engine

## Coverage

All 13 endpoints under the "Person 2 — Module 2: Recommendation
Engine" OpenAPI tag carry a summary, description, response_model, and
explicit success/error responses. Verified programmatically by
generating main.app.openapi() after mounting the router and asserting
zero endpoints have an empty description (all 4 gaps found in the
first pass were fixed before packaging — see IMPLEMENTATION_REPORT.md).

## Endpoint reference

| Endpoint | Method | Response model | Notable responses |
|---|---|---|---|
| .../students/{id}/recommendations | GET | RecommendationsRead | 200, 404 |
| .../students/{id}/recommendations/{course_id}/explanation | GET | RecommendationItemRead | 200, 404 |
| .../students/{id}/dependency-analysis | GET | DependencyAnalysisRead | 200, 404 |
| .../students/{id}/semester-plan | GET | SemesterPlanRead | 200, 400, 404, 422 (bad strategy) |
| .../students/{id}/semester-plan/all | GET | AllStrategiesRead | 200, 404 |
| .../students/{id}/semester-plan/save | POST | SavedPlanRead | 201, 400, 404 |
| .../students/{id}/roadmap | GET | RoadmapRead | 200, 400, 404, 422 (bad variant) |
| .../students/{id}/roadmap/all | GET | AllRoadmapVariantsRead | 200, 404 |
| .../students/{id}/graduation-planning | GET | RoadmapRead | 200, 404 |
| .../students/{id}/summer-plan | GET | SummerPlanRead | 200, 404 |
| .../students/{id}/simulate | POST | WhatIfResultRead | 200, 400, 404 |
| .../students/{id}/recommendation-history | GET | List[RecommendationHistoryEntryRead] | 200, 404 |
| .../recommendation-comparison | GET | PlanComparisonRead | 200, 404 |

## Example: GET .../students/1/recommendations (excerpt)

```json
{
  "student_id": 1,
  "recommendations": [
    {
      "course_id": 214, "course_code": "MATH201", "course_name": "Calculus II",
      "credits": 3, "category": "core",
      "recommendation_type": "retake_recommendation",
      "priority": "high",
      "recommendation_score": 75, "confidence_score": 85,
      "reason": "MATH201 was previously failed and is required for graduation progress.",
      "evidence": {"previous_result": "failed", "attempt_number": 1},
      "expected_benefits": ["Removes a graduation blocker", "Improves CGPA if repeat policy counts best/latest attempt"],
      "possible_risks": [],
      "estimated_difficulty": "unknown - PENDING_POLICY_CONFIGURATION (no course difficulty rating configured)",
      "prerequisite_status": {"is_eligible": true, "missing": [], "satisfied": []},
      "dependency_analysis": {"unlocks_count": 3},
      "graduation_impact": "removes_blocker",
      "expected_gpa_impact": "positive_if_passed",
      "expected_cgpa_impact": "positive_if_passed",
      "credit_hour_impact": 3,
      "semester_load_impact": "counts_toward_load"
    }
  ],
  "postponed_courses": [
    {"course_id": 340, "course_code": "CS310", "course_name": "Operating Systems",
     "reason": "Prerequisite(s) not yet satisfied.",
     "missing_prerequisites": [{"course_id": 210, "prereq_type": "hard"}]}
  ],
  "risk_advisory": null,
  "graduation_bottlenecks": [{"course_id": 214, "course_code": "MATH201", "unlocks_count": 3}],
  "critical_path": [{"course_id": 214, "course_code": "MATH201", "course_name": "Calculus II"}]
}
```

## Example: POST .../students/1/simulate

Request:
```json
{"scenario": "register_course", "hypothetical_grade": "A", "credit_hours": 3}
```

Response:
```json
{
  "scenario": "register_course",
  "hypothetical_grade": "A", "credit_hours": 3,
  "current_cgpa": 3.0, "projected_cgpa": 3.048, "cgpa_delta": 0.048,
  "assumptions": [],
  "directional_impact": {
    "degree_progress_direction": "increases (one more course toward requirements, pending passing grade)",
    "health_score_direction": "likely improves (CGPA factor increases)",
    "risk_direction": "unchanged",
    "current_risk_level_for_reference": "low",
    "current_degree_progress_pct_for_reference": 50.0
  }
}
```

## Error response example: unknown strategy

```
GET /api/v1/recommendation-engine/students/1/semester-plan?strategy=bogus
422 Unprocessable Entity
{
  "detail": [
    {"type": "string_pattern_mismatch", "loc": ["query", "strategy"],
     "msg": "String should match pattern '^(aggressive|balanced|conservative)$'"}
  ]
}
```

## Authentication note

Same pattern as Module 1: get_current_user is used only to populate
audit-log actor fields; request-level auth is enforced by the existing
APIKeyMiddleware at the app level, consistent with every other Sprint
4 / Module 1 / Module 2 router in this codebase.
