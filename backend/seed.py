"""Idempotent seed script for CSRseVikaas foundation data."""

from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import sys

# Allow running `python seed.py` from repo root or `backend/`
BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models import (
    CaptureMethod,
    ConfidenceLevel,
    Document,
    DocumentReviewStatus,
    DocumentType,
    Engagement,
    EngagementStatus,
    Evidence,
    EvidenceVerificationStatus,
    MetricSet,
    Milestone,
    MilestoneStatus,
    NGOProfile,
    OrgType,
    Organization,
    Review,
    ReviewState,
    ScoreSnapshot,
    SectorType,
    User,
    UserRole,
    VerificationStatus,
    VisibilityLevel,
)
from app.services.audit import append_audit_log
from app.services.storage import get_storage_backend

METRIC_SET_1_0_0_CORE = {
    "timeliness": {
        "label": "Schedule Adherence",
        "weight": 0.15,
        "scale": [1, 5],
        "anchor_1": "Missed major milestones without notice",
        "anchor_5": "All milestones delivered on or before due date",
    },
    "budget_adherence": {
        "label": "Budget Discipline",
        "weight": 0.15,
        "scale": [1, 5],
        "anchor_1": "Unexplained cost overruns >20%",
        "anchor_5": "Delivered within approved budget with zero unapproved variance",
    },
    "fund_transparency": {
        "label": "Fund-Utilization Transparency",
        "weight": 0.10,
        "scale": [1, 5],
        "anchor_1": "Incomplete vouchers/UC delays",
        "anchor_5": "Itemized, reconciled utilization statements submitted on time",
    },
    "evidence_quality": {
        "label": "Reporting & Geotagged Proof",
        "weight": 0.10,
        "scale": [1, 5],
        "anchor_1": "Missing or inconsistent field proof",
        "anchor_5": "Complete milestone-linked geotagged evidence & reports",
    },
    "communication": {
        "label": "Responsiveness & Escalation",
        "weight": 0.05,
        "scale": [1, 5],
        "anchor_1": "Slow responses, reactive issue handling",
        "anchor_5": "Proactive updates, clear escalation of ground blockers",
    },
    "compliance_hygiene": {
        "label": "Statutory & Safeguarding Compliance",
        "weight": 0.05,
        "scale": [1, 5],
        "anchor_1": "Lapsed certificates or missing beneficiary consent",
        "anchor_5": "All certificates current; full consent & privacy adherence",
    },
}

METRIC_SET_1_0_0_SECTORS = {
    "WATER": {
        "water_functionality_rate": {
            "label": "Water Point Functionality Rate",
            "weight": 0.15,
            "scale": [1, 5],
            "description": "% of installed/restored water points functional at handover and 6-month check",
        },
        "households_reached_ratio": {
            "label": "Households Reached Ratio",
            "weight": 0.10,
            "scale": [1, 5],
            "description": "Actual verified households served vs. committed target",
        },
        "water_quality_testing": {
            "label": "Water Quality Testing",
            "weight": 0.10,
            "scale": [1, 5],
            "description": "Lab/field water-quality test records logged per source",
        },
        "community_om_handover": {
            "label": "Community O&M Handover",
            "weight": 0.05,
            "scale": [1, 5],
            "description": "Local water committee formed and trained for ongoing maintenance",
        },
    },
    "EDUCATION": {
        "student_retention_attendance": {
            "label": "Student Retention & Attendance",
            "weight": 0.15,
            "scale": [1, 5],
            "description": "Verified attendance/retention rate across the project cycle vs. baseline",
        },
        "learning_outcome_delta": {
            "label": "Learning Outcome Delta",
            "weight": 0.15,
            "scale": [1, 5],
            "description": "Pre- vs. post-assessment improvement on standardized literacy/numeracy rubrics",
        },
        "infrastructure_utilization": {
            "label": "Infrastructure Utilization",
            "weight": 0.05,
            "scale": [1, 5],
            "description": "Active classroom/digital-lab usage verified via geotagged check-ins",
        },
        "teacher_community_engagement": {
            "label": "Teacher & Community Engagement",
            "weight": 0.05,
            "scale": [1, 5],
            "description": "Teacher training completion and parent/SMC participation logs",
        },
    },
}


def compute_weighted_review_score(
    core_scores: dict[str, float],
    sector_scores: dict[str, float],
    sector: SectorType,
) -> float:
    weighted_avg = 0.0
    for key, cfg in METRIC_SET_1_0_0_CORE.items():
        weighted_avg += float(core_scores[key]) * float(cfg["weight"])
    for key, cfg in METRIC_SET_1_0_0_SECTORS[sector.value].items():
        weighted_avg += float(sector_scores[key]) * float(cfg["weight"])
    return round(((weighted_avg - 1.0) / 4.0) * 100.0, 2)


def compute_bayesian_performance(raw_scores: list[float]) -> tuple[float, ConfidenceLevel]:
    n = len(raw_scores)
    p_prior = 70.0
    k = 2.0
    if n == 0:
        perf = p_prior
    else:
        avg_r = sum(raw_scores) / n
        perf = (n * avg_r + k * p_prior) / (n + k)
    if n < 2:
        conf = ConfidenceLevel.LOW
    elif n <= 4:
        conf = ConfidenceLevel.MEDIUM
    else:
        conf = ConfidenceLevel.HIGH
    return round(perf, 2), conf


def get_or_create_org(
    db: Session,
    *,
    name: str,
    org_type: OrgType,
    registration_cin_or_darpan: str,
    verification_status: VerificationStatus,
) -> tuple[Organization, bool]:
    org = db.execute(
        select(Organization).where(
            Organization.registration_cin_or_darpan == registration_cin_or_darpan
        )
    ).scalar_one_or_none()
    if org is not None:
        return org, False
    org = Organization(
        name=name,
        org_type=org_type,
        registration_cin_or_darpan=registration_cin_or_darpan,
        verification_status=verification_status,
    )
    db.add(org)
    db.flush()
    return org, True


def get_or_create_user(
    db: Session,
    *,
    organization: Organization,
    full_name: str,
    email: str,
    password: str,
    role: UserRole,
) -> tuple[User, bool]:
    user = db.execute(
        select(User).where(User.email == email.lower())
    ).scalar_one_or_none()
    if user is not None:
        return user, False
    user = User(
        organization_id=organization.id,
        full_name=full_name,
        email=email.lower(),
        password_hash=hash_password(password),
        role=role,
        is_active=True,
    )
    db.add(user)
    db.flush()
    return user, True


def get_or_create_ngo_profile(
    db: Session,
    *,
    organization: Organization,
    summary: str,
    sectors: list[str],
    schedule_vii_clauses: list[str],
    states_districts: list[dict[str, str]],
    min_budget_inr: int,
    max_budget_inr: int,
    visibility: VisibilityLevel = VisibilityLevel.VERIFIED_COMPANIES,
) -> NGOProfile:
    profile = db.execute(
        select(NGOProfile).where(NGOProfile.organization_id == organization.id)
    ).scalar_one_or_none()
    if profile is not None:
        return profile
    profile = NGOProfile(
        organization_id=organization.id,
        summary=summary,
        sectors=sectors,
        schedule_vii_clauses=schedule_vii_clauses,
        states_districts=states_districts,
        min_budget_inr=min_budget_inr,
        max_budget_inr=max_budget_inr,
        active_engagement_visibility=visibility,
    )
    db.add(profile)
    db.flush()
    return profile


def ensure_document(
    db: Session,
    *,
    organization: Organization,
    doc_type: DocumentType,
    doc_number: str,
    valid_until: date | None,
    review_status: DocumentReviewStatus,
    reviewed_by: User | None,
    seed_filename: str,
    seed_content: bytes,
) -> Document:
    existing = db.execute(
        select(Document).where(
            Document.organization_id == organization.id,
            Document.doc_type == doc_type,
            Document.doc_number == doc_number,
        )
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    storage = get_storage_backend()
    stored = storage.save(
        seed_content,
        key=f"documents/{organization.id}/{seed_filename}",
        content_type="application/pdf",
        original_filename=seed_filename,
    )
    doc = Document(
        organization_id=organization.id,
        doc_type=doc_type,
        doc_number=doc_number,
        file_path=stored.file_path,
        file_sha256=stored.file_sha256,
        valid_until=valid_until,
        review_status=review_status,
        reviewed_by=reviewed_by.id if reviewed_by else None,
    )
    db.add(doc)
    db.flush()
    if review_status == DocumentReviewStatus.APPROVED and reviewed_by is not None:
        append_audit_log(
            db,
            actor_user_id=reviewed_by.id,
            action="DOC_APPROVED",
            target_type="document",
            target_id=str(doc.id),
            payload={
                "organization_id": str(organization.id),
                "doc_type": doc_type.value,
                "doc_number": doc_number,
                "file_sha256": stored.file_sha256,
            },
        )
    return doc


def ensure_completed_engagement_with_review(
    db: Session,
    *,
    company_org: Organization,
    ngo_org: Organization,
    reviewer_user: User,
    title: str,
    sector: SectorType,
    state: str,
    district: str,
    budget_inr: int,
    core_scores: dict[str, float],
    sector_scores: dict[str, float],
    strengths: str,
    weaknesses: str,
    days_ago: int,
) -> tuple[Engagement, Review]:
    eng = db.execute(
        select(Engagement).where(
            Engagement.company_org_id == company_org.id,
            Engagement.ngo_org_id == ngo_org.id,
            Engagement.title == title,
        )
    ).scalar_one_or_none()
    if eng is None:
        confirmed_ts = datetime.now(timezone.utc) - timedelta(days=days_ago)
        eng = Engagement(
            company_org_id=company_org.id,
            ngo_org_id=ngo_org.id,
            title=title,
            sector=sector,
            state=state,
            district=district,
            budget_inr=budget_inr,
            status=EngagementStatus.COMPLETED,
            visibility=VisibilityLevel.VERIFIED_COMPANIES,
            confirmed_by_company_at=confirmed_ts,
            confirmed_by_ngo_at=confirmed_ts + timedelta(hours=4),
        )
        db.add(eng)
        db.flush()

    review = db.execute(
        select(Review).where(
            Review.engagement_id == eng.id,
            Review.version_number == 1,
        )
    ).scalar_one_or_none()
    if review is None:
        computed = compute_weighted_review_score(core_scores, sector_scores, sector)
        review = Review(
            engagement_id=eng.id,
            submitted_by=reviewer_user.id,
            metric_version="1.0.0",
            version_number=1,
            core_scores=core_scores,
            sector_scores=sector_scores,
            computed_score=computed,
            narrative_strengths=strengths,
            narrative_weaknesses=weaknesses,
            state=ReviewState.PUBLISHED,
        )
        db.add(review)
        db.flush()
    return eng, review


def ensure_score_snapshot(
    db: Session,
    *,
    ngo_org: Organization,
    docs_verified_pts: float,
    active_validity_pts: float,
    verified_engagements_count: int,
    clean_moderation_pts: float,
    review_scores: list[float],
) -> ScoreSnapshot:
    existing = db.execute(
        select(ScoreSnapshot)
        .where(
            ScoreSnapshot.ngo_org_id == ngo_org.id,
            ScoreSnapshot.metric_version == "1.0.0",
        )
        .order_by(ScoreSnapshot.computed_at.desc())
        .limit(1)
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    eng_pts = min(25.0, verified_engagements_count * 5.0)
    trust_score = round(
        docs_verified_pts + active_validity_pts + eng_pts + clean_moderation_pts,
        2,
    )
    perf_score, confidence = compute_bayesian_performance(review_scores)
    snapshot = ScoreSnapshot(
        ngo_org_id=ngo_org.id,
        trust_score=trust_score,
        performance_score=perf_score,
        confidence_level=confidence,
        review_count=len(review_scores),
        components={
            "trust": {
                "docs_verified": docs_verified_pts,
                "active_validity": active_validity_pts,
                "verified_engagements": eng_pts,
                "clean_moderation_record": clean_moderation_pts,
            },
            "performance": {
                "raw_review_scores": review_scores,
                "sector_prior": 70.0,
                "smoothing_k": 2,
            },
        },
        metric_version="1.0.0",
    )
    db.add(snapshot)
    db.flush()
    return snapshot


def seed_database() -> None:
    db = SessionLocal()
    try:
        # 1. MetricSet 1.0.0
        metric_set = db.get(MetricSet, "1.0.0")
        if metric_set is None:
            metric_set = MetricSet(
                version="1.0.0",
                core_metrics=METRIC_SET_1_0_0_CORE,
                sector_modules=METRIC_SET_1_0_0_SECTORS,
                effective_date=date(2026, 1, 1),
                change_log="Initial CSRseVikaas v1.0.0 metric framework (60% core + 40% WATER/EDUCATION).",
            )
            db.add(metric_set)
            db.flush()

        # 2. Platform Verifier / Moderator
        platform_org, _ = get_or_create_org(
            db,
            name="CSRseVikaas Platform Governance",
            org_type=OrgType.PLATFORM,
            registration_cin_or_darpan="PLATFORM-CSRSEVIKAAS-001",
            verification_status=VerificationStatus.VERIFIED,
        )
        verifier_user, created_verifier = get_or_create_user(
            db,
            organization=platform_org,
            full_name="Asha Kulkarni (Platform Verifier)",
            email="admin@csrsevikaas.in",
            password="Demo@1234",
            role=UserRole.PLATFORM_VERIFIER,
        )
        if created_verifier:
            append_audit_log(
                db,
                actor_user_id=verifier_user.id,
                action="PLATFORM_INITIALIZED",
                target_type="metric_set",
                target_id="1.0.0",
                payload={"metric_version": "1.0.0"},
            )

        # 3. Verified CSR Company: Aravalli Engineering Ltd
        aravalli_org, created_company = get_or_create_org(
            db,
            name="Aravalli Engineering Ltd",
            org_type=OrgType.COMPANY,
            registration_cin_or_darpan="L29100RJ2010PLC031415",
            verification_status=VerificationStatus.VERIFIED,
        )
        aravalli_user, _ = get_or_create_user(
            db,
            organization=aravalli_org,
            full_name="Rajeshwar Mehta (CSR Head)",
            email="csr@aravalli.example.com",
            password="Demo@1234",
            role=UserRole.COMPANY_ADMIN,
        )
        if created_company:
            append_audit_log(
                db,
                actor_user_id=verifier_user.id,
                action="ORG_VERIFIED",
                target_type="organization",
                target_id=str(aravalli_org.id),
                payload={"org_name": aravalli_org.name, "org_type": "COMPANY"},
            )

        # 4A. NGO 1: JalDhara Rural Foundation (Verified, WATER, Jaipur/Rajasthan, 2 past reviews)
        jaldhara_org, created_jd = get_or_create_org(
            db,
            name="JalDhara Rural Foundation",
            org_type=OrgType.NGO,
            registration_cin_or_darpan="RJ/2018/0198421",
            verification_status=VerificationStatus.VERIFIED,
        )
        jaldhara_admin, _ = get_or_create_user(
            db,
            organization=jaldhara_org,
            full_name="Kavita Rathore",
            email="ngo@jaldhara.example.org",
            password="Demo@1234",
            role=UserRole.NGO_ADMIN,
        )
        get_or_create_ngo_profile(
            db,
            organization=jaldhara_org,
            summary=(
                "Community-led watershed restoration, check-dam rehabilitation, and "
                "safe drinking water testing across arid blocks of Jaipur district."
            ),
            sectors=["WATER"],
            schedule_vii_clauses=[
                "(i) Making available safe drinking water & sanitation"
            ],
            states_districts=[{"state": "Rajasthan", "district": "Jaipur"}],
            min_budget_inr=1500000,
            max_budget_inr=7500000,
        )
        for dtype, dnum in [
            (DocumentType.CSR_1, "CSR00014821"),
            (DocumentType.REG_12A, "AAADJ4821FE20214"),
            (DocumentType.REG_80G, "AAADJ4821FF20219"),
        ]:
            ensure_document(
                db,
                organization=jaldhara_org,
                doc_type=dtype,
                doc_number=dnum,
                valid_until=date(2028, 3, 31),
                review_status=DocumentReviewStatus.APPROVED,
                reviewed_by=verifier_user,
                seed_filename=f"jaldhara_{dtype.value.lower()}.pdf",
                seed_content=f"Seed certificate {dtype.value} {dnum} for JalDhara Rural Foundation".encode(),
            )
        if created_jd:
            append_audit_log(
                db,
                actor_user_id=verifier_user.id,
                action="ORG_VERIFIED",
                target_type="organization",
                target_id=str(jaldhara_org.id),
                payload={"org_name": jaldhara_org.name, "org_type": "NGO"},
            )

        _, jd_rev1 = ensure_completed_engagement_with_review(
            db,
            company_org=aravalli_org,
            ngo_org=jaldhara_org,
            reviewer_user=aravalli_user,
            title="Amber Block Solar Borewell & Water Quality Grid (Phase I)",
            sector=SectorType.WATER,
            state="Rajasthan",
            district="Jaipur",
            budget_inr=2800000,
            core_scores={
                "timeliness": 5,
                "budget_adherence": 4,
                "fund_transparency": 5,
                "evidence_quality": 5,
                "communication": 4,
                "compliance_hygiene": 5,
            },
            sector_scores={
                "water_functionality_rate": 5,
                "households_reached_ratio": 4,
                "water_quality_testing": 5,
                "community_om_handover": 4,
            },
            strengths="100% of installed water kiosks passed 6-month functionality checks with geotagged logs.",
            weaknesses="Minor 2-week delay in initial Gram Panchayat O&M committee sign-off.",
            days_ago=320,
        )
        _, jd_rev2 = ensure_completed_engagement_with_review(
            db,
            company_org=aravalli_org,
            ngo_org=jaldhara_org,
            reviewer_user=aravalli_user,
            title="Chomu School Rainwater Harvesting & Filtration Units",
            sector=SectorType.WATER,
            state="Rajasthan",
            district="Jaipur",
            budget_inr=3200000,
            core_scores={
                "timeliness": 4,
                "budget_adherence": 5,
                "fund_transparency": 5,
                "evidence_quality": 4,
                "communication": 5,
                "compliance_hygiene": 5,
            },
            sector_scores={
                "water_functionality_rate": 4,
                "households_reached_ratio": 5,
                "water_quality_testing": 4,
                "community_om_handover": 5,
            },
            strengths="Itemized utilization certificates reconciled zero variance; strong village water committee training.",
            weaknesses="Lab fluoride test report upload lagged by 5 days.",
            days_ago=160,
        )
        ensure_score_snapshot(
            db,
            ngo_org=jaldhara_org,
            docs_verified_pts=40.0,
            active_validity_pts=20.0,
            verified_engagements_count=2,
            clean_moderation_pts=15.0,
            review_scores=[jd_rev1.computed_score, jd_rev2.computed_score],
        )

        # 4B. NGO 2: ShikshaSetu Trust (Verified, EDUCATION, Pune/Maharashtra, 1 past review)
        shiksha_org, created_ss = get_or_create_org(
            db,
            name="ShikshaSetu Trust",
            org_type=OrgType.NGO,
            registration_cin_or_darpan="MH/2019/0245109",
            verification_status=VerificationStatus.VERIFIED,
        )
        get_or_create_user(
            db,
            organization=shiksha_org,
            full_name="Prashant Deshmukh",
            email="ngo@shikshasetu.example.org",
            password="Demo@1234",
            role=UserRole.NGO_ADMIN,
        )
        get_or_create_ngo_profile(
            db,
            organization=shiksha_org,
            summary=(
                "Foundational literacy, numeracy remedial labs, and teacher capacity "
                "building across Zilla Parishad schools in Pune district."
            ),
            sectors=["EDUCATION"],
            schedule_vii_clauses=[
                "(ii) Promoting education, including special education and employment enhancing vocation skills"
            ],
            states_districts=[{"state": "Maharashtra", "district": "Pune"}],
            min_budget_inr=1000000,
            max_budget_inr=5000000,
        )
        for dtype, dnum in [
            (DocumentType.CSR_1, "CSR00028910"),
            (DocumentType.REG_12A, "AAATS8910CE20221"),
            (DocumentType.REG_80G, "AAATS8910CF20226"),
        ]:
            ensure_document(
                db,
                organization=shiksha_org,
                doc_type=dtype,
                doc_number=dnum,
                valid_until=date(2027, 12, 31),
                review_status=DocumentReviewStatus.APPROVED,
                reviewed_by=verifier_user,
                seed_filename=f"shikshasetu_{dtype.value.lower()}.pdf",
                seed_content=f"Seed certificate {dtype.value} {dnum} for ShikshaSetu Trust".encode(),
            )
        if created_ss:
            append_audit_log(
                db,
                actor_user_id=verifier_user.id,
                action="ORG_VERIFIED",
                target_type="organization",
                target_id=str(shiksha_org.id),
                payload={"org_name": shiksha_org.name, "org_type": "NGO"},
            )

        _, ss_rev1 = ensure_completed_engagement_with_review(
            db,
            company_org=aravalli_org,
            ngo_org=shiksha_org,
            reviewer_user=aravalli_user,
            title="Mulshi Block Foundational Literacy & Smart Classroom Cohort",
            sector=SectorType.EDUCATION,
            state="Maharashtra",
            district="Pune",
            budget_inr=2200000,
            core_scores={
                "timeliness": 4,
                "budget_adherence": 5,
                "fund_transparency": 4,
                "evidence_quality": 4,
                "communication": 5,
                "compliance_hygiene": 5,
            },
            sector_scores={
                "student_retention_attendance": 4,
                "learning_outcome_delta": 5,
                "infrastructure_utilization": 4,
                "teacher_community_engagement": 5,
            },
            strengths="Strong pre/post ASER-style literacy gains across 14 government schools.",
            weaknesses="Quarterly attendance ledger formatting needed standardization.",
            days_ago=190,
        )
        ensure_score_snapshot(
            db,
            ngo_org=shiksha_org,
            docs_verified_pts=40.0,
            active_validity_pts=20.0,
            verified_engagements_count=1,
            clean_moderation_pts=15.0,
            review_scores=[ss_rev1.computed_score],
        )

        # 4C. NGO 3: GramVikas Collective (Pending verification, WATER & EDUCATION)
        gramvikas_org, _ = get_or_create_org(
            db,
            name="GramVikas Collective",
            org_type=OrgType.NGO,
            registration_cin_or_darpan="MP/2023/0371120",
            verification_status=VerificationStatus.PENDING,
        )
        get_or_create_user(
            db,
            organization=gramvikas_org,
            full_name="Sunita Verma",
            email="ngo@gramvikas.example.org",
            password="Demo@1234",
            role=UserRole.NGO_ADMIN,
        )
        get_or_create_ngo_profile(
            db,
            organization=gramvikas_org,
            summary=(
                "Integrated rural school WASH infrastructure and village water security "
                "programs across Madhya Pradesh and Rajasthan."
            ),
            sectors=["WATER", "EDUCATION"],
            schedule_vii_clauses=[
                "(i) Making available safe drinking water & sanitation",
                "(ii) Promoting education",
            ],
            states_districts=[
                {"state": "Madhya Pradesh", "district": "Sehore"},
                {"state": "Rajasthan", "district": "Udaipur"},
            ],
            min_budget_inr=800000,
            max_budget_inr=3500000,
        )
        ensure_document(
            db,
            organization=gramvikas_org,
            doc_type=DocumentType.CSR_1,
            doc_number="CSR00061204",
            valid_until=date(2028, 6, 30),
            review_status=DocumentReviewStatus.PENDING,
            reviewed_by=None,
            seed_filename="gramvikas_csr_1.pdf",
            seed_content=b"Seed CSR-1 pending certificate for GramVikas Collective",
        )
        ensure_score_snapshot(
            db,
            ngo_org=gramvikas_org,
            docs_verified_pts=0.0,
            active_validity_pts=0.0,
            verified_engagements_count=0,
            clean_moderation_pts=15.0,
            review_scores=[],
        )

        # 5. 1 ACTIVE engagement between Aravalli Engineering and JalDhara Rural Foundation
        active_title = "Sanganer Rural Drinking Water & Fluoride Mitigation Program"
        active_eng = db.execute(
            select(Engagement).where(
                Engagement.company_org_id == aravalli_org.id,
                Engagement.ngo_org_id == jaldhara_org.id,
                Engagement.title == active_title,
            )
        ).scalar_one_or_none()

        if active_eng is None:
            now_ts = datetime.now(timezone.utc)
            active_eng = Engagement(
                company_org_id=aravalli_org.id,
                ngo_org_id=jaldhara_org.id,
                title=active_title,
                sector=SectorType.WATER,
                state="Rajasthan",
                district="Jaipur",
                budget_inr=4500000,
                status=EngagementStatus.ACTIVE,
                visibility=VisibilityLevel.VERIFIED_COMPANIES,
                confirmed_by_company_at=now_ts - timedelta(days=45),
                confirmed_by_ngo_at=now_ts - timedelta(days=44),
            )
            db.add(active_eng)
            db.flush()

            append_audit_log(
                db,
                actor_user_id=aravalli_user.id,
                action="ENGAGEMENT_CONFIRMED",
                target_type="engagement",
                target_id=str(active_eng.id),
                payload={
                    "title": active_eng.title,
                    "company_org_id": str(aravalli_org.id),
                    "ngo_org_id": str(jaldhara_org.id),
                    "budget_inr": active_eng.budget_inr,
                },
            )

        # Milestone 1: Completed (APPROVED) with geotagged evidence
        ms1_title = "Install 6 Community RO & Solar Water ATMs in Sanganer"
        ms1 = db.execute(
            select(Milestone).where(
                Milestone.engagement_id == active_eng.id,
                Milestone.title == ms1_title,
            )
        ).scalar_one_or_none()
        if ms1 is None:
            ms1 = Milestone(
                engagement_id=active_eng.id,
                title=ms1_title,
                description="Civil foundation, solar panel mounting, RO membrane commissioning, and water quality baseline test.",
                due_date=date(2026, 11, 30),
                status=MilestoneStatus.APPROVED,
            )
            db.add(ms1)
            db.flush()

            storage = get_storage_backend()
            # Minimal valid 1x1 PNG bytes for deterministic geotagged evidence seed
            sample_png = (
                b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
                b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc`\x00\x00"
                b"\x00\x02\x00\x01\xe2!\xbc3\x00\x00\x00\x00IEND\xaeB`\x82"
            )
            stored_ev = storage.save(
                sample_png,
                key=f"evidence/{active_eng.id}/sanganer_water_atm_01.png",
                content_type="image/png",
                original_filename="sanganer_water_atm_01.png",
            )
            ev = Evidence(
                milestone_id=ms1.id,
                uploaded_by=jaldhara_admin.id,
                file_path=stored_ev.file_path,
                file_sha256=stored_ev.file_sha256,
                perceptual_hash="d4c8a2f1e09b3471",
                capture_method=CaptureMethod.IN_APP_CAMERA,
                latitude=26.8206,
                longitude=75.7925,
                captured_at=datetime.now(timezone.utc) - timedelta(days=18),
                exif_metadata={
                    "device": "CSRseVikaas Field WebApp",
                    "accuracy_m": 8.5,
                    "gps_source": "browser_geolocation",
                },
                beneficiary_consent_confirmed=True,
                verification_status=EvidenceVerificationStatus.VERIFIED,
            )
            db.add(ev)
            db.flush()

        # Milestone 2: Pending
        ms2_title = "Train Village Water Committees & Complete 60-Day TDS Audit"
        ms2 = db.execute(
            select(Milestone).where(
                Milestone.engagement_id == active_eng.id,
                Milestone.title == ms2_title,
            )
        ).scalar_one_or_none()
        if ms2 is None:
            ms2 = Milestone(
                engagement_id=active_eng.id,
                title=ms2_title,
                description="Form 6 Gram Panchayat O&M committees and upload NABL lab water quality reports.",
                due_date=date(2027, 1, 31),
                status=MilestoneStatus.PENDING,
            )
            db.add(ms2)
            db.flush()

        db.commit()
        print("Seed completed successfully (idempotent).")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed_database()
