from datetime import datetime, timezone
from pathlib import Path
import uuid

import pytest

from app.core.security import create_access_token, decode_access_token, hash_password, verify_password
from app.db.base import Base
from app.models import (
    AuditLog,
    Document,
    Engagement,
    Evidence,
    MetricSet,
    Milestone,
    NGOProfile,
    Organization,
    Review,
    ScoreSnapshot,
    StatusReport,
    Ticket,
    User,
    UserRole,
)
from app.services.audit import GENESIS_HASH, compute_entry_hash
from app.services.storage import LocalStorageBackend, compute_sha256


def test_all_13_tables_registered() -> None:
    expected_tables = {
        "organizations",
        "users",
        "ngo_profiles",
        "documents",
        "engagements",
        "milestones",
        "evidence",
        "status_reports",
        "metric_sets",
        "reviews",
        "tickets",
        "score_snapshots",
        "audit_logs",
    }
    assert expected_tables == set(Base.metadata.tables.keys())


def test_password_and_jwt_roundtrip() -> None:
    hashed = hash_password("Demo@1234")
    assert verify_password("Demo@1234", hashed) is True
    assert verify_password("WrongPass", hashed) is False

    uid = str(uuid.uuid4())
    org_id = str(uuid.uuid4())
    token = create_access_token(
        subject=uid,
        organization_id=org_id,
        role=UserRole.PLATFORM_VERIFIER,
    )
    claims = decode_access_token(token)
    assert claims.sub == uid
    assert claims.org_id == org_id
    assert claims.role == UserRole.PLATFORM_VERIFIER


def test_local_storage_computes_sha256_and_prevents_traversal(tmp_path: Path) -> None:
    storage = LocalStorageBackend(tmp_path)
    payload = b"CSR-1 certificate bytes"
    stored = storage.save(
        payload,
        key="documents/test_org/csr1.pdf",
        content_type="application/pdf",
        original_filename="csr1.pdf",
    )
    assert stored.file_sha256 == compute_sha256(payload)
    assert len(stored.file_sha256) == 64
    assert stored.file_path == "/uploads/documents/test_org/csr1.pdf"
    assert storage.exists(stored.file_path)
    assert storage.read(stored.file_path) == payload

    with pytest.raises(ValueError):
        storage.save(b"bad", key="../../outside.txt")


def test_audit_hash_chain_deterministic() -> None:
    ts = datetime(2026, 12, 14, 12, 0, 0, tzinfo=timezone.utc)
    h1 = compute_entry_hash(
        prev_hash=GENESIS_HASH,
        action="DOC_APPROVED",
        target_type="document",
        target_id="doc-1",
        payload={"doc_type": "CSR_1", "valid": True},
        created_at=ts,
    )
    h2 = compute_entry_hash(
        prev_hash=GENESIS_HASH,
        action="DOC_APPROVED",
        target_type="document",
        target_id="doc-1",
        payload={"valid": True, "doc_type": "CSR_1"},
        created_at=ts,
    )
    assert h1 == h2
    assert len(h1) == 64
