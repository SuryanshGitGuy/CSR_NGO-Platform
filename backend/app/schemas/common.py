from datetime import date, datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.enums import (
    AuthorSide,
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
    TicketState,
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


class NGOProfileInput(BaseModel):
    summary: str | None = None
    sectors: list[SectorType] = Field(min_length=1)
    schedule_vii_clauses: list[str] = Field(min_length=1)
    states_districts: list[dict[str, str]] = Field(min_length=1)
    min_budget_inr: int = Field(ge=0)
    max_budget_inr: int = Field(ge=0)
    active_engagement_visibility: VisibilityLevel = VisibilityLevel.VERIFIED_COMPANIES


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
    ngo_profile: NGOProfileInput | None = None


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
    """Tiered visibility view: never exposes raw file_path or binary content."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    organization_id: UUID
    doc_type: DocumentType
    doc_number: str
    valid_until: date | None
    review_status: DocumentReviewStatus
    created_at: datetime


class DocumentDetailOut(DocumentSummaryOut):
    file_path: str
    file_sha256: str
    extracted_fields: dict[str, Any] | None = None
    extraction_confidence: float | None = None
    reviewed_by: UUID | None = None


class DocumentReviewUpdate(BaseModel):
    review_status: DocumentReviewStatus


class DocumentReviewResultOut(BaseModel):
    document: DocumentDetailOut
    organization_verification_status: VerificationStatus
    latest_score: ScoreSnapshotOut | None = None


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


class ReviewCreateRequest(BaseModel):
    metric_version: str = "1.0.0"
    core_scores: dict[str, float]
    sector_scores: dict[str, float]
    narrative_strengths: str | None = None
    narrative_weaknesses: str | None = None


class AnomalyFlagOut(BaseModel):
    flag_type: str
    severity: str
    summary: str
    score: float
    matched_review_ids: list[str] = []


class ReviewAnomalyResultOut(BaseModel):
    review_id: UUID
    ngo_org_id: UUID
    is_flagged: bool
    severity: str
    flag_count: int
    flags: list[AnomalyFlagOut] = []


class ModerationAnomalyItemOut(ReviewAnomalyResultOut):
    engagement_id: UUID
    engagement_title: str
    ngo_name: str
    computed_score: float
    review_state: str
    created_at: str


class ReviewSubmitResultOut(BaseModel):
    review: ReviewOut
    latest_score: ScoreSnapshotOut
    anomaly_check: ReviewAnomalyResultOut | None = None


class NGOListItemOut(BaseModel):
    organization: OrganizationOut
    profile: NGOProfileOut | None
    latest_score: ScoreSnapshotOut | None
    approved_document_count: int


class NGOSearchItemOut(BaseModel):
    organization: OrganizationOut
    profile: NGOProfileOut | None
    fit_score: float
    fit_breakdown: dict[str, float]
    trust_score: float
    performance_score: float
    confidence_level: ConfidenceLevel
    review_count: int
    active_engagement_count: int | None
    active_engagement_visibility: VisibilityLevel
    approved_document_count: int


class NGODetailOut(BaseModel):
    organization: OrganizationOut
    profile: NGOProfileOut | None
    latest_score: ScoreSnapshotOut | None
    documents: list[DocumentSummaryOut]
    reviews: list[ReviewOut]


class DuplicateMatchOut(BaseModel):
    matched_evidence_id: UUID
    milestone_id: UUID
    engagement_id: UUID
    engagement_title: str
    ngo_name: str
    same_engagement: bool
    match_type: str
    hamming_distance: int
    captured_at: str


class DuplicateCheckResultOut(BaseModel):
    evidence_id: UUID
    is_flagged: bool
    match_count: int
    matches: list[DuplicateMatchOut] = []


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
    exif_metadata: dict[str, Any] | None = None
    beneficiary_consent_confirmed: bool
    verification_status: EvidenceVerificationStatus
    duplicate_check: DuplicateCheckResultOut | None = None


class MilestoneCreateRequest(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    description: str | None = None
    due_date: date


class MilestoneStatusUpdateRequest(BaseModel):
    status: MilestoneStatus


class MilestoneOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    engagement_id: UUID
    title: str
    description: str | None
    due_date: date
    status: MilestoneStatus
    evidence_items: list[EvidenceOut] = []


class EngagementCreateRequest(BaseModel):
    ngo_org_id: UUID
    title: str = Field(min_length=3, max_length=255)
    sector: SectorType
    state: str = Field(min_length=2, max_length=100)
    district: str = Field(min_length=2, max_length=100)
    budget_inr: int = Field(gt=0)
    visibility: VisibilityLevel = VisibilityLevel.VERIFIED_COMPANIES
    milestones: list[MilestoneCreateRequest] = []


class EngagementStatusUpdateRequest(BaseModel):
    status: EngagementStatus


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


class StatusReportStructuredData(BaseModel):
    done: str
    remaining: str
    blockers: str = ""
    spend_inr: int = Field(ge=0)


class StatusReportCreateRequest(BaseModel):
    period_label: str = Field(min_length=2, max_length=50)
    completion_pct: int = Field(ge=0, le=100)
    structured_data: StatusReportStructuredData


class StatusReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    engagement_id: UUID
    author_side: AuthorSide
    author_user_id: UUID
    period_label: str
    completion_pct: int
    structured_data: dict[str, Any]
    created_at: datetime


class TicketCreateRequest(BaseModel):
    review_id: UUID
    ngo_public_reply: str | None = None
    dispute_reason: str | None = None


class TicketReplyRequest(BaseModel):
    ngo_public_reply: str = Field(min_length=1)


class TicketModerateRequest(BaseModel):
    state: TicketState
    decision_notes: str = Field(min_length=2)
    adjusted_core_scores: dict[str, float] | None = None
    adjusted_sector_scores: dict[str, float] | None = None
    recalculate_score: bool = True


class TicketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    review_id: UUID
    raised_by_org_id: UUID
    ngo_public_reply: str | None
    dispute_reason: str | None
    state: TicketState
    moderator_id: UUID | None
    decision_notes: str | None
    updated_at: datetime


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
