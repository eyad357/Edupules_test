# APPLY INSTRUCTIONS — Person 2 / Module 2: Recommendation Engine

## What this delivers

13 new endpoints under `/api/v1/recommendation-engine` implementing
course recommendations, dependency intelligence, semester planning
(3 strategies), academic roadmap (3 variants), summer planning,
what-if simulation, recommendation history, and recommendation
comparison — all composed from Module 1 and Sprint 4 engines with zero
duplicated GPA/CGPA/standing/risk/eligibility logic.

## Install

From the repository root:

```bash
tar -xzf Edupules_Person2_Module2_Recommendation_Engine.tar.gz --strip-components=1
```

This places/replaces:

```
backend/main.py                                              (replaced — 2-line addition on top of Module 1's)
backend/app/services/module2_config.py                       (new)
backend/app/services/module2_dependency_service.py            (new)
backend/app/services/module2_course_recommendation_service.py (new)
backend/app/services/module2_semester_planner_service.py       (new)
backend/app/services/module2_roadmap_service.py                (new)
backend/app/services/module2_summer_service.py                 (new)
backend/app/services/module2_whatif_service.py                 (new)
backend/app/services/module2_history_service.py                (new)
backend/app/schemas/module2_schemas.py                         (new)
backend/app/routers/module2_router.py                          (new)
tests/test_module2_recommendation_engine.py                    (new)
tests/test_module2_integration.py                              (new)
```

Then:

```bash
git status
git add .
git commit -m "Person 2 - Module 2 Recommendation Engine"
git push
```

No manual file copying, merging, or editing is required.

## Database

**No migration required.** Module 2 persists exclusively through the
already-existing `AdvisingPlan`/`AdvisingPlanItem` tables (created in
an earlier sprint). Nothing to run.

## Verify after applying

```bash
cd backend
pip install -r requirements.txt
pytest ../tests/test_module2_recommendation_engine.py \
       ../tests/test_module2_integration.py -v
uvicorn main:app --reload
```

Open `http://localhost:8000/docs` and confirm the
**"Person 2 — Module 2: Recommendation Engine"** tag shows 13
endpoints, each with a description and example responses, and that the
**"Person 2 — Module 1"** tag is still present with its 16 endpoints
unchanged.

## Rollback

```bash
git revert <this commit>
```

The only pre-existing file touched is `backend/main.py` (2 lines
added). If a semester plan was saved via `POST .../semester-plan/save`
before rollback, that `AdvisingPlan` row remains in the database (it's
a normal advising plan row, indistinguishable in storage from a
manually-created one except for `is_ai_generated=True`) — this is
expected and matches how any other advising-plan row would behave; no
special cleanup is needed unless you specifically want those rows gone.

## New endpoints delivered

| Method | Path |
|---|---|
| GET | `/api/v1/recommendation-engine/students/{id}/recommendations` |
| GET | `/api/v1/recommendation-engine/students/{id}/recommendations/{course_id}/explanation` |
| GET | `/api/v1/recommendation-engine/students/{id}/dependency-analysis` |
| GET | `/api/v1/recommendation-engine/students/{id}/semester-plan` |
| GET | `/api/v1/recommendation-engine/students/{id}/semester-plan/all` |
| POST | `/api/v1/recommendation-engine/students/{id}/semester-plan/save` |
| GET | `/api/v1/recommendation-engine/students/{id}/roadmap` |
| GET | `/api/v1/recommendation-engine/students/{id}/roadmap/all` |
| GET | `/api/v1/recommendation-engine/students/{id}/graduation-planning` |
| GET | `/api/v1/recommendation-engine/students/{id}/summer-plan` |
| POST | `/api/v1/recommendation-engine/students/{id}/simulate` |
| GET | `/api/v1/recommendation-engine/students/{id}/recommendation-history` |
| GET | `/api/v1/recommendation-engine/recommendation-comparison` |
