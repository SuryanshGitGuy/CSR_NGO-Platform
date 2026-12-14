from datetime import date, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.enums import (
    CaptureMethod,
    ConfidenceLevel,
    DocumentReviewStatus,
    DocumentType,
    EngagementStatus,
    EvidenceVerificationStatus,
    MilestoneStatus,
    OrgType,
    ReviewState,
    SectorType,
    UserRole,
    VerificationStatus,
    VisibilityLevel,
)


class OrganizationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    org_type: OrgType
    registration_cin_or_darpan: str
    verification_status: VerificationStatus
    created_at: datetime


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    full_name: str
    email: EmailStr
    role: UserRole
    is_active: bool
    created_at: datetime


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)


class RegisterOrgRequest(BaseModel):
    organization_name: str = Field(min_length=2, max_length=255)
    org_type: OrgType
    registration_cin_or_darpan: str = Field(min_length=3, max_length=100)
    full_name: str = Field(min_length=2, max_length=255)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class AuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
    organization: OrganizationOut


class ScoreSnapshotOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    ngo_org_id: UUID
    trust_score: float
    performance_score: float
    confidence_level: ConfidenceLevel
    review_count: int
    components: dict[str, Any]
    metric_version: str
    computed_at: datetime


class NGOProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    summary: str | None
    sectors: list[str]
    schedule_vii_clauses: list[str]
    states_districts: list[dict[str, str]]
    min_budget_inr: int
    max_budget_inr: int
    active_engagement_visibility: VisibilityLevel


class DocumentSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    doc_type: DocumentType
    doc_number: str
    file_sha256: str
    valid_until: date | None
    review_status: DocumentReviewStatus
    created_at: datetime


class DocumentDetailOut(DocumentSummaryOut):
    file_path: str
    extracted_fields: dict[str, Any] | None = None
    extraction_confidence: float | None = None
    reviewed_by: UUID | None = None


class DocumentReviewUpdate(BaseModel):
    review_status: DocumentReviewStatus


class ReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    engagement_id: UUID
    submitted_by: UUID
    metric_version: str
    version_number: int
    core_scores: dict[str, Any]
    sector_scores: dict[str, Any]
    computed_score: float
    narrative_strengths: str | None
    narrative_weaknesses: str | None
    state: ReviewState
    created_at: datetime


class NGOListItemOut(BaseModel):
    organization: OrganizationOut
    profile: NGOProfileOut | None
    latest_score: ScoreSnapshotOut | None
    approved_document_count: int


class NGODetailOut(BaseModel):
    organization: OrganizationOut
    profile: NGOProfileOut | None
    latest_score: ScoreSnapshotOut | None
    documents: list[DocumentSummaryOut]
    reviews: list[ReviewOut]


class EvidenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    milestone_id: UUID
    uploaded_by: UUID
    file_path: str
    file_sha256: str
    perceptual_hash: str | None
    capture_method: CaptureMethod
    latitude: float | None
    longitude: float | None
    captured_at: datetime
    beneficiary_consent_confirmed: bool
    verification_status: EvidenceVerificationStatus


class MilestoneOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    engagement_id: UUID
    title: str
    description: str | None
    due_date: date
    status: MilestoneStatus
    evidence_items: list[EvidenceOut] = []


class EngagementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    company_org_id: UUID
    ngo_org_id: UUID
    company_name: str
    ngo_name: str
    title: str
    sector: SectorType
    state: str
    district: str
    budget_inr: int
    status: EngagementStatus
    visibility: VisibilityLevel
    confirmed_by_company_at: datetime | None
    confirmed_by_ngo_at: datetime | None
    created_at: datetime
    milestones: list[MilestoneOut] = []


class MetricSetOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    version: str
    core_metrics: dict[str, Any]
    sector_modules: dict[str, Any]
    effective_date: date
    change_log: str | None


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    actor_user_id: UUID | None
    action: str
    target_type: str
    target_id: str
    payload: dict[str, Any]
    prev_hash: str
    entry_hash: str
    created_at: datetime


class AuditChainVerifyOut(BaseModel):
    valid: bool
    total_entries: int
    latest_hash: str
    broken_at_id: int | None = None
    reason: str | None = None
