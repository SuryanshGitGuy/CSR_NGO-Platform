from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import ALL_ROLES, PLATFORM_ADMIN_ROLES, require_roles
from app.db.session import get_db
from app.models import (
    Engagement,
    MetricSet,
    Review,
    ReviewState,
    Ticket,
    TicketState,
    User,
    UserRole,
)
from app.schemas.common import (
    TicketCreateRequest,
    TicketModerateRequest,
    TicketOut,
    TicketReplyRequest,
)
from app.services.audit import append_audit_log
from app.services.scoring import compute_review_score, recompute_ngo_score_snapshot

router = APIRouter(prefix="/tickets", tags=["Tickets & Right of Reply"])

ALLOWED_TICKET_TRANSITIONS: dict[TicketState, set[TicketState]] = {
    TicketState.OPEN: {
        TicketState.UNDER_REVIEW,
        TicketState.RESOLVED,
        TicketState.REJECTED,
    },
    TicketState.UNDER_REVIEW: {TicketState.RESOLVED, TicketState.REJECTED},
    TicketState.RESOLVED: set(),
    TicketState.REJECTED: set(),
}


@router.get("", response_model=list[TicketOut])
def list_tickets(
    current_user: User = Depends(require_roles(*ALL_ROLES)),
    db: Session = Depends(get_db),
) -> list[TicketOut]:
    rows = db.execute(
        select(Ticket).order_by(Ticket.updated_at.desc())
    ).scalars().all()
    if current_user.role in PLATFORM_ADMIN_ROLES:
        return [TicketOut.model_validate(t) for t in rows]

    visible: list[TicketOut] = []
    for t in rows:
        rev = db.get(Review, t.review_id)
        eng = db.get(Engagement, rev.engagement_id) if rev else None
        if eng and current_user.organization_id in (
            eng.company_org_id,
            eng.ngo_org_id,
        ):
            visible.append(TicketOut.model_validate(t))
    return visible


@router.post("", response_model=TicketOut, status_code=status.HTTP_201_CREATED)
def create_ticket(
    payload: TicketCreateRequest,
    current_user: User = Depends(require_roles(UserRole.NGO_ADMIN)),
    db: Session = Depends(get_db),
) -> TicketOut:
    review = db.get(Review, payload.review_id)
    if review is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Review not found",
        )
    eng = db.get(Engagement, review.engagement_id)
    if eng is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Parent engagement not found",
        )
    if current_user.organization_id != eng.ngo_org_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the reviewed NGO's NGO_ADMIN can raise a ticket or public reply",
        )
    if not payload.ngo_public_reply and not payload.dispute_reason:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Provide ngo_public_reply or dispute_reason",
        )

    ticket = Ticket(
        review_id=review.id,
        raised_by_org_id=current_user.organization_id,
        ngo_public_reply=payload.ngo_public_reply,
        dispute_reason=payload.dispute_reason,
        state=TicketState.OPEN,
        updated_at=datetime.now(timezone.utc),
    )
    db.add(ticket)

    if payload.dispute_reason:
        review.state = ReviewState.UNDER_TICKET_REVIEW

    db.flush()
    append_audit_log(
        db,
        actor_user_id=current_user.id,
        action="TICKET_OPENED",
        target_type="ticket",
        target_id=str(ticket.id),
        payload={
            "review_id": str(review.id),
            "engagement_id": str(eng.id),
            "has_dispute": bool(payload.dispute_reason),
            "has_public_reply": bool(payload.ngo_public_reply),
        },
    )
    db.commit()
    db.refresh(ticket)
    return TicketOut.model_validate(ticket)


@router.patch("/{ticket_id}/reply", response_model=TicketOut)
def post_public_reply(
    ticket_id: UUID,
    payload: TicketReplyRequest,
    current_user: User = Depends(require_roles(UserRole.NGO_ADMIN)),
    db: Session = Depends(get_db),
) -> TicketOut:
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticket not found",
        )
    if ticket.raised_by_org_id != current_user.organization_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the raising NGO's NGO_ADMIN can post a public reply on this ticket",
        )

    ticket.ngo_public_reply = payload.ngo_public_reply
    ticket.updated_at = datetime.now(timezone.utc)
    db.flush()

    append_audit_log(
        db,
        actor_user_id=current_user.id,
        action="TICKET_PUBLIC_REPLY_POSTED",
        target_type="ticket",
        target_id=str(ticket.id),
        payload={"review_id": str(ticket.review_id)},
    )
    db.commit()
    db.refresh(ticket)
    return TicketOut.model_validate(ticket)


@router.patch("/{ticket_id}/moderate", response_model=TicketOut)
def moderate_ticket(
    ticket_id: UUID,
    payload: TicketModerateRequest,
    current_user: User = Depends(
        require_roles(UserRole.MODERATOR, UserRole.PLATFORM_VERIFIER)
    ),
    db: Session = Depends(get_db),
) -> TicketOut:
    ticket = db.get(Ticket, ticket_id)
    if ticket is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticket not found",
        )
    review = db.get(Review, ticket.review_id)
    if review is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Associated review not found",
        )
    eng = db.get(Engagement, review.engagement_id)
    if eng is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Associated engagement not found",
        )

    # Conflict-of-interest check
    if current_user.organization_id in (eng.company_org_id, eng.ngo_org_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Moderator conflict-of-interest: cannot moderate a ticket involving your own organization",
        )

    allowed_next = ALLOWED_TICKET_TRANSITIONS.get(ticket.state, set())
    if payload.state not in allowed_next:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Invalid ticket state transition '{ticket.state.value}' -> '{payload.state.value}'"
            ),
        )

    prev_state = ticket.state
    ticket.state = payload.state
    ticket.moderator_id = current_user.id
    ticket.decision_notes = payload.decision_notes
    ticket.updated_at = datetime.now(timezone.utc)

    if payload.state == TicketState.UNDER_REVIEW:
        review.state = ReviewState.UNDER_TICKET_REVIEW
    elif payload.state == TicketState.REJECTED:
        if review.state == ReviewState.UNDER_TICKET_REVIEW:
            review.state = ReviewState.PUBLISHED
    elif payload.state == TicketState.RESOLVED:
        if (
            payload.adjusted_core_scores is not None
            and payload.adjusted_sector_scores is not None
        ):
            metric_set = db.get(MetricSet, review.metric_version)
            if metric_set is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"MetricSet '{review.metric_version}' not found",
                )
            try:
                new_score = compute_review_score(
                    payload.adjusted_core_scores,
                    payload.adjusted_sector_scores,
                    eng.sector,
                    metric_set,
                )
            except ValueError as exc:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=str(exc),
                ) from exc

            review.state = ReviewState.SUPERSEDED
            db.flush()
            new_review = Review(
                engagement_id=eng.id,
                submitted_by=review.submitted_by,
                metric_version=review.metric_version,
                version_number=review.version_number + 1,
                core_scores=payload.adjusted_core_scores,
                sector_scores=payload.adjusted_sector_scores,
                computed_score=new_score,
                narrative_strengths=review.narrative_strengths,
                narrative_weaknesses=review.narrative_weaknesses,
                state=ReviewState.PUBLISHED,
            )
            db.add(new_review)
        else:
            review.state = ReviewState.PUBLISHED

    db.flush()
    append_audit_log(
        db,
        actor_user_id=current_user.id,
        action=f"TICKET_{payload.state.value}",
        target_type="ticket",
        target_id=str(ticket.id),
        payload={
            "review_id": str(review.id),
            "from_state": prev_state.value,
            "to_state": payload.state.value,
            "decision_notes": payload.decision_notes,
        },
    )

    if payload.recalculate_score and payload.state in (
        TicketState.RESOLVED,
        TicketState.REJECTED,
    ):
        recompute_ngo_score_snapshot(
            db, eng.ngo_org_id, metric_version=review.metric_version
        )

    db.commit()
    db.refresh(ticket)
    return TicketOut.model_validate(ticket)
