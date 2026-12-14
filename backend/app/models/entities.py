import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CHAR,
    Date,
    DateTime,
    Double,
    Enum as SAEnum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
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


def pg_enum(enum_cls: type, name: str) -> SAEnum:
    return SAEnum(
        enum_cls,
        name=name,
        values_callable=lambda obj: [e.value for e in obj],
    )


class Organization(Base):
    __tablename__ = "organizations"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    org_type: Mapped[OrgType] = mapped_column(
        pg_enum(OrgType, "org_type_enum"), nullable=False
    )
    registration_cin_or_darpan: Mapped[str] = mapped_column(
        String(100), unique=True, nullable=False
    )
    verification_status: Mapped[VerificationStatus] = mapped_column(
        pg_enum(VerificationStatus, "verification_status_enum"),
        nullable=False,
        default=VerificationStatus.PENDING,
        server_default=VerificationStatus.PENDING.value,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    users: Mapped[list["User"]] = relationship(back_populates="organization")
    ngo_profile: Mapped["NGOProfile | None"] = relationship(
        back_populates="organization", uselist=False
    )
    documents: Mapped[list["Document"]] = relationship(back_populates="organization")
    score_snapshots: Mapped[list["ScoreSnapshot"]] = relationship(
        back_populates="ngo_organization"
    )


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False
    )
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        pg_enum(UserRole, "user_role_enum"), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    organization: Mapped["Organization"] = relationship(back_populates="users")


class NGOProfile(Base):
    __tablename__ = "ngo_profiles"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), unique=True, nullable=False
    )
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    sectors: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    schedule_vii_clauses: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    states_districts: Mapped[list[dict[str, str]]] = mapped_column(JSONB, nullable=False)
    min_budget_inr: Mapped[int] = mapped_column(BigInteger, nullable=False)
    max_budget_inr: Mapped[int] = mapped_column(BigInteger, nullable=False)
    active_engagement_visibility: Mapped[VisibilityLevel] = mapped_column(
        pg_enum(VisibilityLevel, "visibility_level_enum"),
        nullable=False,
        default=VisibilityLevel.VERIFIED_COMPANIES,
        server_default=VisibilityLevel.VERIFIED_COMPANIES.value,
    )

    organization: Mapped["Organization"] = relationship(back_populates="ngo_profile")


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    organization_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False
    )
    doc_type: Mapped[DocumentType] = mapped_column(
        pg_enum(DocumentType, "doc_type_enum"), nullable=False
    )
    doc_number: Mapped[str] = mapped_column(String(100), nullable=False)
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    file_sha256: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    valid_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    extracted_fields: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    extraction_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    review_status: Mapped[DocumentReviewStatus] = mapped_column(
        pg_enum(DocumentReviewStatus, "document_review_status_enum"),
        nullable=False,
        default=DocumentReviewStatus.PENDING,
        server_default=DocumentReviewStatus.PENDING.value,
    )
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    organization: Mapped["Organization"] = relationship(back_populates="documents")
    reviewer: Mapped["User | None"] = relationship(foreign_keys=[reviewed_by])


class Engagement(Base):
    __tablename__ = "engagements"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    company_org_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False
    )
    ngo_org_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    sector: Mapped[SectorType] = mapped_column(
        pg_enum(SectorType, "sector_type_enum"), nullable=False
    )
    state: Mapped[str] = mapped_column(String(100), nullable=False)
    district: Mapped[str] = mapped_column(String(100), nullable=False)
    budget_inr: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[EngagementStatus] = mapped_column(
        pg_enum(EngagementStatus, "engagement_status_enum"),
        nullable=False,
        default=EngagementStatus.REQUESTED,
        server_default=EngagementStatus.REQUESTED.value,
    )
    visibility: Mapped[VisibilityLevel] = mapped_column(
        pg_enum(VisibilityLevel, "visibility_level_enum"),
        nullable=False,
        default=VisibilityLevel.VERIFIED_COMPANIES,
        server_default=VisibilityLevel.VERIFIED_COMPANIES.value,
    )
    confirmed_by_company_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    confirmed_by_ngo_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    company_organization: Mapped["Organization"] = relationship(
        foreign_keys=[company_org_id]
    )
    ngo_organization: Mapped["Organization"] = relationship(
        foreign_keys=[ngo_org_id]
    )
    milestones: Mapped[list["Milestone"]] = relationship(back_populates="engagement")
    status_reports: Mapped[list["StatusReport"]] = relationship(
        back_populates="engagement"
    )
    reviews: Mapped[list["Review"]] = relationship(back_populates="engagement")


class Milestone(Base):
    __tablename__ = "milestones"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    engagement_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("engagements.id"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[MilestoneStatus] = mapped_column(
        pg_enum(MilestoneStatus, "milestone_status_enum"),
        nullable=False,
        default=MilestoneStatus.PENDING,
        server_default=MilestoneStatus.PENDING.value,
    )

    engagement: Mapped["Engagement"] = relationship(back_populates="milestones")
    evidence_items: Mapped[list["Evidence"]] = relationship(back_populates="milestone")


class Evidence(Base):
    __tablename__ = "evidence"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    milestone_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("milestones.id"), nullable=False
    )
    uploaded_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    file_sha256: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    perceptual_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    capture_method: Mapped[CaptureMethod] = mapped_column(
        pg_enum(CaptureMethod, "capture_method_enum"), nullable=False
    )
    latitude: Mapped[float | None] = mapped_column(Double, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Double, nullable=True)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    exif_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    beneficiary_consent_confirmed: Mapped[bool] = mapped_column(
        Boolean, nullable=False
    )
    verification_status: Mapped[EvidenceVerificationStatus] = mapped_column(
        pg_enum(EvidenceVerificationStatus, "evidence_verification_status_enum"),
        nullable=False,
        default=EvidenceVerificationStatus.PENDING,
        server_default=EvidenceVerificationStatus.PENDING.value,
    )

    milestone: Mapped["Milestone"] = relationship(back_populates="evidence_items")
    uploader: Mapped["User"] = relationship(foreign_keys=[uploaded_by])


class StatusReport(Base):
    __tablename__ = "status_reports"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    engagement_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("engagements.id"), nullable=False
    )
    author_side: Mapped[AuthorSide] = mapped_column(
        pg_enum(AuthorSide, "author_side_enum"), nullable=False
    )
    author_user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    period_label: Mapped[str] = mapped_column(String(50), nullable=False)
    completion_pct: Mapped[int] = mapped_column(Integer, nullable=False)
    structured_data: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    engagement: Mapped["Engagement"] = relationship(back_populates="status_reports")
    author: Mapped["User"] = relationship(foreign_keys=[author_user_id])


class MetricSet(Base):
    __tablename__ = "metric_sets"

    version: Mapped[str] = mapped_column(String(20), primary_key=True)
    core_metrics: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    sector_modules: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    effective_date: Mapped[date] = mapped_column(Date, nullable=False)
    change_log: Mapped[str | None] = mapped_column(Text, nullable=True)


class Review(Base):
    __tablename__ = "reviews"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    engagement_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("engagements.id"), nullable=False
    )
    submitted_by: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False
    )
    metric_version: Mapped[str] = mapped_column(
        String(20), ForeignKey("metric_sets.version"), nullable=False
    )
    version_number: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
    core_scores: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    sector_scores: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    computed_score: Mapped[float] = mapped_column(Float, nullable=False)
    narrative_strengths: Mapped[str | None] = mapped_column(Text, nullable=True)
    narrative_weaknesses: Mapped[str | None] = mapped_column(Text, nullable=True)
    state: Mapped[ReviewState] = mapped_column(
        pg_enum(ReviewState, "review_state_enum"),
        nullable=False,
        default=ReviewState.PUBLISHED,
        server_default=ReviewState.PUBLISHED.value,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    engagement: Mapped["Engagement"] = relationship(back_populates="reviews")
    submitter: Mapped["User"] = relationship(foreign_keys=[submitted_by])
    metric_set: Mapped["MetricSet"] = relationship(foreign_keys=[metric_version])
    tickets: Mapped[list["Ticket"]] = relationship(back_populates="review")


class Ticket(Base):
    __tablename__ = "tickets"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    review_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("reviews.id"), nullable=False
    )
    raised_by_org_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False
    )
    ngo_public_reply: Mapped[str | None] = mapped_column(Text, nullable=True)
    dispute_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    state: Mapped[TicketState] = mapped_column(
        pg_enum(TicketState, "ticket_state_enum"),
        nullable=False,
        default=TicketState.OPEN,
        server_default=TicketState.OPEN.value,
    )
    moderator_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    decision_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    review: Mapped["Review"] = relationship(back_populates="tickets")
    raised_by_organization: Mapped["Organization"] = relationship(
        foreign_keys=[raised_by_org_id]
    )
    moderator: Mapped["User | None"] = relationship(foreign_keys=[moderator_id])


class ScoreSnapshot(Base):
    __tablename__ = "score_snapshots"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    ngo_org_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("organizations.id"), nullable=False
    )
    trust_score: Mapped[float] = mapped_column(Float, nullable=False)
    performance_score: Mapped[float] = mapped_column(Float, nullable=False)
    confidence_level: Mapped[ConfidenceLevel] = mapped_column(
        pg_enum(ConfidenceLevel, "confidence_level_enum"), nullable=False
    )
    review_count: Mapped[int] = mapped_column(Integer, nullable=False)
    components: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    metric_version: Mapped[str] = mapped_column(
        String(20), ForeignKey("metric_sets.version"), nullable=False
    )
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    ngo_organization: Mapped["Organization"] = relationship(
        back_populates="score_snapshots"
    )
    metric_set: Mapped["MetricSet"] = relationship(foreign_keys=[metric_version])


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    target_type: Mapped[str] = mapped_column(String(100), nullable=False)
    target_id: Mapped[str] = mapped_column(String(100), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    prev_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    entry_hash: Mapped[str] = mapped_column(CHAR(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    actor: Mapped["User | None"] = relationship(foreign_keys=[actor_user_id])
