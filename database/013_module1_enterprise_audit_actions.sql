-- ═══════════════════════════════════════════════════════════════════════════
-- 013_module1_enterprise_audit_actions.sql
-- Person 2 / Module 1 Enterprise — Additive audit action values
-- ═══════════════════════════════════════════════════════════════════════════
--
-- Purpose: allow app.services.module1_audit.Module1AuditService to reuse the
-- existing academic_audit_entries table / AuditService.log() instead of
-- building a second audit system, per delivery instructions.
--
-- This migration ONLY adds new enum labels. It does not drop, rename, or
-- reorder any existing value, does not touch any existing row, and does not
-- change the academic_audit_entries table shape in any way.
--
-- Postgres requires each ADD VALUE to run outside of the transaction block
-- that first uses it, so this file intentionally contains nothing but the
-- ALTER TYPE statements — run it as its own migration step, as usual.

ALTER TYPE audit_action ADD VALUE IF NOT EXISTS 'module1_view_accessed';
ALTER TYPE audit_action ADD VALUE IF NOT EXISTS 'advisor_snapshot_accessed';
ALTER TYPE audit_action ADD VALUE IF NOT EXISTS 'health_score_generated';
ALTER TYPE audit_action ADD VALUE IF NOT EXISTS 'insights_generated';
