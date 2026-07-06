# APPLY INSTRUCTIONS — Person 2 / Module 1 Enterprise v2

## What this delivers

Extends the existing Module 1 baseline (10 endpoints) with 6 new
enterprise endpoints — KPI, Health Score, Insights, Trends, Advisor
Snapshot, Advisor Attention List — plus audit logging on every read,
a performance fix (N+1 query removed), expanded OpenAPI documentation,
integration tests, and this report set.

## Install

From the repository root:

```bash
tar -xzf Edupules_Person2_Module1_Enterprise_v2.tar.gz --strip-components=1
```

This places/replaces:

```
backend/main.py                                            (replaced, identical to v1)
backend/app/models/sprint4_models.py                        (replaced — additive enum values only)
backend/app/services/module1_academic_intelligence.py        (replaced — N+1 fix + pagination)
backend/app/services/module1_config.py                       (new)
backend/app/services/module1_kpi_service.py                  (new)
backend/app/services/module1_health_score_service.py         (new)
backend/app/services/module1_insights_service.py             (new)
backend/app/services/module1_trends_service.py               (new)
backend/app/services/module1_advisor_service.py              (new)
backend/app/services/module1_audit.py                         (new)
backend/app/schemas/module1_schemas.py                        (replaced — 6 schemas appended)
backend/app/routers/module1_router.py                         (replaced — 6 endpoints appended)
database/013_module1_enterprise_audit_actions.sql             (new)
tests/test_module1_academic_intelligence.py                   (replaced, unchanged content)
tests/test_module1_enterprise.py                               (new)
tests/test_module1_integration.py                               (new)
```

Then:

```bash
git status
git add .
git commit -m "Person 2 - Module 1 Enterprise v2"
git push
```

No manual file copying, merging, or editing is required.

## Database

**One migration is required** — and it is a pure enum extension:

```bash
psql -U <user> -d <database> -f database/013_module1_enterprise_audit_actions.sql
```

This adds 4 new labels to the existing `audit_action` Postgres enum
type (`module1_view_accessed`, `advisor_snapshot_accessed`,
`health_score_generated`, `insights_generated`). It does not create,
drop, or alter any table, and does not touch a single existing row.
It is safe to run against a live database with existing
`academic_audit_entries` rows. See `IMPLEMENTATION_REPORT.md` for why
this was necessary rather than optional.

If you don't run this migration, every Module 1 read endpoint still
works — audit logging is wrapped in a try/except (see
`module1_router.py::_audit`) so a missing enum value degrades to a
logged warning, not a 500.

## Verify after applying

```bash
cd backend
pip install -r requirements.txt
pytest ../tests/test_module1_academic_intelligence.py \
       ../tests/test_module1_enterprise.py \
       ../tests/test_module1_integration.py -v
uvicorn main:app --reload
```

Open `http://localhost:8000/docs` and confirm the
**"Person 2 — Module 1: Student Academic Intelligence"** tag shows 16
endpoints (10 from v1 + 6 new), each with a filled-in description and
example responses.

## Rollback

```bash
git revert <this commit>
```

The only pre-existing files touched are `backend/main.py` (unchanged
from v1, so nothing to revert there specifically), `backend/app/models/sprint4_models.py`
(revert removes the 4 appended enum lines — safe, since nothing else
in the codebase can be using values that didn't exist before this
delivery), `backend/app/schemas/module1_schemas.py`, and
`backend/app/routers/module1_router.py` (both from v1, extended here).
The database migration is one-directional by design (Postgres does not
support dropping individual enum values); if you must fully undo it,
recreate the enum type without the 4 new labels in a maintenance
window — not expected to be necessary since the new labels are inert
until Module 1 code writes them.

## New endpoints delivered (in addition to v1's 10)

| Method | Path |
|---|---|
| GET | `/api/v1/academic-intelligence/students/{id}/kpi` |
| GET | `/api/v1/academic-intelligence/students/{id}/health-score` |
| GET | `/api/v1/academic-intelligence/students/{id}/insights` |
| GET | `/api/v1/academic-intelligence/students/{id}/trends` |
| GET | `/api/v1/academic-intelligence/advisors/{advisor_id}/students/{student_id}/snapshot` |
| GET | `/api/v1/academic-intelligence/advisors/{advisor_id}/students-requiring-attention` |
