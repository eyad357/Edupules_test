-- ============================================================
-- EduGuard AI — Curriculum Audit & Correction
-- ============================================================
-- File        : 013_curriculum_audit_correction.sql
-- Description : Cross-references the live course catalog and
--               prerequisite graph (seeded by 006/007) against
--               the four official NMU curriculum documents and
--               corrects every discrepancy found. Idempotent —
--               safe to re-run.
--
-- Source of truth documents:
--   - Track_Courses_List (Original)            -> study plan
--   - Courses_Pre-requisites (Core & Elective)  -> prerequisites
--   - Courses with no pre-requisites            -> baseline set
--   - Important_Courses_Post-requisite          -> cross-check
--
-- Bugs found and fixed here:
--   1. CSE212 (Theory of Computation & Compilers) was seeded
--      with prerequisite CSE015, but the official post-requisite
--      document explicitly lists CSE212 as unlocked by CSE014
--      (the seed's own course_postrequisites table already had
--      this correct — course_prerequisites disagreed with it).
--   2. CSE313 (Mobile Development) had TWO conflicting
--      prerequisite rows inserted by different migration files
--      (006: CSE015, 007: CSE211), which combined under AND
--      logic to wrongly require both. Official doc confirms only
--      CSE015.
--   3. Pass/Fail courses (Field Training 1/2, Graduation Project
--      1/2) were left with counts_in_cgpa = TRUE (schema
--      default), contradicting their own is_pass_fail = TRUE flag
--      and the grade_scale policy that P/F grades carry no
--      quality points.
--   4. Elective pool courses (the 22 E1/E2/E3 courses) lost their
--      curriculum_level / plan_semester / contact-hour figures
--      because 006 inserted them first without those columns, and
--      007's ON CONFLICT DO UPDATE clause never included them —
--      so the later, more complete values from 007 were silently
--      discarded on every re-run.
--   5. Repeated-course CGPA handling: per instruction, only the
--      highest-grade attempt per course counts toward GPA/CGPA;
--      earlier attempts remain stored for history but are flagged
--      out of the CGPA calculation.
-- ============================================================

DO $$
BEGIN
    RAISE NOTICE 'Starting curriculum audit correction...';
END $$;

-- ============================================================
-- FIX 1 — CSE212 prerequisite: CSE014, not CSE015
-- ============================================================
DELETE FROM course_prerequisites
WHERE course_id       = (SELECT id FROM courses WHERE code = 'CSE212')
  AND prerequisite_id = (SELECT id FROM courses WHERE code = 'CSE015');

INSERT INTO course_prerequisites (course_id, prerequisite_id, prereq_type, min_grade, logic_group, logic_type)
SELECT c.id, p.id, 'hard', 60.00, 1, 'AND'
FROM courses c, courses p
WHERE c.code = 'CSE212' AND p.code = 'CSE014'
ON CONFLICT (course_id, prerequisite_id) DO NOTHING;

-- ============================================================
-- FIX 2 — CSE313 prerequisite: CSE015 only, remove bogus CSE211 edge
-- ============================================================
DELETE FROM course_prerequisites
WHERE course_id       = (SELECT id FROM courses WHERE code = 'CSE313')
  AND prerequisite_id = (SELECT id FROM courses WHERE code = 'CSE211');

INSERT INTO course_prerequisites (course_id, prerequisite_id, prereq_type, min_grade, logic_group, logic_type)
SELECT c.id, p.id, 'hard', 60.00, 1, 'AND'
FROM courses c, courses p
WHERE c.code = 'CSE313' AND p.code = 'CSE015'
ON CONFLICT (course_id, prerequisite_id) DO NOTHING;

-- ============================================================
-- FIX 3 — Pass/Fail courses must not carry CGPA quality points
-- Field Training 1/2 and Graduation Project 1/2 are graded P/F
-- in the official plan; they count toward credit hours and
-- graduation requirements, but never toward GPA/CGPA.
-- ============================================================
UPDATE courses
SET is_pass_fail   = TRUE,
    counts_in_cgpa = FALSE
WHERE code IN ('CSE191', 'CSE292', 'CSE493', 'CSE494');

-- ============================================================
-- FIX 4 — Restore full curriculum placement + contact-hour data
-- for the 22 elective-pool courses (E1/E2/E3), per the official
-- Study Plan elective table and elective list (page 4/5).
-- ============================================================
UPDATE courses SET curriculum_level = 4, plan_semester = 7,
    lct_hours = 2, lab_hours = 3, tut_hours = 0, contact_hours = 5,
    swl_hours = 150, ects_credits = 6, credits = 3, category = 'elective'
WHERE code IN ('ELE432', 'CSE271', 'CSE272', 'CSE281', 'CSE344', 'AIE241');

UPDATE courses SET curriculum_level = 4, plan_semester = 8,
    lct_hours = 2, lab_hours = 3, tut_hours = 0, contact_hours = 5,
    swl_hours = 150, ects_credits = 6, credits = 3, category = 'elective'
WHERE code IN ('CSE322', 'CSE424', 'CSE426', 'CSE453', 'CSE455', 'CSE464',
               'CSE478', 'AIE231', 'AIE314', 'AIE322', 'AIE332', 'AIE342',
               'AIE343', 'AIE424', 'AIE425', 'CSE467');

-- Make sure every elective keeps its slot label (any of E1/E2/E3)
UPDATE courses SET slot_label = 'E1:E3'
WHERE category = 'elective' AND (slot_label IS NULL OR slot_label = '');

-- ============================================================
-- FIX 5 — Remove the stray AIE213 prerequisite edges.
-- AIE213 (Optimization Techniques) is not part of the CS-SE
-- track's core list or its 22-course elective pool in the
-- official study plan, so it has no business in this track's
-- prerequisite graph. (No-op if the course row doesn't exist.)
-- ============================================================
DELETE FROM course_prerequisites
WHERE course_id IN (SELECT id FROM courses WHERE code = 'AIE213');

-- ============================================================
-- FIX 6 — Co-requisite/min-grade audit
-- None of the four official documents specify a co-requisite
-- relationship or a minimum passing grade above the standard
-- 60% threshold for any CS-SE track course. All edges therefore
-- correctly remain prereq_type = 'hard', min_grade = 60.00. No
-- changes required; left as an explicit, documented no-op so the
-- next person doesn't have to re-derive this.
-- ============================================================

-- ============================================================
-- FIX 7 — Repeated-course CGPA policy: only the highest-grade
-- attempt counts. Apply to any historical attempts already in
-- the table (safe no-op on a fresh database with no attempts yet).
-- For each (student, course), keep counts_in_cgpa = TRUE only on
-- the attempt with the highest grade_points; mark every other
-- attempt for that course as not counting (history is preserved,
-- nothing is deleted).
-- ============================================================
WITH best_attempt AS (
    SELECT DISTINCT ON (student_id, course_id)
        id
    FROM student_course_attempts
    WHERE result IN ('passed', 'failed')  -- exclude in_progress/withdrawn/incomplete from comparison
    ORDER BY student_id, course_id, grade_points DESC NULLS LAST, attempt_number DESC
)
UPDATE student_course_attempts sca
SET counts_in_cgpa = (sca.id IN (SELECT id FROM best_attempt)),
    is_improvement_attempt = (sca.attempt_number > 1)
WHERE sca.result IN ('passed', 'failed');

-- ============================================================
-- VALIDATION QUERIES (read-only — run manually to verify)
-- ============================================================
-- 1. Every course should have a level + semester (except university
--    placeholders which are intentionally generic):
--    SELECT code, name, curriculum_level, plan_semester FROM courses
--    WHERE curriculum_level IS NULL OR plan_semester IS NULL;
--
-- 2. No course should have more than one prerequisite chain that
--    contradicts the post-requisite table:
--    SELECT cp.course_id, c1.code AS course, c2.code AS prereq
--    FROM course_prerequisites cp
--    JOIN courses c1 ON c1.id = cp.course_id
--    JOIN courses c2 ON c2.id = cp.prerequisite_id
--    WHERE NOT EXISTS (
--        SELECT 1 FROM course_postrequisites cpr
--        WHERE cpr.course_id = cp.prerequisite_id AND cpr.postreq_id = cp.course_id
--    );
--
-- 3. Pass/fail courses must not count in CGPA:
--    SELECT code, name, is_pass_fail, counts_in_cgpa FROM courses
--    WHERE is_pass_fail = TRUE AND counts_in_cgpa = TRUE;
--
-- 4. Elective pool completeness (should return 22 rows):
--    SELECT code, name, curriculum_level, plan_semester, contact_hours
--    FROM courses WHERE category = 'elective' ORDER BY code;

DO $$
BEGIN
    RAISE NOTICE 'Curriculum audit correction complete.';
END $$;
