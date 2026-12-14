from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models import (
    Document,
    DocumentReviewStatus,
    Engagement,
    NGOProfile,
    Organization,
    OrgType,
    Review,
    ReviewState,
    ScoreSnapshot,
    VerificationStatus,
)
from app.schemas.common import (
    DocumentSummaryOut,
    NGODetailOut,
    NGOListItemOut,
    NGOProfileOut,
    OrganizationOut,
    ReviewOut,
    ScoreSnapshotOut,
)

router = APIRouter(prefix="/ngos", tags=["NGOs"])


@router.get("", response_model=list[NGOListItemOut])
def list_ngos(
    sector: str | None = Query(default=None),
    state: str | None = Query(default=None),
    verification_status: VerificationStatus | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[NGOListItemOut]:
    stmt = select(Organization).where(Organization.org_type == OrgType.NGO)
    if verification_status is not None:
        stmt = stmt.where(Organization.verification_status == verification_status)
    stmt = stmt.order_by(Organization.created_at.asc())
    orgs = db.execute(stmt).scalars().all()

    results: list[NGOListItemOut] = []
    for org in orgs:
        profile = db.execute(
            select(NGOProfile).where(NGOProfile.organization_id == org.id)
        ).scalar_one_or_none()

        if sector and (profile is None or sector.upper() not in profile.sectors):
            continue
        if state:
            if profile is None or not any(
                loc.get("state", "").lower() == state.lower()
                for loc in profile.states_districts
            ):
                continue

        latest_score = db.execute(
            select(ScoreSnapshot)
            .where(ScoreSnapshot.ngo_org_id == org.id)
            .order_by(ScoreSnapshot.computed_at.desc())
            .limit(1)
        ).scalar_one_or_none()

        approved_docs = db.execute(
            select(Document).where(
                Document.organization_id == org.id,
                Document.review_status == DocumentReviewStatus.APPROVED,
            )
        ).scalars().all()

        results.append(
            NGOListItemOut(
                organization=OrganizationOut.model_validate(org),
                profile=NGOProfileOut.model_validate(profile) if profile else None,
                latest_score=(
                    ScoreSnapshotOut.model_validate(latest_score)
                    if latest_score
                    else None
                ),
                approved_document_count=len(approved_docs),
            )
        )

    return results


@router.get("/{org_id}", response_model=NGODetailOut)
def get_ngo_detail(org_id: UUID, db: Session = Depends(get_db)) -> NGODetailOut:
    org = db.get(Organization, org_id)
    if org is None or org.org_type != OrgType.NGO:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="NGO organization not found",
        )

    profile = db.execute(
        select(NGOProfile).where(NGOProfile.organization_id == org.id)
    ).scalar_one_or_none()

    latest_score = db.execute(
        select(ScoreSnapshot)
        .where(ScoreSnapshot.ngo_org_id == org.id)
        .order_by(ScoreSnapshot.computed_at.desc())
        .limit(1)
    ).scalar_one_or_none()

    docs = db.execute(
        select(Document)
        .where(Document.organization_id == org.id)
        .order_by(Document.created_at.desc())
    ).scalars().all()

    reviews = db.execute(
        select(Review)
        .join(Engagement, Review.engagement_id == Engagement.id)
        .where(
            Engagement.ngo_org_id == org.id,
            Review.state != ReviewState.SUPERSEDED,
        )
        .order_by(Review.created_at.desc())
    ).scalars().all()

    return NGODetailOut(
        organization=OrganizationOut.model_validate(org),
        profile=NGOProfileOut.model_validate(profile) if profile else None,
        latest_score=(
            ScoreSnapshotOut.model_validate(latest_score) if latest_score else None
        ),
        documents=[DocumentSummaryOut.model_validate(d) for d in docs],
        reviews=[ReviewOut.model_validate(r) for r in reviews],
    )
