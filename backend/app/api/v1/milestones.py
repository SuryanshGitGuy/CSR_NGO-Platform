from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import PLATFORM_ADMIN_ROLES, require_roles
from app.db.session import get_db
from app.models import (
    CaptureMethod,
    Engagement,
    Evidence,
    EvidenceVerificationStatus,
    Milestone,
    MilestoneStatus,
    User,
    UserRole,
)
from app.schemas.common import (
    DuplicateCheckResultOut,
    EvidenceOut,
    MilestoneOut,
    MilestoneStatusUpdateRequest,
)
from app.services.audit import append_audit_log
from app.services.evidence_integrity import check_evidence_duplicates
from app.services.exif import extract_image_metadata
from app.services.storage import build_object_key, get_storage_backend

router = APIRouter(prefix="/milestones", tags=["Milestones & Evidence"])


@router.post(
    "/{milestone_id}/evidence",
    response_model=EvidenceOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_milestone_evidence(
    milestone_id: UUID,
    capture_method: CaptureMethod = Form(...),
    beneficiary_consent_confirmed: bool = Form(...),
    latitude: float | None = Form(default=None),
    longitude: float | None = Form(default=None),
    captured_at: datetime | None = Form(default=None),
    file: UploadFile = File(...),
    current_user: User = Depends(
        require_roles(UserRole.NGO_ADMIN, UserRole.NGO_USER, UserRole.PLATFORM_VERIFIER)
    ),
    db: Session = Depends(get_db),
) -> EvidenceOut:
    if not beneficiary_consent_confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="beneficiary_consent_confirmed must be true to upload field evidence",
        )

    milestone = db.get(Milestone, milestone_id)
    if milestone is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Milestone not found",
        )

    eng = db.get(Engagement, milestone.engagement_id)
    if eng is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Parent engagement not found",
        )

    if (
        current_user.role != UserRole.PLATFORM_VERIFIER
        and current_user.organization_id != eng.ngo_org_id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the engaged NGO can upload evidence for this milestone",
        )

    data = await file.read()
    if not data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded evidence file is empty",
        )

    try:
        exif_res = extract_image_metadata(data)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    resolved_lat = exif_res.latitude if exif_res.latitude is not None else latitude
    resolved_lon = exif_res.longitude if exif_res.longitude is not None else longitude
    resolved_captured_at = (
        exif_res.captured_at
        or captured_at
        or datetime.now(timezone.utc)
    )
    if resolved_captured_at.tzinfo is None:
        resolved_captured_at = resolved_captured_at.replace(tzinfo=timezone.utc)

    storage = get_storage_backend()
    key = build_object_key(
        f"evidence/{eng.id}",
        file.filename or "evidence.jpg",
    )
    stored = storage.save(
        data,
        key=key,
        content_type=file.content_type or "image/jpeg",
        original_filename=file.filename or "evidence.jpg",
    )

    has_gps = resolved_lat is not None and resolved_lon is not None
    ev_status = (
        EvidenceVerificationStatus.VERIFIED
        if has_gps
        else EvidenceVerificationStatus.PENDING
    )

    ev = Evidence(
        milestone_id=milestone.id,
        uploaded_by=current_user.id,
        file_path=stored.file_path,
        file_sha256=stored.file_sha256,
        perceptual_hash=exif_res.perceptual_hash,
        capture_method=capture_method,
        latitude=resolved_lat,
        longitude=resolved_lon,
        captured_at=resolved_captured_at,
        exif_metadata=exif_res.exif_metadata,
        beneficiary_consent_confirmed=True,
        verification_status=ev_status,
    )
    db.add(ev)

    if milestone.status in (MilestoneStatus.PENDING, MilestoneStatus.FLAGGED):
        milestone.status = MilestoneStatus.SUBMITTED

    db.flush()

    dup_report = check_evidence_duplicates(db, ev.id)
    if dup_report["is_flagged"]:
        ev.verification_status = EvidenceVerificationStatus.FLAGGED
        db.flush()
        min_dist = min(
            (m["hamming_distance"] for m in dup_report["matches"]),
            default=0,
        )
        append_audit_log(
            db,
            actor_user_id=current_user.id,
            action="EVIDENCE_DUPLICATE_FLAGGED",
            target_type="evidence",
            target_id=str(ev.id),
            payload={
                "match_count": dup_report["match_count"],
                "min_hamming_distance": min_dist,
                "matched_evidence_ids": [
                    m["matched_evidence_id"] for m in dup_report["matches"]
                ],
            },
        )

    append_audit_log(
        db,
        actor_user_id=current_user.id,
        action="EVIDENCE_UPLOADED",
        target_type="evidence",
        target_id=str(ev.id),
        payload={
            "milestone_id": str(milestone.id),
            "engagement_id": str(eng.id),
            "file_sha256": stored.file_sha256,
            "perceptual_hash": exif_res.perceptual_hash,
            "has_gps": has_gps,
            "milestone_status": milestone.status.value,
            "verification_status": ev.verification_status.value,
        },
    )
    db.commit()
    db.refresh(ev)
    out = EvidenceOut.model_validate(ev)
    out.duplicate_check = DuplicateCheckResultOut.model_validate(dup_report)
    return out


@router.patch("/{milestone_id}/status", response_model=MilestoneOut)
def update_milestone_status(
    milestone_id: UUID,
    payload: MilestoneStatusUpdateRequest,
    current_user: User = Depends(
        require_roles(
            UserRole.COMPANY_ADMIN,
            UserRole.CSR_MANAGER,
            *PLATFORM_ADMIN_ROLES,
        )
    ),
    db: Session = Depends(get_db),
) -> MilestoneOut:
    milestone = db.get(Milestone, milestone_id)
    if milestone is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Milestone not found",
        )
    eng = db.get(Engagement, milestone.engagement_id)
    if eng is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Parent engagement not found",
        )
    if (
        current_user.role not in PLATFORM_ADMIN_ROLES
        and current_user.organization_id != eng.company_org_id
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the engaging company or platform admin can update milestone status",
        )

    prev_status = milestone.status
    milestone.status = payload.status
    db.flush()

    append_audit_log(
        db,
        actor_user_id=current_user.id,
        action="MILESTONE_STATUS_UPDATED",
        target_type="milestone",
        target_id=str(milestone.id),
        payload={
            "from_status": prev_status.value,
            "to_status": payload.status.value,
        },
    )
    db.commit()
    db.refresh(milestone)
    return MilestoneOut(
        id=milestone.id,
        engagement_id=milestone.engagement_id,
        title=milestone.title,
        description=milestone.description,
        due_date=milestone.due_date,
        status=milestone.status,
        evidence_items=[EvidenceOut.model_validate(ev) for ev in milestone.evidence_items],
    )
