from datetime import date
import hashlib
import io
import uuid
import os

from fastapi.testclient import TestClient
from PIL import ExifTags, Image
from PIL.TiffImagePlugin import IFDRational
import pytest

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.main import app
from app.models import (
    Organization,
    OrgType,
    User,
    UserRole,
    VerificationStatus,
)
from app.services.audit import verify_audit_chain
from app.services.scoring import compute_bayesian_performance, compute_review_score
from seed import seed_database


def _make_jpeg_with_exif_gps() -> bytes:
    """Create a real JPEG image in memory with EXIF DateTimeOriginal and GPS coordinates (Jaipur)."""
    img = Image.frombytes("RGB", (32, 32), os.urandom(32 * 32 * 3))
    exif = Image.Exif()
    exif[ExifTags.Base.Make] = "CSRseVikaasTestCam"
    exif[ExifTags.Base.DateTimeOriginal] = "2026:12:14 10:30:00"

    # GPS IFD: 26 deg 54 min 44.64 sec N (26.9124), 75 deg 47 min 14.28 sec E (75.7873)
    gps_ifd = {
        1: "N",
        2: (IFDRational(26, 1), IFDRational(54, 1), IFDRational(4464, 100)),
        3: "E",
        4: (IFDRational(75, 1), IFDRational(47, 1), IFDRational(1428, 100)),
    }
    exif[ExifTags.IFD.GPSInfo] = gps_ifd

    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


@pytest.fixture(scope="module")
def client() -> TestClient:
    seed_database()
    return TestClient(app)


@pytest.fixture()
def isolated_storage(tmp_path, monkeypatch):
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("STORAGE_LOCAL_DIR", str(tmp_path))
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


def _create_platform_moderator(suffix: str) -> tuple[str, str]:
    db = SessionLocal()
    try:
        platform_org = (
            db.query(Organization)
            .filter(Organization.org_type == OrgType.PLATFORM)
            .first()
        )
        assert platform_org is not None
        email = f"mod_{suffix}@csrsevikaas.in"
        user = User(
            organization_id=platform_org.id,
            full_name=f"Moderator {suffix}",
            email=email,
            password_hash=hash_password("Demo@1234"),
            role=UserRole.MODERATOR,
            is_active=True,
        )
        db.add(user)
        db.commit()
        return email, "Demo@1234"
    finally:
        db.close()


def test_complete_end_to_end_csr_ngo_workflow(
    client: TestClient, isolated_storage
) -> None:
    suffix = uuid.uuid4().hex[:8]
    mod_email, mod_pass = _create_platform_moderator(suffix)

    # 1. Onboarding: Register NGO + Company in PENDING status
    ngo_email = f"ngo_{suffix}@example.org"
    ngo_reg = client.post(
        "/api/v1/orgs/register",
        json={
            "organization_name": f"Narmada Clean Water {suffix}",
            "org_type": "NGO",
            "registration_cin_or_darpan": f"MP/2026/{suffix}",
            "full_name": "Meera Joshi",
            "email": ngo_email,
            "password": "Password@123",
            "ngo_profile": {
                "summary": "Rural solar water kiosks and fluoride mitigation",
                "sectors": ["WATER"],
                "schedule_vii_clauses": ["(i) Safe drinking water"],
                "states_districts": [{"state": "Madhya Pradesh", "district": "Sehore"}],
                "min_budget_inr": 1000000,
                "max_budget_inr": 5000000,
                "active_engagement_visibility": "PRIVATE",
            },
        },
    )
    assert ngo_reg.status_code == 201, ngo_reg.text
    ngo_data = ngo_reg.json()
    assert ngo_data["organization"]["verification_status"] == "PENDING"
    assert ngo_data["user"]["role"] == "NGO_ADMIN"
    ngo_org_id = ngo_data["organization"]["id"]
    ngo_headers = {"Authorization": f"Bearer {ngo_data['access_token']}"}

    company_email = f"csr_{suffix}@example.com"
    comp_reg = client.post(
        "/api/v1/orgs/register",
        json={
            "organization_name": f"Vindhya Motors Ltd {suffix}",
            "org_type": "COMPANY",
            "registration_cin_or_darpan": f"L34100MP2026PLC{suffix}",
            "full_name": "Vikram Sethi",
            "email": company_email,
            "password": "Password@123",
        },
    )
    assert comp_reg.status_code == 201, comp_reg.text
    comp_data = comp_reg.json()
    assert comp_data["organization"]["verification_status"] == "PENDING"
    assert comp_data["user"]["role"] == "COMPANY_ADMIN"
    comp_headers = {"Authorization": f"Bearer {comp_data['access_token']}"}

    # 2. Multipart Document Upload + SHA-256 verification + Tiered Visibility
    uploaded_doc_ids: list[str] = []
    doc_payloads = [
        ("CSR_1", f"CSR-{suffix}", b"%PDF-1.4 CSR-1 test certificate bytes"),
        ("REG_12A", f"12A-{suffix}", b"%PDF-1.4 12A test certificate bytes"),
        ("REG_80G", f"80G-{suffix}", b"%PDF-1.4 80G test certificate bytes"),
    ]
    for dtype, dnum, raw_bytes in doc_payloads:
        up = client.post(
            "/api/v1/documents/upload",
            headers=ngo_headers,
            data={
                "doc_type": dtype,
                "doc_number": dnum,
                "valid_until": "2029-03-31",
            },
            files={"file": (f"{dtype.lower()}.pdf", raw_bytes, "application/pdf")},
        )
        assert up.status_code == 201, up.text
        body = up.json()
        assert body["file_sha256"] == hashlib.sha256(raw_bytes).hexdigest()
        assert body["review_status"] == "PENDING"
        uploaded_doc_ids.append(body["id"])

    # Tiered visibility: external company sees summary only (no file_path), download is 403
    comp_doc_list = client.get(
        f"/api/v1/orgs/{ngo_org_id}/documents", headers=comp_headers
    )
    assert comp_doc_list.status_code == 200
    for item in comp_doc_list.json():
        assert "file_path" not in item
        assert set(item.keys()) >= {
            "doc_type",
            "doc_number",
            "valid_until",
            "review_status",
        }

    comp_doc_meta = client.get(
        f"/api/v1/documents/{uploaded_doc_ids[0]}", headers=comp_headers
    )
    assert comp_doc_meta.status_code == 200
    assert "file_path" not in comp_doc_meta.json()

    comp_dl = client.get(
        f"/api/v1/documents/{uploaded_doc_ids[0]}/download", headers=comp_headers
    )
    assert comp_dl.status_code == 403

    # Owning NGO_ADMIN can download binary
    ngo_dl = client.get(
        f"/api/v1/documents/{uploaded_doc_ids[0]}/download", headers=ngo_headers
    )
    assert ngo_dl.status_code == 200
    assert ngo_dl.content == doc_payloads[0][2]

    # 3. PLATFORM_VERIFIER approves required docs -> NGO becomes VERIFIED & ScoreSnapshot updates
    verifier_login = _login(client, "admin@csrsevikaas.in")
    verifier_headers = {"Authorization": f"Bearer {verifier_login['access_token']}"}

    # Non-verifier cannot review documents
    forbidden_rev = client.patch(
        f"/api/v1/documents/{uploaded_doc_ids[0]}/review",
        headers=comp_headers,
        json={"review_status": "APPROVED"},
    )
    assert forbidden_rev.status_code == 403

    # PLATFORM_VERIFIER can download binary
    verifier_dl = client.get(
        f"/api/v1/documents/{uploaded_doc_ids[0]}/download", headers=verifier_headers
    )
    assert verifier_dl.status_code == 200

    for idx, doc_id in enumerate(uploaded_doc_ids):
        rev_resp = client.patch(
            f"/api/v1/documents/{doc_id}/review",
            headers=verifier_headers,
            json={"review_status": "APPROVED"},
        )
        assert rev_resp.status_code == 200, rev_resp.text
        res = rev_resp.json()
        if idx < 2:
            assert res["organization_verification_status"] == "PENDING"
        else:
            assert res["organization_verification_status"] == "VERIFIED"
            # DocsVerified (40) + ActiveValidity (20) + VerifiedEngagements (0) + CleanModeration (15) = 75
            assert res["latest_score"]["trust_score"] == 75.0

    # Also approve company AUTH_LETTER so company becomes VERIFIED
    comp_auth = client.post(
        "/api/v1/documents/upload",
        headers=comp_headers,
        data={"doc_type": "AUTH_LETTER", "doc_number": f"AUTH-{suffix}"},
        files={"file": ("auth.pdf", b"Board resolution letter", "application/pdf")},
    )
    assert comp_auth.status_code == 201
    comp_auth_rev = client.patch(
        f"/api/v1/documents/{comp_auth.json()['id']}/review",
        headers=verifier_headers,
        json={"review_status": "APPROVED"},
    )
    assert comp_auth_rev.status_code == 200
    assert comp_auth_rev.json()["organization_verification_status"] == "VERIFIED"

    # 4. NGO Search & Live Fit Ranking + active_engagement_visibility
    search_resp = client.get(
        "/api/v1/ngos/search",
        params={
            "sector": "WATER",
            "state": "Madhya Pradesh",
            "district": "Sehore",
            "min_budget": 1500000,
            "max_budget": 3000000,
            "verified_only": True,
        },
        headers=comp_headers,
    )
    assert search_resp.status_code == 200, search_resp.text
    hits = [h for h in search_resp.json() if h["organization"]["id"] == ngo_org_id]
    assert len(hits) == 1
    assert hits[0]["fit_score"] == 100.0
    assert hits[0]["trust_score"] == 75.0
    assert hits[0]["performance_score"] == 70.0
    assert hits[0]["confidence_level"] == "LOW"
    # Visibility is PRIVATE, so external company cannot see active_engagement_count
    assert hits[0]["active_engagement_count"] is None

    # NGO itself CAN see active_engagement_count
    ngo_self_search = client.get(
        "/api/v1/ngos/search",
        params={"sector": "WATER", "state": "Madhya Pradesh"},
        headers=ngo_headers,
    )
    assert ngo_self_search.status_code == 200
    self_hit = [
        h for h in ngo_self_search.json() if h["organization"]["id"] == ngo_org_id
    ][0]
    assert self_hit["active_engagement_count"] == 0

    # 5. Engagement State Machine (strict transitions + mutual confirmation)
    eng_create = client.post(
        "/api/v1/engagements",
        headers=comp_headers,
        json={
            "ngo_org_id": ngo_org_id,
            "title": f"Sehore Borewell Solarization {suffix}",
            "sector": "WATER",
            "state": "Madhya Pradesh",
            "district": "Sehore",
            "budget_inr": 2500000,
            "visibility": "VERIFIED_COMPANIES",
            "milestones": [
                {
                    "title": "Install 4 Solar Water Pumps",
                    "description": "Civil work and solar array commissioning",
                    "due_date": "2027-02-15",
                }
            ],
        },
    )
    assert eng_create.status_code == 201, eng_create.text
    eng = eng_create.json()
    eng_id = eng["id"]
    ms_id = eng["milestones"][0]["id"]
    assert eng["status"] == "REQUESTED"

    # Cannot skip REQUESTED -> ACTIVE or REQUESTED -> CONFIRMED
    bad_skip = client.patch(
        f"/api/v1/engagements/{eng_id}/status",
        headers=comp_headers,
        json={"status": "ACTIVE"},
    )
    assert bad_skip.status_code == 400

    # REQUESTED -> UNDER_DISCUSSION
    to_disc = client.patch(
        f"/api/v1/engagements/{eng_id}/status",
        headers=comp_headers,
        json={"status": "UNDER_DISCUSSION"},
    )
    assert to_disc.status_code == 200
    assert to_disc.json()["status"] == "UNDER_DISCUSSION"

    # Cannot transition to CONFIRMED without mutual confirmation
    bad_conf = client.patch(
        f"/api/v1/engagements/{eng_id}/status",
        headers=comp_headers,
        json={"status": "CONFIRMED"},
    )
    assert bad_conf.status_code == 400

    # Company confirms, still blocked until NGO confirms
    c_conf = client.post(f"/api/v1/engagements/{eng_id}/confirm", headers=comp_headers)
    assert c_conf.status_code == 200
    assert c_conf.json()["confirmed_by_company_at"] is not None
    assert c_conf.json()["confirmed_by_ngo_at"] is None

    still_blocked = client.patch(
        f"/api/v1/engagements/{eng_id}/status",
        headers=comp_headers,
        json={"status": "CONFIRMED"},
    )
    assert still_blocked.status_code == 400

    # NGO confirms -> now UNDER_DISCUSSION -> CONFIRMED -> ACTIVE succeeds
    n_conf = client.post(f"/api/v1/engagements/{eng_id}/confirm", headers=ngo_headers)
    assert n_conf.status_code == 200
    assert n_conf.json()["confirmed_by_ngo_at"] is not None

    to_conf = client.patch(
        f"/api/v1/engagements/{eng_id}/status",
        headers=ngo_headers,
        json={"status": "CONFIRMED"},
    )
    assert to_conf.status_code == 200
    assert to_conf.json()["status"] == "CONFIRMED"

    to_active = client.patch(
        f"/api/v1/engagements/{eng_id}/status",
        headers=comp_headers,
        json={"status": "ACTIVE"},
    )
    assert to_active.status_code == 200
    assert to_active.json()["status"] == "ACTIVE"

    # 6. Dual Status Reports (Company + NGO, private to participants) & Geotagged Evidence
    comp_rep = client.post(
        f"/api/v1/engagements/{eng_id}/reports",
        headers=comp_headers,
        json={
            "period_label": "Q4-2026",
            "completion_pct": 50,
            "structured_data": {
                "done": "First tranche disbursed",
                "remaining": "Site inspection",
                "blockers": "",
                "spend_inr": 1250000,
            },
        },
    )
    assert comp_rep.status_code == 201
    assert comp_rep.json()["author_side"] == "COMPANY"

    ngo_rep = client.post(
        f"/api/v1/engagements/{eng_id}/reports",
        headers=ngo_headers,
        json={
            "period_label": "Q4-2026",
            "completion_pct": 55,
            "structured_data": {
                "done": "4 borewells drilled and solar frames installed",
                "remaining": "TDS lab test",
                "blockers": "None",
                "spend_inr": 1200000,
            },
        },
    )
    assert ngo_rep.status_code == 201
    assert ngo_rep.json()["author_side"] == "NGO"

    # Both parties can list reports; uninvolved company gets 403
    reps_for_ngo = client.get(f"/api/v1/engagements/{eng_id}/reports", headers=ngo_headers)
    assert reps_for_ngo.status_code == 200
    assert len(reps_for_ngo.json()) == 2

    aravalli_login = _login(client, "csr@aravalli.example.com")
    aravalli_headers = {"Authorization": f"Bearer {aravalli_login['access_token']}"}
    outsider_reps = client.get(
        f"/api/v1/engagements/{eng_id}/reports", headers=aravalli_headers
    )
    assert outsider_reps.status_code == 403

    # Geotagged Evidence upload: must reject missing beneficiary consent
    jpeg_bytes = _make_jpeg_with_exif_gps()
    no_consent = client.post(
        f"/api/v1/milestones/{ms_id}/evidence",
        headers=ngo_headers,
        data={
            "capture_method": "UPLOAD_WITH_EXIF",
            "beneficiary_consent_confirmed": "false",
        },
        files={"file": ("site.jpg", jpeg_bytes, "image/jpeg")},
    )
    assert no_consent.status_code == 400

    ev_upload = client.post(
        f"/api/v1/milestones/{ms_id}/evidence",
        headers=ngo_headers,
        data={
            "capture_method": "UPLOAD_WITH_EXIF",
            "beneficiary_consent_confirmed": "true",
        },
        files={"file": ("site.jpg", jpeg_bytes, "image/jpeg")},
    )
    assert ev_upload.status_code == 201, ev_upload.text
    ev_body = ev_upload.json()
    assert ev_body["file_sha256"] == hashlib.sha256(jpeg_bytes).hexdigest()
    assert ev_body["perceptual_hash"] is not None
    assert abs(ev_body["latitude"] - 26.9124) < 0.001
    assert abs(ev_body["longitude"] - 75.7873) < 0.001
    assert ev_body["verification_status"] == "VERIFIED"

    # Milestone should now be SUBMITTED, company approves -> APPROVED
    eng_after_ev = client.get(f"/api/v1/engagements/{eng_id}", headers=comp_headers)
    assert eng_after_ev.status_code == 200
    assert eng_after_ev.json()["milestones"][0]["status"] == "SUBMITTED"

    ms_approve = client.patch(
        f"/api/v1/milestones/{ms_id}/status",
        headers=comp_headers,
        json={"status": "APPROVED"},
    )
    assert ms_approve.status_code == 200
    assert ms_approve.json()["status"] == "APPROVED"

    # 7. Scorecard Review, Bayesian Re-Scoring & Right-of-Reply Ticket
    core_scores = {
        "timeliness": 5,
        "budget_adherence": 5,
        "fund_transparency": 4,
        "evidence_quality": 5,
        "communication": 4,
        "compliance_hygiene": 5,
    }
    sector_scores = {
        "water_functionality_rate": 5,
        "households_reached_ratio": 5,
        "water_quality_testing": 4,
        "community_om_handover": 4,
    }

    # Cannot review ACTIVE engagement
    premature_rev = client.post(
        f"/api/v1/engagements/{eng_id}/reviews",
        headers=comp_headers,
        json={
            "metric_version": "1.0.0",
            "core_scores": core_scores,
            "sector_scores": sector_scores,
        },
    )
    assert premature_rev.status_code == 400

    # Complete engagement ACTIVE -> COMPLETED
    to_completed = client.patch(
        f"/api/v1/engagements/{eng_id}/status",
        headers=comp_headers,
        json={"status": "COMPLETED"},
    )
    assert to_completed.status_code == 200
    assert to_completed.json()["status"] == "COMPLETED"

    # NGO cannot submit review
    ngo_rev_attempt = client.post(
        f"/api/v1/engagements/{eng_id}/reviews",
        headers=ngo_headers,
        json={
            "metric_version": "1.0.0",
            "core_scores": core_scores,
            "sector_scores": sector_scores,
        },
    )
    assert ngo_rev_attempt.status_code == 403

    # Company submits version 1 review -> computes ScoreSnapshot with Bayesian shrinkage (k=2, P_prior=70)
    rev_submit = client.post(
        f"/api/v1/engagements/{eng_id}/reviews",
        headers=comp_headers,
        json={
            "metric_version": "1.0.0",
            "core_scores": core_scores,
            "sector_scores": sector_scores,
            "narrative_strengths": "All solar water pumps operational on time.",
            "narrative_weaknesses": "O&M handover register took extra follow-up.",
        },
    )
    assert rev_submit.status_code == 201, rev_submit.text
    rev_res = rev_submit.json()
    review_id = rev_res["review"]["id"]
    assert rev_res["review"]["version_number"] == 1
    assert rev_res["review"]["state"] == "PUBLISHED"
    raw_r = rev_res["review"]["computed_score"]
    expected_perf, expected_conf = compute_bayesian_performance([raw_r])
    assert rev_res["latest_score"]["performance_score"] == expected_perf
    assert rev_res["latest_score"]["confidence_level"] == expected_conf.value
    # 1 verified engagement adds +5 to 75 -> Trust Score = 80.0
    assert rev_res["latest_score"]["trust_score"] == 80.0

    # NGO raises right-of-reply + dispute Ticket
    ticket_create = client.post(
        "/api/v1/tickets",
        headers=ngo_headers,
        json={
            "review_id": review_id,
            "ngo_public_reply": "O&M register signed by Panchayat on 2026-12-10.",
            "dispute_reason": "community_om_handover evidence was submitted before closure.",
        },
    )
    assert ticket_create.status_code == 201, ticket_create.text
    ticket_id = ticket_create.json()["id"]
    assert ticket_create.json()["state"] == "OPEN"

    # Moderator moves ticket OPEN -> UNDER_REVIEW -> RESOLVED with adjusted sector score
    mod_login = _login(client, mod_email, mod_pass)
    mod_headers = {"Authorization": f"Bearer {mod_login['access_token']}"}

    mod_reviewing = client.patch(
        f"/api/v1/tickets/{ticket_id}/moderate",
        headers=mod_headers,
        json={
            "state": "UNDER_REVIEW",
            "decision_notes": "Verifying Panchayat O&M sign-off log.",
            "recalculate_score": False,
        },
    )
    assert mod_reviewing.status_code == 200
    assert mod_reviewing.json()["state"] == "UNDER_REVIEW"

    adjusted_sector = dict(sector_scores, community_om_handover=5)
    mod_resolve = client.patch(
        f"/api/v1/tickets/{ticket_id}/moderate",
        headers=mod_headers,
        json={
            "state": "RESOLVED",
            "decision_notes": "Verified Panchayat O&M minutes; upgraded community_om_handover to 5.",
            "adjusted_core_scores": core_scores,
            "adjusted_sector_scores": adjusted_sector,
            "recalculate_score": True,
        },
    )
    assert mod_resolve.status_code == 200, mod_resolve.text
    assert mod_resolve.json()["state"] == "RESOLVED"

    # Verify versioned reviews now show v1 SUPERSEDED and v2 PUBLISHED
    rev_history = client.get(
        f"/api/v1/engagements/{eng_id}/reviews", headers=comp_headers
    )
    assert rev_history.status_code == 200
    versions = rev_history.json()
    assert len(versions) == 2
    assert versions[0]["version_number"] == 2
    assert versions[0]["state"] == "PUBLISHED"
    assert versions[1]["version_number"] == 1
    assert versions[1]["state"] == "SUPERSEDED"
    assert versions[0]["computed_score"] > versions[1]["computed_score"]

    # Verify entire audit_logs SHA-256 hash chain remains intact
    db = SessionLocal()
    try:
        chain = verify_audit_chain(db)
        assert chain.valid is True, f"Broken audit chain: {chain}"
    finally:
        db.close()


def test_reviewer_role_in_app_camera_and_rejected_ticket(
    client: TestClient, isolated_storage
) -> None:
    suffix = uuid.uuid4().hex[:8]
    mod_email, mod_pass = _create_platform_moderator(suffix)

    # Create a REVIEWER user under Aravalli Engineering Ltd
    db = SessionLocal()
    try:
        aravalli = (
            db.query(Organization)
            .filter(Organization.name == "Aravalli Engineering Ltd")
            .first()
        )
        jaldhara = (
            db.query(Organization)
            .filter(Organization.name == "JalDhara Rural Foundation")
            .first()
        )
        assert aravalli is not None and jaldhara is not None
        rev_email = f"reviewer_{suffix}@aravalli.example.com"
        rev_user = User(
            organization_id=aravalli.id,
            full_name="Ananya Reviewer",
            email=rev_email,
            password_hash=hash_password("Demo@1234"),
            role=UserRole.REVIEWER,
            is_active=True,
        )
        db.add(rev_user)
        db.commit()
        jaldhara_id = str(jaldhara.id)
    finally:
        db.close()

    comp_headers = {
        "Authorization": f"Bearer {_login(client, 'csr@aravalli.example.com')['access_token']}"
    }
    rev_headers = {
        "Authorization": f"Bearer {_login(client, rev_email)['access_token']}"
    }
    ngo_headers = {
        "Authorization": f"Bearer {_login(client, 'ngo@jaldhara.example.org')['access_token']}"
    }
    mod_headers = {
        "Authorization": f"Bearer {_login(client, mod_email, mod_pass)['access_token']}"
    }

    # Create and progress engagement to COMPLETED
    eng = client.post(
        "/api/v1/engagements",
        headers=comp_headers,
        json={
            "ngo_org_id": jaldhara_id,
            "title": f"Jaipur Rainwater Check {suffix}",
            "sector": "WATER",
            "state": "Rajasthan",
            "district": "Jaipur",
            "budget_inr": 1800000,
            "milestones": [
                {"title": "Check-dam repair", "due_date": "2027-01-20"}
            ],
        },
    ).json()
    eng_id = eng["id"]
    ms_id = eng["milestones"][0]["id"]

    assert (
        client.patch(
            f"/api/v1/engagements/{eng_id}/status",
            headers=comp_headers,
            json={"status": "UNDER_DISCUSSION"},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/engagements/{eng_id}/confirm", headers=comp_headers
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/engagements/{eng_id}/confirm", headers=ngo_headers
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/v1/engagements/{eng_id}/status",
            headers=ngo_headers,
            json={"status": "CONFIRMED"},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/v1/engagements/{eng_id}/status",
            headers=comp_headers,
            json={"status": "ACTIVE"},
        ).status_code
        == 200
    )

    # IN_APP_CAMERA evidence without EXIF GPS uses live coordinates
    png_buf = io.BytesIO()
    Image.frombytes("RGB", (32, 32), os.urandom(32 * 32 * 3)).save(png_buf, format="PNG")
    ev = client.post(
        f"/api/v1/milestones/{ms_id}/evidence",
        headers=ngo_headers,
        data={
            "capture_method": "IN_APP_CAMERA",
            "beneficiary_consent_confirmed": "true",
            "latitude": "26.9124",
            "longitude": "75.7873",
        },
        files={"file": ("cam.png", png_buf.getvalue(), "image/png")},
    )
    assert ev.status_code == 201, ev.text
    assert ev.json()["capture_method"] == "IN_APP_CAMERA"
    assert ev.json()["verification_status"] == "VERIFIED"

    assert (
        client.patch(
            f"/api/v1/engagements/{eng_id}/status",
            headers=comp_headers,
            json={"status": "COMPLETED"},
        ).status_code
        == 200
    )

    # REVIEWER role submits review
    rev = client.post(
        f"/api/v1/engagements/{eng_id}/reviews",
        headers=rev_headers,
        json={
            "metric_version": "1.0.0",
            "core_scores": {
                "timeliness": 4,
                "budget_adherence": 4,
                "fund_transparency": 4,
                "evidence_quality": 4,
                "communication": 4,
                "compliance_hygiene": 4,
            },
            "sector_scores": {
                "water_functionality_rate": 4,
                "households_reached_ratio": 4,
                "water_quality_testing": 4,
                "community_om_handover": 4,
            },
        },
    )
    assert rev.status_code == 201, rev.text
    review_id = rev.json()["review"]["id"]

    # NGO opens ticket, posts follow-up public reply, MODERATOR rejects dispute -> review restored to PUBLISHED
    t = client.post(
        "/api/v1/tickets",
        headers=ngo_headers,
        json={"review_id": review_id, "dispute_reason": "Requesting 5 on timeliness"},
    )
    assert t.status_code == 201
    tid = t.json()["id"]

    rep = client.patch(
        f"/api/v1/tickets/{tid}/reply",
        headers=ngo_headers,
        json={"ngo_public_reply": "Thank you for the feedback; team noted."},
    )
    assert rep.status_code == 200
    assert rep.json()["ngo_public_reply"] == "Thank you for the feedback; team noted."

    rej = client.patch(
        f"/api/v1/tickets/{tid}/moderate",
        headers=mod_headers,
        json={
            "state": "REJECTED",
            "decision_notes": "Milestone date extension was unapproved; score upheld.",
            "recalculate_score": True,
        },
    )
    assert rej.status_code == 200
    assert rej.json()["state"] == "REJECTED"

    revs = client.get(f"/api/v1/engagements/{eng_id}/reviews", headers=comp_headers)
    assert revs.status_code == 200
    assert revs.json()[0]["state"] == "PUBLISHED"

