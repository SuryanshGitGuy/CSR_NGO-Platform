import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.main import app
from app.models import AuditLog, Organization, OrgType, User, UserRole
from app.services.audit import verify_audit_chain
from app.services.doc_extractor import (
    append_mismatch_warnings,
    clamp_confidence,
    extract_document_fields,
)
from seed import seed_database


@pytest.fixture(scope="module")
def client() -> TestClient:
    seed_database()
    return TestClient(app)


@pytest.fixture()
def mock_extraction_env(tmp_path, monkeypatch):
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("STORAGE_LOCAL_DIR", str(tmp_path))
    monkeypatch.setenv("AI_EXTRACTION_MODE", "mock")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()


def _login(client: TestClient, email: str, password: str = "Demo@1234") -> dict:
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


def _create_user(org_id, role: UserRole, prefix: str) -> str:
    db = SessionLocal()
    try:
        email = f"{prefix}_{uuid.uuid4().hex[:8]}@csrsevikaas.in"
        user = User(
            organization_id=org_id,
            full_name=f"Test {prefix}",
            email=email,
            password_hash=hash_password("Demo@1234"),
            role=role,
            is_active=True,
        )
        db.add(user)
        db.commit()
        return email
    finally:
        db.close()


def _register_and_upload_csr1(
    client: TestClient,
    *,
    doc_number: str,
    doc_type: str = "CSR_1",
) -> tuple[dict, str, str]:
    suffix = uuid.uuid4().hex[:8]
    ngo_reg = client.post(
        "/api/v1/orgs/register",
        json={
            "organization_name": f"Extract Test NGO {suffix}",
            "org_type": "NGO",
            "registration_cin_or_darpan": f"RJ/2026/EXT{suffix}",
            "full_name": "Asha Verma",
            "email": f"ngo_ext_{suffix}@example.org",
            "password": "Password@123",
            "ngo_profile": {
                "summary": "Clean water extraction test org",
                "sectors": ["WATER"],
                "schedule_vii_clauses": ["(i) Safe drinking water"],
                "states_districts": [{"state": "Rajasthan", "district": "Jaipur"}],
                "min_budget_inr": 500000,
                "max_budget_inr": 2500000,
                "active_engagement_visibility": "VERIFIED_COMPANIES",
            },
        },
    )
    assert ngo_reg.status_code == 201, ngo_reg.text
    ngo_data = ngo_reg.json()
    headers = {"Authorization": f"Bearer {ngo_data['access_token']}"}

    upload = client.post(
        "/api/v1/documents/upload",
        headers=headers,
        data={
            "doc_type": doc_type,
            "doc_number": doc_number,
            "valid_until": "2029-03-31",
        },
        files={"file": (f"{doc_type.lower()}_{suffix}.pdf", b"%PDF-1.4 sample cert", "application/pdf")},
    )
    assert upload.status_code == 201, upload.text
    doc = upload.json()
    assert doc["review_status"] == "PENDING"
    assert doc["extracted_fields"] is None
    assert doc["extraction_confidence"] is None
    return ngo_data, doc["id"], doc["file_path"]


def test_clamp_confidence_and_unsupported_doc_type(mock_extraction_env) -> None:
    assert clamp_confidence(1.7) == 1.0
    assert clamp_confidence(-0.4) == 0.0
    assert clamp_confidence("0.825") == 0.825
    assert clamp_confidence("invalid") == 0.0

    skipped = extract_document_fields("/uploads/documents/auth.pdf", "AUTH_LETTER")
    assert skipped["doc_type"] == "AUTH_LETTER"
    assert skipped["source"] == "unsupported"
    assert skipped["confidence"] == 0.0
    assert skipped["mismatches"] == []

    sample = {
        "doc_type": "CSR_1",
        "doc_number": "CSR00099999",
        "mismatches": [],
        "confidence": 1.25,
    }
    flagged = append_mismatch_warnings(sample, "CSR00011111")
    assert flagged["confidence"] == 1.0
    assert len(flagged["mismatches"]) == 1
    assert "CSR00011111" in flagged["mismatches"][0]
    assert "CSR00099999" in flagged["mismatches"][0]


def test_mock_extraction_updates_document_and_audit_log(
    client: TestClient, mock_extraction_env
) -> None:
    ngo_data, doc_id, _ = _register_and_upload_csr1(client, doc_number="CSR00000001")
    ngo_headers = {"Authorization": f"Bearer {ngo_data['access_token']}"}

    # Owning NGO_ADMIN can trigger extraction right after upload
    resp = client.post(f"/api/v1/documents/{doc_id}/extract", headers=ngo_headers)
    assert resp.status_code == 200, resp.text
    updated = resp.json()

    # Never silently approves document
    assert updated["review_status"] == "PENDING"
    assert updated["extraction_confidence"] is not None
    assert 0.0 <= updated["extraction_confidence"] <= 1.0

    fields = updated["extracted_fields"]
    assert fields is not None
    assert fields["doc_type"] == "CSR_1"
    assert fields["source"] == "mock_fallback"
    assert fields["doc_number"] is not None
    assert fields["issuing_authority"] is not None

    # Mismatch warning should be recorded because mock CSR number != submitted CSR00000001
    assert len(fields["mismatches"]) >= 1
    assert any("mismatch" in msg.lower() for msg in fields["mismatches"])

    # GET endpoint exposes extracted_fields and extraction_confidence
    fetched = client.get(f"/api/v1/documents/{doc_id}", headers=ngo_headers)
    assert fetched.status_code == 200
    assert fetched.json()["extracted_fields"]["source"] == "mock_fallback"
    assert fetched.json()["extraction_confidence"] == updated["extraction_confidence"]

    # Audit log row created and SHA-256 chain remains valid
    db = SessionLocal()
    try:
        audit_row = db.execute(
            select(AuditLog)
            .where(
                AuditLog.action == "DOC_AI_EXTRACTED",
                AuditLog.target_type == "document",
                AuditLog.target_id == doc_id,
            )
            .order_by(AuditLog.id.desc())
        ).scalars().first()
        assert audit_row is not None
        assert audit_row.payload["doc_type"] == "CSR_1"
        assert audit_row.payload["source"] == "mock_fallback"
        assert audit_row.payload["confidence"] == updated["extraction_confidence"]

        chain = verify_audit_chain(db)
        assert chain.valid is True, f"Audit chain broken: {chain}"
    finally:
        db.close()


def test_platform_verifier_can_extract_and_rbac_blocks_unauthorized(
    client: TestClient, mock_extraction_env
) -> None:
    ngo_data, doc_id, _ = _register_and_upload_csr1(
        client, doc_number="12A-MISMATCH-999", doc_type="REG_12A"
    )
    ngo_org_id = uuid.UUID(ngo_data["organization"]["id"])

    # Create a VIEWER and NGO_USER inside the same org
    viewer_email = _create_user(ngo_org_id, UserRole.VIEWER, "viewer")
    ngo_user_email = _create_user(ngo_org_id, UserRole.NGO_USER, "ngouser")

    viewer_headers = {
        "Authorization": f"Bearer {_login(client, viewer_email)['access_token']}"
    }
    ngo_user_headers = {
        "Authorization": f"Bearer {_login(client, ngo_user_email)['access_token']}"
    }
    other_ngo_headers = {
        "Authorization": f"Bearer {_login(client, 'ngo@jaldhara.example.org')['access_token']}"
    }
    company_headers = {
        "Authorization": f"Bearer {_login(client, 'csr@aravalli.example.com')['access_token']}"
    }
    verifier_headers = {
        "Authorization": f"Bearer {_login(client, 'admin@csrsevikaas.in')['access_token']}"
    }

    for unauthorized_headers in (
        viewer_headers,
        ngo_user_headers,
        other_ngo_headers,
        company_headers,
    ):
        denied = client.post(
            f"/api/v1/documents/{doc_id}/extract", headers=unauthorized_headers
        )
        assert denied.status_code == 403, f"Expected 403, got {denied.status_code}: {denied.text}"

    # PLATFORM_VERIFIER succeeds
    ok = client.post(f"/api/v1/documents/{doc_id}/extract", headers=verifier_headers)
    assert ok.status_code == 200, ok.text
    body = ok.json()
    assert body["review_status"] == "PENDING"
    assert body["extracted_fields"]["doc_type"] == "REG_12A"
    assert body["extracted_fields"]["source"] == "mock_fallback"
    assert any("12A-MISMATCH-999" in m for m in body["extracted_fields"]["mismatches"])
