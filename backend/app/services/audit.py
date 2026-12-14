from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from typing import Any
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AuditLog

GENESIS_HASH = "0" * 64


@dataclass(frozen=True, slots=True)
class AuditChainStatus:
    valid: bool
    total_entries: int
    latest_hash: str
    broken_at_id: int | None = None
    reason: str | None = None


def canonicalize_payload(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def format_timestamp(ts: datetime) -> str:
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    else:
        ts = ts.astimezone(timezone.utc)
    return ts.isoformat()


def compute_entry_hash(
    *,
    prev_hash: str,
    action: str,
    target_type: str,
    target_id: str,
    payload: dict[str, Any],
    created_at: datetime,
) -> str:
    """Compute SHA-256 of prev_hash + action + target_type + target_id + payload + created_at."""
    raw = (
        f"{prev_hash}"
        f"{action}"
        f"{target_type}"
        f"{target_id}"
        f"{canonicalize_payload(payload)}"
        f"{format_timestamp(created_at)}"
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def append_audit_log(
    db: Session,
    *,
    actor_user_id: uuid.UUID | None,
    action: str,
    target_type: str,
    target_id: str,
    payload: dict[str, Any],
    created_at: datetime | None = None,
) -> AuditLog:
    """Append an immutable entry to audit_logs linked via SHA-256 hash chain."""
    ts = created_at or datetime.now(timezone.utc)
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)

    stmt = select(AuditLog.entry_hash).order_by(AuditLog.id.desc()).limit(1)
    dialect_name = db.bind.dialect.name if db.bind is not None else ""
    if dialect_name == "postgresql":
        stmt = stmt.with_for_update()

    prev_hash = db.execute(stmt).scalar_one_or_none() or GENESIS_HASH
    entry_hash = compute_entry_hash(
        prev_hash=prev_hash,
        action=action,
        target_type=target_type,
        target_id=target_id,
        payload=payload,
        created_at=ts,
    )

    entry = AuditLog(
        actor_user_id=actor_user_id,
        action=action,
        target_type=target_type,
        target_id=target_id,
        payload=payload,
        prev_hash=prev_hash,
        entry_hash=entry_hash,
        created_at=ts,
    )
    db.add(entry)
    db.flush()
    return entry


def verify_audit_chain(db: Session) -> AuditChainStatus:
    """Verify the entire audit_logs SHA-256 hash chain from genesis to head."""
    rows = db.execute(select(AuditLog).order_by(AuditLog.id.asc())).scalars().all()
    if not rows:
        return AuditChainStatus(valid=True, total_entries=0, latest_hash=GENESIS_HASH)

    expected_prev = GENESIS_HASH
    for row in rows:
        if row.prev_hash != expected_prev:
            return AuditChainStatus(
                valid=False,
                total_entries=len(rows),
                latest_hash=rows[-1].entry_hash,
                broken_at_id=row.id,
                reason=f"prev_hash mismatch at id={row.id}",
            )
        recomputed = compute_entry_hash(
            prev_hash=row.prev_hash,
            action=row.action,
            target_type=row.target_type,
            target_id=row.target_id,
            payload=row.payload,
            created_at=row.created_at,
        )
        if row.entry_hash != recomputed:
            return AuditChainStatus(
                valid=False,
                total_entries=len(rows),
                latest_hash=rows[-1].entry_hash,
                broken_at_id=row.id,
                reason=f"entry_hash mismatch at id={row.id}",
            )
        expected_prev = row.entry_hash

    return AuditChainStatus(
        valid=True,
        total_entries=len(rows),
        latest_hash=rows[-1].entry_hash,
    )
