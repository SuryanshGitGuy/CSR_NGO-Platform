from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import ALL_ROLES, PLATFORM_ADMIN_ROLES, require_roles
from app.db.session import get_db
from app.models import (
    AuthorSide,
    Engagement,
    EngagementStatus,
    Evidence,
    Milestone,
    MilestoneStatus,
    Organization,
    OrgType,
    StatusReport,
    User,
    UserRole,
    VisibilityLevel,
)
from app.schemas.common import (
    EngagementCreateRequest,
    EngagementOut,
    EngagementStatusUpdateRequest,
    EvidenceOut,
    MilestoneCreateRequest,
    MilestoneOut,
    StatusReportCreateRequest,
    StatusReportOut,
)
from app.services.audit import append_audit_log
from app.services.scoring import recompute_ngo_score_snapshot

router = APIRouter(prefix="/engagements", tags=["Engagements"])

ALLOWED_ENGAGEMENT_TRANSITIONS: dict[EngagementStatus, EngagementStatus] = {
    EngagementStatus.REQUESTED: EngagementStatus.UNDER_DISCUSSION,
    EngagementStatus.UNDER_DISCUSSION: EngagementStatus.CONFIRMED,
    EngagementStatus.CONFIRMED: EngagementStatus.ACTIVE,
    EngagementStatus.ACTIVE: EngagementStatus.COMPLETED,
    EngagementStatus.COMPLETED: EngagementStatus.FINAL_REVIEW,
}


def _build_engagement_out(db: Session, eng: Engagement) -> EngagementOut:
    company_org = db.get(Organization, eng.company_org_id)
    ngo_org = db.get(Organization, eng.ngo_org_id)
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

    return EngagementOut(
        id=eng.id,
        company_org_id=eng.company_org_id,
        ngo_org_id=eng.ngo_org_id,
        company_name=company_org.name if company_org else "Unknown Company",
        ngo_name=ngo_org.name if ngo_org else "Unknown NGO",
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


def _get_engagement_or_404(db: Session, engagement_id: UUID) -> Engagement:
    eng = db.get(Engagement, engagement_id)
    if eng is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Engagement not found",
        )
    return eng


def _ensure_participant_or_admin(user: User, eng: Engagement) -> None:
    if user.role in PLATFORM_ADMIN_ROLES:
        return
    if user.organization_id not in (eng.company_org_id, eng.ngo_org_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access restricted to participating company, NGO, or platform admin",
        )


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
    return [_build_engagement_out(db, eng) for eng in engagements]


@router.post("", response_model=EngagementOut, status_code=status.HTTP_201_CREATED)
def create_engagement(
    payload: EngagementCreateRequest,
    current_user: User = Depends(
        require_roles(UserRole.COMPANY_ADMIN, UserRole.CSR_MANAGER)
    ),
    db: Session = Depends(get_db),
) -> EngagementOut:
    company_org = db.get(Organization, current_user.organization_id)
    if company_org is None or company_org.org_type != OrgType.COMPANY:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only company organizations can initiate engagements",
        )

    ngo_org = db.get(Organization, payload.ngo_org_id)
    if ngo_org is None or ngo_org.org_type != OrgType.NGO:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Target NGO organization not found",
        )

    eng = Engagement(
        company_org_id=company_org.id,
        ngo_org_id=ngo_org.id,
        title=payload.title,
        sector=payload.sector,
        state=payload.state,
        district=payload.district,
        budget_inr=payload.budget_inr,
        status=EngagementStatus.REQUESTED,
        visibility=payload.visibility,
    )
    db.add(eng)
    db.flush()

    for ms_in in payload.milestones:
        ms = Milestone(
            engagement_id=eng.id,
            title=ms_in.title,
            description=ms_in.description,
            due_date=ms_in.due_date,
            status=MilestoneStatus.PENDING,
        )
        db.add(ms)
    db.flush()

    append_audit_log(
        db,
        actor_user_id=current_user.id,
        action="ENGAGEMENT_REQUESTED",
        target_type="engagement",
        target_id=str(eng.id),
        payload={
            "company_org_id": str(eng.company_org_id),
            "ngo_org_id": str(eng.ngo_org_id),
            "sector": eng.sector.value,
            "budget_inr": eng.budget_inr,
        },
    )
    db.commit()
    db.refresh(eng)
    return _build_engagement_out(db, eng)


@router.get("/{engagement_id}", response_model=EngagementOut)
def get_engagement(
    engagement_id: UUID,
    current_user: User = Depends(require_roles(*ALL_ROLES)),
    db: Session = Depends(get_db),
) -> EngagementOut:
    eng = _get_engagement_or_404(db, engagement_id)
    if eng.visibility != VisibilityLevel.PUBLIC:
        _ensure_participant_or_admin(current_user, eng)
    return _build_engagement_out(db, eng)


@router.post("/{engagement_id}/confirm", response_model=EngagementOut)
def confirm_engagement(
    engagement_id: UUID,
    current_user: User = Depends(
        require_roles(UserRole.COMPANY_ADMIN, UserRole.CSR_MANAGER, UserRole.NGO_ADMIN)
    ),
    db: Session = Depends(get_db),
) -> EngagementOut:
    eng = _get_engagement_or_404(db, engagement_id)
    _ensure_participant_or_admin(current_user, eng)

    if eng.status not in (
        EngagementStatus.REQUESTED,
        EngagementStatus.UNDER_DISCUSSION,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot confirm engagement in status '{eng.status.value}'",
        )

    now_ts = datetime.now(timezone.utc)
    if current_user.organization_id == eng.company_org_id and current_user.role in (
        UserRole.COMPANY_ADMIN,
        UserRole.CSR_MANAGER,
    ):
        eng.confirmed_by_company_at = now_ts
        side = "COMPANY"
    elif (
        current_user.organization_id == eng.ngo_org_id
        and current_user.role == UserRole.NGO_ADMIN
    ):
        eng.confirmed_by_ngo_at = now_ts
        side = "NGO"
    else:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only participating company or NGO admin can confirm this engagement",
        )

    db.flush()
    append_audit_log(
        db,
        actor_user_id=current_user.id,
        action=f"ENGAGEMENT_CONFIRMED_BY_{side}",
        target_type="engagement",
        target_id=str(eng.id),
        payload={
            "side": side,
            "confirmed_by_company_at": eng.confirmed_by_company_at.isoformat()
            if eng.confirmed_by_company_at
            else None,
            "confirmed_by_ngo_at": eng.confirmed_by_ngo_at.isoformat()
            if eng.confirmed_by_ngo_at
            else None,
        },
    )
    db.commit()
    db.refresh(eng)
    return _build_engagement_out(db, eng)


@router.patch("/{engagement_id}/status", response_model=EngagementOut)
def transition_engagement_status(
    engagement_id: UUID,
    payload: EngagementStatusUpdateRequest,
    current_user: User = Depends(
        require_roles(
            UserRole.COMPANY_ADMIN,
            UserRole.CSR_MANAGER,
            UserRole.NGO_ADMIN,
            UserRole.PLATFORM_VERIFIER,
            UserRole.MODERATOR,
        )
    ),
    db: Session = Depends(get_db),
) -> EngagementOut:
    eng = _get_engagement_or_404(db, engagement_id)
    _ensure_participant_or_admin(current_user, eng)

    expected_next = ALLOWED_ENGAGEMENT_TRANSITIONS.get(eng.status)
    if expected_next != payload.status:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Invalid engagement transition '{eng.status.value}' -> '{payload.status.value}'. "
                f"Allowed next status: '{expected_next.value if expected_next else 'NONE'}'"
            ),
        )

    if payload.status == EngagementStatus.CONFIRMED:
        if eng.confirmed_by_company_at is None or eng.confirmed_by_ngo_at is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Mutual confirmation (both confirmed_by_company_at and confirmed_by_ngo_at) is required before transitioning to CONFIRMED",
            )

    prev_status = eng.status
    eng.status = payload.status
    db.flush()

    append_audit_log(
        db,
        actor_user_id=current_user.id,
        action="ENGAGEMENT_STATUS_CHANGED",
        target_type="engagement",
        target_id=str(eng.id),
        payload={
            "from_status": prev_status.value,
            "to_status": payload.status.value,
        },
    )

    if payload.status in (EngagementStatus.COMPLETED, EngagementStatus.FINAL_REVIEW):
        recompute_ngo_score_snapshot(db, eng.ngo_org_id)

    db.commit()
    db.refresh(eng)
    return _build_engagement_out(db, eng)


@router.post(
    "/{engagement_id}/milestones",
    response_model=MilestoneOut,
    status_code=status.HTTP_201_CREATED,
)
def add_milestone(
    engagement_id: UUID,
    payload: MilestoneCreateRequest,
    current_user: User = Depends(
        require_roles(UserRole.COMPANY_ADMIN, UserRole.CSR_MANAGER, UserRole.NGO_ADMIN)
    ),
    db: Session = Depends(get_db),
) -> MilestoneOut:
    eng = _get_engagement_or_404(db, engagement_id)
    _ensure_participant_or_admin(current_user, eng)

    ms = Milestone(
        engagement_id=eng.id,
        title=payload.title,
        description=payload.description,
        due_date=payload.due_date,
        status=MilestoneStatus.PENDING,
    )
    db.add(ms)
    db.flush()

    append_audit_log(
        db,
        actor_user_id=current_user.id,
        action="MILESTONE_CREATED",
        target_type="milestone",
        target_id=str(ms.id),
        payload={"engagement_id": str(eng.id), "title": ms.title},
    )
    db.commit()
    db.refresh(ms)
    return MilestoneOut(
        id=ms.id,
        engagement_id=ms.engagement_id,
        title=ms.title,
        description=ms.description,
        due_date=ms.due_date,
        status=ms.status,
        evidence_items=[],
    )


@router.post(
    "/{engagement_id}/reports",
    response_model=StatusReportOut,
    status_code=status.HTTP_201_CREATED,
)
def create_status_report(
    engagement_id: UUID,
    payload: StatusReportCreateRequest,
    current_user: User = Depends(
        require_roles(
            UserRole.COMPANY_ADMIN,
            UserRole.CSR_MANAGER,
            UserRole.REVIEWER,
            UserRole.NGO_ADMIN,
            UserRole.NGO_USER,
        )
    ),
    db: Session = Depends(get_db),
) -> StatusReportOut:
    eng = _get_engagement_or_404(db, engagement_id)
    if current_user.organization_id == eng.company_org_id and current_user.role in (
        UserRole.COMPANY_ADMIN,
        UserRole.CSR_MANAGER,
        UserRole.REVIEWER,
    ):
        author_side = AuthorSide.COMPANY
    elif current_user.organization_id == eng.ngo_org_id and current_user.role in (
        UserRole.NGO_ADMIN,
        UserRole.NGO_USER,
    ):
        author_side = AuthorSide.NGO
    else:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only participating company or NGO users can submit status reports for this engagement",
        )

    report = StatusReport(
        engagement_id=eng.id,
        author_side=author_side,
        author_user_id=current_user.id,
        period_label=payload.period_label,
        completion_pct=payload.completion_pct,
        structured_data=payload.structured_data.model_dump(),
    )
    db.add(report)
    db.flush()

    append_audit_log(
        db,
        actor_user_id=current_user.id,
        action="STATUS_REPORT_SUBMITTED",
        target_type="status_report",
        target_id=str(report.id),
        payload={
            "engagement_id": str(eng.id),
            "author_side": author_side.value,
            "period_label": payload.period_label,
            "completion_pct": payload.completion_pct,
        },
    )
    db.commit()
    db.refresh(report)
    return StatusReportOut.model_validate(report)


@router.get("/{engagement_id}/reports", response_model=list[StatusReportOut])
def list_status_reports(
    engagement_id: UUID,
    current_user: User = Depends(require_roles(*ALL_ROLES)),
    db: Session = Depends(get_db),
) -> list[StatusReportOut]:
    """Status reports are visible only to both participating parties and platform admins (never public)."""
    eng = _get_engagement_or_404(db, engagement_id)
    _ensure_participant_or_admin(current_user, eng)

    rows = db.execute(
        select(StatusReport)
        .where(StatusReport.engagement_id == eng.id)
        .order_by(StatusReport.created_at.desc())
    ).scalars().all()
    return [StatusReportOut.model_validate(r) for r in rows]
