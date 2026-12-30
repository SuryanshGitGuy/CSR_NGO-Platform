from datetime import date
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import ALL_ROLES, PLATFORM_ADMIN_ROLES, require_roles
from app.db.session import get_db
from app.models import (
    Document,
    DocumentReviewStatus,
    DocumentType,
    Organization,
    OrgType,
    User,
    UserRole,
    VerificationStatus,
)
from app.schemas.common import (
    DocumentDetailOut,
    DocumentReviewResultOut,
    DocumentReviewUpdate,
    DocumentSummaryOut,
    ScoreSnapshotOut,
)
from app.services.audit import append_audit_log
from app.services.doc_extractor import append_mismatch_warnings, extract_document_fields
from app.services.scoring import REQUIRED_NGO_DOC_TYPES, recompute_ngo_score_snapshot
from app.services.storage import build_object_key, get_storage_backend

router = APIRouter(prefix="/documents", tags=["Documents"])

UPLOAD_ALLOWED_ROLES = (
    UserRole.COMPANY_ADMIN,
    UserRole.CSR_MANAGER,
    UserRole.NGO_ADMIN,
    UserRole.NGO_USER,
    UserRole.PLATFORM_VERIFIER,
)


def _can_access_full_document(user: User, doc: Document) -> bool:
    if user.role == UserRole.PLATFORM_VERIFIER:
        return True
    return user.organization_id == doc.organization_id and user.role in (
        UserRole.NGO_ADMIN,
        UserRole.COMPANY_ADMIN,
    )


@router.get("", response_model=list[DocumentDetailOut])
def list_org_documents(
    current_user: User = Depends(
        require_roles(*UPLOAD_ALLOWED_ROLES, UserRole.MODERATOR)
    ),
    db: Session = Depends(get_db),
) -> list[DocumentDetailOut]:
    stmt = select(Document).order_by(Document.created_at.desc())
    if current_user.role not in PLATFORM_ADMIN_ROLES:
        stmt = stmt.where(Document.organization_id == current_user.organization_id)
    rows = db.execute(stmt).scalars().all()
    return [DocumentDetailOut.model_validate(r) for r in rows]


@router.post(
    "/upload",
    response_model=DocumentDetailOut,
    status_code=status.HTTP_201_CREATED,
)
async def upload_document(
    doc_type: DocumentType = Form(...),
    doc_number: str = Form(...),
    valid_until: date | None = Form(default=None),
    file: UploadFile = File(...),
    current_user: User = Depends(require_roles(*UPLOAD_ALLOWED_ROLES)),
    db: Session = Depends(get_db),
) -> DocumentDetailOut:
    data = await file.read()
    if not data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty",
        )

    storage = get_storage_backend()
    key = build_object_key(
        f"documents/{current_user.organization_id}",
        file.filename or "document.bin",
    )
    stored = storage.save(
        data,
        key=key,
        content_type=file.content_type or "application/octet-stream",
        original_filename=file.filename or "document.bin",
    )

    doc = Document(
        organization_id=current_user.organization_id,
        doc_type=doc_type,
        doc_number=doc_number,
        file_path=stored.file_path,
        file_sha256=stored.file_sha256,
        valid_until=valid_until,
        review_status=DocumentReviewStatus.PENDING,
    )
    db.add(doc)
    db.flush()

    append_audit_log(
        db,
        actor_user_id=current_user.id,
        action="DOC_UPLOADED",
        target_type="document",
        target_id=str(doc.id),
        payload={
            "doc_type": doc_type.value,
            "doc_number": doc_number,
            "file_sha256": stored.file_sha256,
            "storage_backend": stored.storage_backend,
        },
    )
    db.commit()
    db.refresh(doc)
    return DocumentDetailOut.model_validate(doc)


@router.get("/{doc_id}", response_model=DocumentDetailOut | DocumentSummaryOut)
def get_document_metadata(
    doc_id: UUID,
    current_user: User = Depends(require_roles(*ALL_ROLES)),
    db: Session = Depends(get_db),
) -> DocumentDetailOut | DocumentSummaryOut:
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )
    if _can_access_full_document(current_user, doc):
        return DocumentDetailOut.model_validate(doc)
    return DocumentSummaryOut.model_validate(doc)


@router.get("/{doc_id}/download")
def download_document_binary(
    doc_id: UUID,
    current_user: User = Depends(require_roles(*ALL_ROLES)),
    db: Session = Depends(get_db),
) -> Response:
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )
    if not _can_access_full_document(current_user, doc):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Document binary downloads are restricted to owning org admins and PLATFORM_VERIFIER",
        )

    storage = get_storage_backend()
    if not storage.exists(doc.file_path):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document file missing in storage",
        )
    content = storage.read(doc.file_path)
    filename = Path(doc.file_path).name
    return Response(
        content=content,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "X-File-SHA256": doc.file_sha256,
        },
    )


@router.patch("/{doc_id}/review", response_model=DocumentReviewResultOut)
def review_document(
    doc_id: UUID,
    payload: DocumentReviewUpdate,
    current_user: User = Depends(require_roles(UserRole.PLATFORM_VERIFIER)),
    db: Session = Depends(get_db),
) -> DocumentReviewResultOut:
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )

    org = db.get(Organization, doc.organization_id)
    if org is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document organization not found",
        )

    doc.review_status = payload.review_status
    doc.reviewed_by = current_user.id
    db.flush()

    append_audit_log(
        db,
        actor_user_id=current_user.id,
        action=f"DOC_{payload.review_status.value}",
        target_type="document",
        target_id=str(doc.id),
        payload={
            "organization_id": str(doc.organization_id),
            "doc_type": doc.doc_type.value,
            "review_status": payload.review_status.value,
        },
    )

    today = date.today()
    org_docs = db.execute(
        select(Document).where(Document.organization_id == org.id)
    ).scalars().all()

    prev_org_status = org.verification_status
    if org.org_type == OrgType.NGO:
        approved_valid_types = {
            d.doc_type
            for d in org_docs
            if d.doc_type in REQUIRED_NGO_DOC_TYPES
            and d.review_status == DocumentReviewStatus.APPROVED
            and (d.valid_until is None or d.valid_until >= today)
        }
        if approved_valid_types == REQUIRED_NGO_DOC_TYPES:
            org.verification_status = VerificationStatus.VERIFIED
        elif prev_org_status == VerificationStatus.VERIFIED:
            org.verification_status = VerificationStatus.PENDING
    elif org.org_type == OrgType.COMPANY:
        has_valid_auth = any(
            d.doc_type == DocumentType.AUTH_LETTER
            and d.review_status == DocumentReviewStatus.APPROVED
            and (d.valid_until is None or d.valid_until >= today)
            for d in org_docs
        )
        if has_valid_auth:
            org.verification_status = VerificationStatus.VERIFIED
        elif prev_org_status == VerificationStatus.VERIFIED:
            org.verification_status = VerificationStatus.PENDING

    if org.verification_status != prev_org_status:
        db.flush()
        append_audit_log(
            db,
            actor_user_id=current_user.id,
            action=(
                "ORG_VERIFIED"
                if org.verification_status == VerificationStatus.VERIFIED
                else "ORG_VERIFICATION_REVOKED"
            ),
            target_type="organization",
            target_id=str(org.id),
            payload={
                "previous_status": prev_org_status.value,
                "new_status": org.verification_status.value,
                "triggered_by_document_id": str(doc.id),
            },
        )

    latest_snapshot = None
    if org.org_type == OrgType.NGO:
        latest_snapshot = recompute_ngo_score_snapshot(db, org.id)

    db.commit()
    db.refresh(doc)
    db.refresh(org)
    if latest_snapshot is not None:
        db.refresh(latest_snapshot)

    return DocumentReviewResultOut(
        document=DocumentDetailOut.model_validate(doc),
        organization_verification_status=org.verification_status,
        latest_score=(
            ScoreSnapshotOut.model_validate(latest_snapshot)
            if latest_snapshot is not None
            else None
        ),
    )


@router.post("/{document_id}/extract", response_model=DocumentDetailOut)
def extract_document_metadata(
    document_id: UUID,
    current_user: User = Depends(require_roles(*ALL_ROLES)),
    db: Session = Depends(get_db),
) -> DocumentDetailOut:
    doc = db.get(Document, document_id)
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )

    is_verifier = current_user.role == UserRole.PLATFORM_VERIFIER
    is_owning_ngo_admin = (
        current_user.role == UserRole.NGO_ADMIN
        and current_user.organization_id == doc.organization_id
    )
    if not (is_verifier or is_owning_ngo_admin):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="AI extraction is restricted to PLATFORM_VERIFIER and the owning NGO_ADMIN",
        )

    storage = get_storage_backend()
    if not storage.exists(doc.file_path):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document file missing in storage",
        )

    try:
        extracted = extract_document_fields(doc.file_path, doc.doc_type.value)
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"AI extraction failed: {exc}",
        ) from exc

    enriched = append_mismatch_warnings(extracted, doc.doc_number)
    doc.extracted_fields = enriched
    doc.extraction_confidence = enriched["confidence"]
    db.flush()

    append_audit_log(
        db,
        actor_user_id=current_user.id,
        action="DOC_AI_EXTRACTED",
        target_type="document",
        target_id=str(doc.id),
        payload={
            "doc_type": doc.doc_type.value,
            "confidence": doc.extraction_confidence,
            "source": enriched.get("source", "unknown"),
        },
    )
    db.commit()
    db.refresh(doc)
    return DocumentDetailOut.model_validate(doc)
