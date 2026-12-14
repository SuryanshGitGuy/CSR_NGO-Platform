from fastapi import APIRouter, Depends
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import ALL_ROLES, PLATFORM_ADMIN_ROLES, require_roles
from app.db.session import get_db
from app.models import Engagement, Evidence, Milestone, Organization, User, VisibilityLevel
from app.schemas.common import EngagementOut, EvidenceOut, MilestoneOut

router = APIRouter(prefix="/engagements", tags=["Engagements"])


@router.get("", response_model=list[EngagementOut])
def list_engagements(
    current_user: User = Depends(require_roles(*ALL_ROLES)),
    db: Session = Depends(get_db),
) -> list[EngagementOut]:
    stmt = select(Engagement).order_by(Engagement.created_at.desc())
    if current_user.role not in PLATFORM_ADMIN_ROLES:
        stmt = stmt.where(
            or_(
                Engagement.company_org_id == current_user.organization_id,
                Engagement.ngo_org_id == current_user.organization_id,
                Engagement.visibility == VisibilityLevel.PUBLIC,
            )
        )
    engagements = db.execute(stmt).scalars().all()

    org_ids = {e.company_org_id for e in engagements} | {e.ngo_org_id for e in engagements}
    org_map = (
        {
            o.id: o.name
            for o in db.execute(
                select(Organization).where(Organization.id.in_(org_ids))
            )
            .scalars()
            .all()
        }
        if org_ids
        else {}
    )

    out: list[EngagementOut] = []
    for eng in engagements:
        milestones = db.execute(
            select(Milestone)
            .where(Milestone.engagement_id == eng.id)
            .order_by(Milestone.due_date.asc())
        ).scalars().all()

        milestone_outs: list[MilestoneOut] = []
        for ms in milestones:
            evidences = db.execute(
                select(Evidence).where(Evidence.milestone_id == ms.id)
            ).scalars().all()
            milestone_outs.append(
                MilestoneOut(
                    id=ms.id,
                    engagement_id=ms.engagement_id,
                    title=ms.title,
                    description=ms.description,
                    due_date=ms.due_date,
                    status=ms.status,
                    evidence_items=[EvidenceOut.model_validate(ev) for ev in evidences],
                )
            )

        out.append(
            EngagementOut(
                id=eng.id,
                company_org_id=eng.company_org_id,
                ngo_org_id=eng.ngo_org_id,
                company_name=org_map.get(eng.company_org_id, "Unknown Company"),
                ngo_name=org_map.get(eng.ngo_org_id, "Unknown NGO"),
                title=eng.title,
                sector=eng.sector,
                state=eng.state,
                district=eng.district,
                budget_inr=eng.budget_inr,
                status=eng.status,
                visibility=eng.visibility,
                confirmed_by_company_at=eng.confirmed_by_company_at,
                confirmed_by_ngo_at=eng.confirmed_by_ngo_at,
                created_at=eng.created_at,
                milestones=milestone_outs,
            )
        )
    return out
