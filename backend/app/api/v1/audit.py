from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import PLATFORM_ADMIN_ROLES, require_roles
from app.db.session import get_db
from app.models import AuditLog, User
from app.schemas.common import AuditChainVerifyOut, AuditLogOut
from app.services.audit import verify_audit_chain

router = APIRouter(prefix="/audit-logs", tags=["Audit Logs"])


@router.get("", response_model=list[AuditLogOut])
def list_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(require_roles(*PLATFORM_ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> list[AuditLogOut]:
    rows = db.execute(
        select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)
    ).scalars().all()
    return [AuditLogOut.model_validate(r) for r in rows]


@router.get("/verify", response_model=AuditChainVerifyOut)
def verify_chain(
    current_user: User = Depends(require_roles(*PLATFORM_ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> AuditChainVerifyOut:
    result = verify_audit_chain(db)
    return AuditChainVerifyOut(
        valid=result.valid,
        total_entries=result.total_entries,
        latest_hash=result.latest_hash,
        broken_at_id=result.broken_at_id,
        reason=result.reason,
    )
