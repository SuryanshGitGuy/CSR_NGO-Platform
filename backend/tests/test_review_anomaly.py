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
from app.services.review_anomaly import (
    MIN_NARRATIVE_CHARS,
    combine_narrative,
    compute_tfidf_cosine_similarities,
    evaluate_score_outlier,
)


def test_tfidf_similarity_unit() -> None:
    base = (
        "All solar water pumps were commissioned on schedule with complete "
        "utilization certificates and community maintenance handover registers."
    )
    copy_pasted = (
        "All solar water pumps were commissioned on schedule with complete "
        "utilization certificates and community maintenance handover registers."
    )
    distinct = (
        "Bridge school attendance dropped during monsoon months due to rural "
        "road disruptions and teacher vacancies across three primary classrooms."
    )

    sims = compute_tfidf_cosine_similarities(base, [copy_pasted, distinct])
    assert sims[0] >= 0.99
    assert sims[1] < 0.30


def test_short_narrative_and_outlier_threshold_unit() -> None:
    assert len(combine_narrative("Good work", "")) < MIN_NARRATIVE_CHARS

    # Fewer than 2 historical reviews -> never flags outlier
    assert evaluate_score_outlier(95.0, [40.0], threshold=25.0) is None

    # Within threshold -> no flag
    assert evaluate_score_outlier(80.0, [70.0, 75.0], threshold=25.0) is None

    # >= 25 point deviation with n >= 2 -> flags MEDIUM
    flag_med = evaluate_score_outlier(98.0, [70.0, 72.0], threshold=25.0)
    assert flag_med is not None
    assert flag_med["flag_type"] == "EXTREME_SCORE_OUTLIER"
    assert flag_med["severity"] == "MEDIUM"

    # >= 37.5 point deviation (1.5x threshold) -> flags HIGH
    flag_high = evaluate_score_outlier(20.0, [75.0, 80.0], threshold=25.0)
    assert flag_high is not None
    assert flag_high["severity"] == "HIGH"


@pytest.fixture()
def anomaly_settings(monkeypatch):
    monkeypatch.setenv("ANOMALY_TEXT_SIMILARITY_THRESHOLD", "0.85")
    monkeypatch.setenv("ANOMALY_SCORE_DEVIATION_THRESHOLD", "25.0")
    monkeypatch.setenv("ANOMALY_BURST_HOURS", "24")
    monkeypatch.setenv("ANOMALY_BURST_COUNT", "100")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _login(client: TestClient, email: str, password: str = "Demo@1234") -> dict:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()


def _create_platform_moderator() -> str:
    db = SessionLocal()
    try:
        platform = (
            db.query(Organization).filter(Organization.org_type == OrgType.PLATFORM).first()
        )
        assert platform is not None
        email = f"mod_anom_{uuid.uuid4().hex[:8]}@csrsevikaas.in"
        db.add(
            User(
                organization_id=platform.id,
                full_name="Anomaly Moderator",
                email=email,
                password_hash=hash_password("Demo@1234"),
                role=UserRole.MODERATOR,
                is_active=True,
            )
        )
        db.commit()
        return email
    finally:
        db.close()


def _create_completed_engagement(
    client: TestClient,
    comp_headers: dict,
    ngo_headers: dict,
    ngo_org_id: str,
    title: str,
) -> str:
    eng = client.post(
        "/api/v1/engagements",
        headers=comp_headers,
        json={
            "ngo_org_id": ngo_org_id,
            "title": title,
            "sector": "WATER",
            "state": "Rajasthan",
            "district": "Jaipur",
            "budget_inr": 1500000,
        },
    )
    assert eng.status_code == 201, eng.text
    eng_id = eng.json()["id"]

    assert (
        client.patch(
            f"/api/v1/engagements/{eng_id}/status",
            headers=comp_headers,
            json={"status": "UNDER_DISCUSSION"},
        ).status_code
        == 200
    )
    assert client.post(f"/api/v1/engagements/{eng_id}/confirm", headers=comp_headers).status_code == 200
    assert client.post(f"/api/v1/engagements/{eng_id}/confirm", headers=ngo_headers).status_code == 200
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
    assert (
        client.patch(
            f"/api/v1/engagements/{eng_id}/status",
            headers=comp_headers,
            json={"status": "COMPLETED"},
        ).status_code
        == 200
    )
    return eng_id


def test_review_anomaly_flagging_and_rbac(client: TestClient, anomaly_settings) -> None:
    comp_headers = {
        "Authorization": f"Bearer {_login(client, 'csr@aravalli.example.com')['access_token']}"
    }
    ngo_headers = {
        "Authorization": f"Bearer {_login(client, 'ngo@jaldhara.example.org')['access_token']}"
    }
    verifier_headers = {
        "Authorization": f"Bearer {_login(client, 'admin@csrsevikaas.in')['access_token']}"
    }
    mod_email = _create_platform_moderator()
    mod_headers = {
        "Authorization": f"Bearer {_login(client, mod_email)['access_token']}"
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

    core = {
        "timeliness": 4,
        "budget_adherence": 4,
        "fund_transparency": 4,
        "evidence_quality": 4,
        "communication": 4,
        "compliance_hygiene": 4,
    }
    sector = {
        "water_functionality_rate": 4,
        "households_reached_ratio": 4,
        "water_quality_testing": 4,
        "community_om_handover": 4,
    }

    unique_narrative = (
        "Village borewell solar panels delivered consistent discharge rates "
        "throughout the dry summer monitoring window with full community logbooks."
    )

    eng1 = _create_completed_engagement(
        client, comp_headers, ngo_headers, jaldhara_id, f"Anomaly Site A {uuid.uuid4().hex[:6]}"
    )
    rev1 = client.post(
        f"/api/v1/engagements/{eng1}/reviews",
        headers=comp_headers,
        json={
            "metric_version": "1.0.0",
            "core_scores": core,
            "sector_scores": sector,
            "narrative_strengths": unique_narrative,
            "narrative_weaknesses": "Minor pump valve replacement needed in month four.",
        },
    )
    assert rev1.status_code == 201, rev1.text
    assert rev1.json()["anomaly_check"]["is_flagged"] is False, rev1.json()["anomaly_check"]
    assert rev1.json()["review"]["state"] == "PUBLISHED"

    # Submit copy-pasted review on second engagement -> COPY_PASTE_NARRATIVE + audit log
    eng2 = _create_completed_engagement(
        client, comp_headers, ngo_headers, jaldhara_id, f"Anomaly Site B {uuid.uuid4().hex[:6]}"
    )
    rev2 = client.post(
        f"/api/v1/engagements/{eng2}/reviews",
        headers=comp_headers,
        json={
            "metric_version": "1.0.0",
            "core_scores": core,
            "sector_scores": sector,
            "narrative_strengths": unique_narrative,
            "narrative_weaknesses": "Minor pump valve replacement needed in month four.",
        },
    )
    assert rev2.status_code == 201, rev2.text
    rev2_body = rev2.json()
    rev2_id = rev2_body["review"]["id"]
    assert rev2_body["review"]["state"] == "PUBLISHED"  # never blocked
    assert rev2_body["anomaly_check"]["is_flagged"] is True
    assert any(
        f["flag_type"] == "COPY_PASTE_NARRATIVE"
        for f in rev2_body["anomaly_check"]["flags"]
    )

    # RBAC: non-moderator/non-verifier roles get 403
    for unauthorized in (comp_headers, ngo_headers):
        assert client.get(f"/api/v1/reviews/{rev2_id}/anomalies", headers=unauthorized).status_code == 403
        assert client.get("/api/v1/moderation/anomalies", headers=unauthorized).status_code == 403

    # MODERATOR & PLATFORM_VERIFIER succeed
    for authorized in (mod_headers, verifier_headers):
        r_single = client.get(f"/api/v1/reviews/{rev2_id}/anomalies", headers=authorized)
        assert r_single.status_code == 200
        assert r_single.json()["is_flagged"] is True

        r_queue = client.get("/api/v1/moderation/anomalies", headers=authorized)
        assert r_queue.status_code == 200
        assert any(item["review_id"] == rev2_id for item in r_queue.json())

    # Audit log entry recorded and SHA-256 chain intact
    db = SessionLocal()
    try:
        audit_row = db.execute(
            select(AuditLog).where(
                AuditLog.action == "REVIEW_ANOMALY_FLAGGED",
                AuditLog.target_type == "review",
                AuditLog.target_id == rev2_id,
            )
        ).scalars().first()
        assert audit_row is not None
        assert "COPY_PASTE_NARRATIVE" in audit_row.payload["flag_types"]

        chain = verify_audit_chain(db)
        assert chain.valid is True, f"Audit chain broken: {chain}"
    finally:
        db.close()
