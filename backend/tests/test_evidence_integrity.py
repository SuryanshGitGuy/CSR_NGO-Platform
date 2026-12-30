import io
import uuid
import os

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.main import app
from app.models import AuditLog, Organization, User, UserRole
from app.services.audit import verify_audit_chain
from app.services.evidence_integrity import compute_hamming_distance
from seed import seed_database


def _make_patterned_image(
    *,
    size: tuple[int, int] = (128, 128),
    seed_offset: int = 0,
    fmt: str = "PNG",
    quality: int = 90,
) -> bytes:
    """Create a synthetic image with a distinct gradient/shape pattern for deterministic dHash tests."""
    img = Image.new("RGB", size, color=(20, 40, 80))
    draw = ImageDraw.Draw(img)
    for x in range(0, size[0], 16):
        shade = (x * 2 + seed_offset) % 256
        draw.rectangle([x, 0, x + 15, size[1]], fill=(shade, (shade + 60) % 256, (255 - shade) % 256))
    draw.ellipse([16, 16, size[0] - 16, size[1] - 16], fill=(240, 210, 60))
    buf = io.BytesIO()
    if fmt.upper() == "JPEG":
        img.save(buf, format="JPEG", quality=quality)
    else:
        img.save(buf, format=fmt)
    return buf.getvalue()


def _make_contrasting_image() -> bytes:
    """Create a visually distinct image with an inverted checkerboard pattern."""
    img = Image.new("RGB", (128, 128), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    for y in range(0, 128, 16):
        for x in range(0, 128, 16):
            if ((x // 16) + (y // 16)) % 2 == 0:
                draw.rectangle([x, y, x + 15, y + 15], fill=(0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_compute_hamming_distance_unit() -> None:
    assert compute_hamming_distance("0000000000000000", "0000000000000000") == 0
    assert compute_hamming_distance("ffffffffffffffff", "FFFFFFFFFFFFFFFF") == 0
    assert compute_hamming_distance("0000000000000000", "0000000000000001") == 1
    assert compute_hamming_distance("0000000000000000", "00000000000000ff") == 8
    assert compute_hamming_distance("0000000000000000", "ffffffffffffffff") == 64

    for bad_a, bad_b in (
        ("", "0000000000000000"),
        ("1234", "0000000000000000"),
        ("zzzzzzzzzzzzzzzz", "0000000000000000"),
        ("00000000000000000", "0000000000000000"),
    ):
        with pytest.raises(ValueError):
            compute_hamming_distance(bad_a, bad_b)


@pytest.fixture(scope="module")
def client() -> TestClient:
    seed_database()
    return TestClient(app)


@pytest.fixture()
def isolated_storage(tmp_path, monkeypatch):
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("STORAGE_LOCAL_DIR", str(tmp_path))
    monkeypatch.setenv("DHASH_EXACT_THRESHOLD", "0")
    monkeypatch.setenv("DHASH_NEAR_THRESHOLD", "8")
    get_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()


def _login(client: TestClient, email: str, password: str = "Demo@1234") -> dict:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()


def _create_viewer(org_name: str) -> str:
    db = SessionLocal()
    try:
        org = db.query(Organization).filter(Organization.name == org_name).first()
        assert org is not None
        email = f"viewer_{uuid.uuid4().hex[:8]}@csrsevikaas.in"
        db.add(
            User(
                organization_id=org.id,
                full_name="Test Viewer",
                email=email,
                password_hash=hash_password("Demo@1234"),
                role=UserRole.VIEWER,
                is_active=True,
            )
        )
        db.commit()
        return email
    finally:
        db.close()


def test_duplicate_and_near_duplicate_detection_workflow(
    client: TestClient, isolated_storage
) -> None:
    comp_headers = {
        "Authorization": f"Bearer {_login(client, 'csr@aravalli.example.com')['access_token']}"
    }
    ngo_headers = {
        "Authorization": f"Bearer {_login(client, 'ngo@jaldhara.example.org')['access_token']}"
    }
    verifier_headers = {
        "Authorization": f"Bearer {_login(client, 'admin@csrsevikaas.in')['access_token']}"
    }
    other_ngo_headers = {
        "Authorization": f"Bearer {_login(client, 'ngo@shikshasetu.example.org')['access_token']}"
    }
    viewer_email = _create_viewer("Aravalli Engineering Ltd")
    viewer_headers = {
        "Authorization": f"Bearer {_login(client, viewer_email)['access_token']}"
    }

    db = SessionLocal()
    try:
        jaldhara = (
            db.query(Organization)
            .filter(Organization.name == "JalDhara Rural Foundation")
            .first()
        )
        assert jaldhara is not None
        jaldhara_id = str(jaldhara.id)
    finally:
        db.close()

    eng = client.post(
        "/api/v1/engagements",
        headers=comp_headers,
        json={
            "ngo_org_id": jaldhara_id,
            "title": f"Duplicate Check Site {uuid.uuid4().hex[:6]}",
            "sector": "WATER",
            "state": "Rajasthan",
            "district": "Jaipur",
            "budget_inr": 1200000,
            "milestones": [{"title": "Pump photo verification", "due_date": "2027-02-01"}],
        },
    )
    assert eng.status_code == 201, eng.text
    ms_id = eng.json()["milestones"][0]["id"]

    # 1. Unique image (no GPS) stays PENDING with match_count == 0
    buf_u = io.BytesIO()
    Image.frombytes("RGB", (64, 64), os.urandom(64 * 64 * 3)).save(buf_u, format="PNG")
    unique_bytes = buf_u.getvalue()
    up_unique = client.post(
        f"/api/v1/milestones/{ms_id}/evidence",
        headers=ngo_headers,
        data={
            "capture_method": "UPLOAD_WITH_EXIF",
            "beneficiary_consent_confirmed": "true",
        },
        files={"file": ("unique.png", unique_bytes, "image/png")},
    )
    assert up_unique.status_code == 201, up_unique.text
    unique_body = up_unique.json()
    assert unique_body["verification_status"] == "PENDING"
    assert unique_body["duplicate_check"]["match_count"] == 0
    assert unique_body["duplicate_check"]["is_flagged"] is False

    # 2. First patterned image
    buf_b = io.BytesIO()
    Image.frombytes("RGB", (128, 128), os.urandom(128 * 128 * 3)).save(buf_b, format="PNG")
    base_bytes = buf_b.getvalue()
    up_base = client.post(
        f"/api/v1/milestones/{ms_id}/evidence",
        headers=ngo_headers,
        data={
            "capture_method": "UPLOAD_WITH_EXIF",
            "beneficiary_consent_confirmed": "true",
        },
        files={"file": ("base.png", base_bytes, "image/png")},
    )
    assert up_base.status_code == 201, up_base.text
    base_id = up_base.json()["id"]

    # 3. Exact duplicate upload (same bytes) -> automatically FLAGGED + audit log
    up_exact = client.post(
        f"/api/v1/milestones/{ms_id}/evidence",
        headers=ngo_headers,
        data={
            "capture_method": "UPLOAD_WITH_EXIF",
            "beneficiary_consent_confirmed": "true",
        },
        files={"file": ("exact_copy.png", base_bytes, "image/png")},
    )
    assert up_exact.status_code == 201, up_exact.text
    exact_body = up_exact.json()
    exact_id = exact_body["id"]
    assert exact_body["verification_status"] == "FLAGGED"
    assert exact_body["duplicate_check"]["is_flagged"] is True
    assert exact_body["duplicate_check"]["match_count"] >= 1
    assert any(
        m["matched_evidence_id"] == base_id and m["match_type"] == "EXACT_SHA256"
        for m in exact_body["duplicate_check"]["matches"]
    )

    # 4. Resized & re-compressed JPEG copy (near-duplicate) -> automatically FLAGGED
    with Image.open(io.BytesIO(base_bytes)) as img:
        resized = img.resize((96, 96), Image.Resampling.LANCZOS).convert("RGB")
        buf = io.BytesIO()
        resized.save(buf, format="JPEG", quality=72)
        near_bytes = buf.getvalue()
    up_near = client.post(
        f"/api/v1/milestones/{ms_id}/evidence",
        headers=ngo_headers,
        data={
            "capture_method": "UPLOAD_WITH_EXIF",
            "beneficiary_consent_confirmed": "true",
        },
        files={"file": ("resized.jpg", near_bytes, "image/jpeg")},
    )
    assert up_near.status_code == 201, up_near.text
    near_body = up_near.json()
    assert near_body["verification_status"] == "FLAGGED"
    assert near_body["duplicate_check"]["is_flagged"] is True
    assert any(
        m["hamming_distance"] <= 8 and m["match_type"] in ("EXACT_DHASH", "NEAR_DHASH")
        for m in near_body["duplicate_check"]["matches"]
    )

    # 5. GET /api/v1/evidence/{id}/duplicates RBAC checks
    ok_verifier = client.get(
        f"/api/v1/evidence/{exact_id}/duplicates", headers=verifier_headers
    )
    assert ok_verifier.status_code == 200, ok_verifier.text
    assert ok_verifier.json()["is_flagged"] is True

    ok_company = client.get(
        f"/api/v1/evidence/{exact_id}/duplicates", headers=comp_headers
    )
    assert ok_company.status_code == 200

    ok_ngo_admin = client.get(
        f"/api/v1/evidence/{exact_id}/duplicates", headers=ngo_headers
    )
    assert ok_ngo_admin.status_code == 200

    denied_other_ngo = client.get(
        f"/api/v1/evidence/{exact_id}/duplicates", headers=other_ngo_headers
    )
    assert denied_other_ngo.status_code == 403

    denied_viewer = client.get(
        f"/api/v1/evidence/{exact_id}/duplicates", headers=viewer_headers
    )
    assert denied_viewer.status_code == 403

    # 6. Audit log entry recorded and chain intact
    db = SessionLocal()
    try:
        audit_row = db.execute(
            select(AuditLog).where(
                AuditLog.action == "EVIDENCE_DUPLICATE_FLAGGED",
                AuditLog.target_type == "evidence",
                AuditLog.target_id == exact_id,
            )
        ).scalars().first()
        assert audit_row is not None
        assert audit_row.payload["match_count"] >= 1
        assert base_id in audit_row.payload["matched_evidence_ids"]

        chain = verify_audit_chain(db)
        assert chain.valid is True, f"Audit chain broken: {chain}"
    finally:
        db.close()
