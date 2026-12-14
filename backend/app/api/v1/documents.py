from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import PLATFORM_ADMIN_ROLES, require_roles
from app.db.session import get_db
from app.models import (
    Document,
    DocumentReviewStatus,
    DocumentType,
    User,
    UserRole,
)
from app.schemas.common import DocumentDetailOut, DocumentReviewUpdate
from app.services.audit import append_audit_log
from app.services.storage import build_object_key, get_storage_backend

router = APIRouter(prefix="/documents", tags=["Documents"])

UPLOAD_ALLOWED_ROLES = (
    UserRole.COMPANY_ADMIN,
    UserRole.CSR_MANAGER,
    UserRole.NGO_ADMIN,
    UserRole.NGO_USER,
    UserRole.PLATFORM_VERIFIER,
)


@router.get("", response_model=list[DocumentDetailOut])
def list_org_documents(
    current_user: User = Depends(require_roles(*UPLOAD_ALLOWED_ROLES, UserRole.MODERATOR)),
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


@router.patch("/{doc_id}/review", response_model=DocumentDetailOut)
def review_document(
    doc_id: UUID,
    payload: DocumentReviewUpdate,
    current_user: User = Depends(require_roles(*PLATFORM_ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> DocumentDetailOut:
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found",
        )

    doc.review_status = payload.review_status
    doc.reviewed_by = current_user.id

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
    db.commit()
    db.refresh(doc)
    return DocumentDetailOut.model_validate(doc)
