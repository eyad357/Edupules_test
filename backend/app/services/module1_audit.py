"""
Edupules — Person 2 / Module 1 Enterprise: Audit Logging
===========================================================
Reuses the existing audit infrastructure end to end:
  - Table:   AcademicAuditEntry (app/models/sprint4_models.py)
  - Writer:  AuditService.log()  (app/services/sprint4_services.py)
  - Enum:    AuditActionEnum, additively extended with 4 new values
             (see migration 013_module1_enterprise_audit_actions.sql)

No second audit table or log file is introduced. Every Module 1 view
event flows through the same `academic_audit_entries` table that Sprint
4 already writes grade/status/progress changes into, so a single query
against that one table gives a complete picture of "who looked at or
changed what, and when" for a given student.

`entity_type` carries which specific Module 1 view/action fired (e.g.
"academic_profile", "risk_summary", "advisor_snapshot"), so we don't
need a dozen new enum values — just the 4 categories below plus a
free-text discriminator, mirroring how NOTE_ADDED/entity_type already
works for registrar notes.
"""

from __future__ import annotations

from typing import Optional
from sqlalchemy.orm import Session

from app.models.sprint4_models import AuditActionEnum
from app.services.sprint4_services import AuditService


class Module1AuditService:

    @staticmethod
    def log_view(
        db: Session,
        student_id: int,
        view_name: str,
        actor_id: Optional[int] = None,
        actor_role: Optional[str] = None,
        correlation_id: Optional[str] = None,
    ) -> None:
        """
        view_name examples: "academic_profile", "academic_summary",
        "risk_summary", "academic_timeline", "kpi", "credit_analysis", etc.
        """
        AuditService.log(
            db,
            student_id=student_id,
            action=AuditActionEnum.MODULE1_VIEW_ACCESSED,
            entity_type=view_name,
            reason=f"Correlation-Id: {correlation_id}" if correlation_id else None,
            actor_id=actor_id,
            actor_role=actor_role,
        )
        db.commit()

    @staticmethod
    def log_advisor_access(
        db: Session,
        student_id: int,
        advisor_id: int,
        correlation_id: Optional[str] = None,
    ) -> None:
        AuditService.log(
            db,
            student_id=student_id,
            action=AuditActionEnum.ADVISOR_SNAPSHOT_ACCESSED,
            entity_type="advisor_snapshot",
            entity_id=advisor_id,
            reason=f"Correlation-Id: {correlation_id}" if correlation_id else None,
            actor_id=advisor_id,
            actor_role="advisor",
        )
        db.commit()

    @staticmethod
    def log_health_score_generated(
        db: Session, student_id: int, actor_id: Optional[int] = None,
        actor_role: Optional[str] = None, correlation_id: Optional[str] = None,
    ) -> None:
        AuditService.log(
            db,
            student_id=student_id,
            action=AuditActionEnum.HEALTH_SCORE_GENERATED,
            entity_type="academic_health_score",
            reason=f"Correlation-Id: {correlation_id}" if correlation_id else None,
            actor_id=actor_id,
            actor_role=actor_role,
        )
        db.commit()

    @staticmethod
    def log_insights_generated(
        db: Session, student_id: int, actor_id: Optional[int] = None,
        actor_role: Optional[str] = None, correlation_id: Optional[str] = None,
    ) -> None:
        AuditService.log(
            db,
            student_id=student_id,
            action=AuditActionEnum.INSIGHTS_GENERATED,
            entity_type="academic_insights",
            reason=f"Correlation-Id: {correlation_id}" if correlation_id else None,
            actor_id=actor_id,
            actor_role=actor_role,
        )
        db.commit()
