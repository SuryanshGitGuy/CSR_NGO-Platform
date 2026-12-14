"""Initial CSRseVikaas 13-entity schema

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-14 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

org_type_enum = postgresql.ENUM("COMPANY", "NGO", "PLATFORM", name="org_type_enum", create_type=False)
verification_status_enum = postgresql.ENUM(
    "PENDING", "VERIFIED", "REJECTED", "SUSPENDED", name="verification_status_enum", create_type=False
)
user_role_enum = postgresql.ENUM(
    "COMPANY_ADMIN",
    "CSR_MANAGER",
    "REVIEWER",
    "VIEWER",
    "NGO_ADMIN",
    "NGO_USER",
    "PLATFORM_VERIFIER",
    "MODERATOR",
    name="user_role_enum",
    create_type=False,
)
visibility_level_enum = postgresql.ENUM(
    "PUBLIC", "VERIFIED_COMPANIES", "PRIVATE", name="visibility_level_enum", create_type=False
)
doc_type_enum = postgresql.ENUM(
    "CSR_1", "REG_12A", "REG_80G", "AUTH_LETTER", "UTILIZATION_CERT", name="doc_type_enum", create_type=False
)
document_review_status_enum = postgresql.ENUM(
    "PENDING", "APPROVED", "REJECTED", "EXPIRED", name="document_review_status_enum", create_type=False
)
sector_type_enum = postgresql.ENUM("WATER", "EDUCATION", name="sector_type_enum", create_type=False)
engagement_status_enum = postgresql.ENUM(
    "REQUESTED",
    "UNDER_DISCUSSION",
    "CONFIRMED",
    "ACTIVE",
    "COMPLETED",
    "FINAL_REVIEW",
    name="engagement_status_enum",
    create_type=False,
)
milestone_status_enum = postgresql.ENUM(
    "PENDING", "SUBMITTED", "APPROVED", "FLAGGED", name="milestone_status_enum", create_type=False
)
capture_method_enum = postgresql.ENUM(
    "IN_APP_CAMERA", "UPLOAD_WITH_EXIF", name="capture_method_enum", create_type=False
)
evidence_verification_status_enum = postgresql.ENUM(
    "PENDING", "VERIFIED", "FLAGGED", name="evidence_verification_status_enum", create_type=False
)
author_side_enum = postgresql.ENUM("COMPANY", "NGO", name="author_side_enum", create_type=False)
review_state_enum = postgresql.ENUM(
    "PUBLISHED", "UNDER_TICKET_REVIEW", "SUPERSEDED", name="review_state_enum", create_type=False
)
ticket_state_enum = postgresql.ENUM(
    "OPEN", "UNDER_REVIEW", "RESOLVED", "REJECTED", name="ticket_state_enum", create_type=False
)
confidence_level_enum = postgresql.ENUM("LOW", "MEDIUM", "HIGH", name="confidence_level_enum", create_type=False)

ALL_ENUMS = [
    org_type_enum,
    verification_status_enum,
    user_role_enum,
    visibility_level_enum,
    doc_type_enum,
    document_review_status_enum,
    sector_type_enum,
    engagement_status_enum,
    milestone_status_enum,
    capture_method_enum,
    evidence_verification_status_enum,
    author_side_enum,
    review_state_enum,
    ticket_state_enum,
    confidence_level_enum,
]


def upgrade() -> None:
    bind = op.get_bind()
    for enum_type in ALL_ENUMS:
        enum_type.create(bind, checkfirst=True)

    # 1. organizations
    op.create_table(
        "organizations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("org_type", org_type_enum, nullable=False),
        sa.Column("registration_cin_or_darpan", sa.String(length=100), nullable=False, unique=True),
        sa.Column(
            "verification_status",
            verification_status_enum,
            nullable=False,
            server_default="PENDING",
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )

    # 2. users
    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("full_name", sa.String(length=255), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", user_role_enum, nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )

    # 3. ngo_profiles
    op.create_table(
        "ngo_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "organization_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id"),
            nullable=False,
            unique=True,
        ),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("sectors", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("schedule_vii_clauses", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("states_districts", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("min_budget_inr", sa.BigInteger(), nullable=False),
        sa.Column("max_budget_inr", sa.BigInteger(), nullable=False),
        sa.Column(
            "active_engagement_visibility",
            visibility_level_enum,
            nullable=False,
            server_default="VERIFIED_COMPANIES",
        ),
    )

    # 4. documents
    op.create_table(
        "documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("organization_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("doc_type", doc_type_enum, nullable=False),
        sa.Column("doc_number", sa.String(length=100), nullable=False),
        sa.Column("file_path", sa.String(length=512), nullable=False),
        sa.Column("file_sha256", sa.CHAR(length=64), nullable=False),
        sa.Column("valid_until", sa.Date(), nullable=True),
        sa.Column("extracted_fields", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("extraction_confidence", sa.Float(), nullable=True),
        sa.Column(
            "review_status",
            document_review_status_enum,
            nullable=False,
            server_default="PENDING",
        ),
        sa.Column("reviewed_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )

    # 5. engagements
    op.create_table(
        "engagements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("company_org_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("ngo_org_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("sector", sector_type_enum, nullable=False),
        sa.Column("state", sa.String(length=100), nullable=False),
        sa.Column("district", sa.String(length=100), nullable=False),
        sa.Column("budget_inr", sa.BigInteger(), nullable=False),
        sa.Column(
            "status",
            engagement_status_enum,
            nullable=False,
            server_default="REQUESTED",
        ),
        sa.Column(
            "visibility",
            visibility_level_enum,
            nullable=False,
            server_default="VERIFIED_COMPANIES",
        ),
        sa.Column("confirmed_by_company_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("confirmed_by_ngo_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )

    # 6. milestones
    op.create_table(
        "milestones",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("engagement_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("engagements.id"), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column(
            "status",
            milestone_status_enum,
            nullable=False,
            server_default="PENDING",
        ),
    )

    # 7. evidence
    op.create_table(
        "evidence",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("milestone_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("milestones.id"), nullable=False),
        sa.Column("uploaded_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("file_path", sa.String(length=512), nullable=False),
        sa.Column("file_sha256", sa.CHAR(length=64), nullable=False),
        sa.Column("perceptual_hash", sa.String(length=64), nullable=True),
        sa.Column("capture_method", capture_method_enum, nullable=False),
        sa.Column("latitude", sa.Double(), nullable=True),
        sa.Column("longitude", sa.Double(), nullable=True),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("exif_metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("beneficiary_consent_confirmed", sa.Boolean(), nullable=False),
        sa.Column(
            "verification_status",
            evidence_verification_status_enum,
            nullable=False,
            server_default="PENDING",
        ),
    )

    # 8. status_reports
    op.create_table(
        "status_reports",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("engagement_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("engagements.id"), nullable=False),
        sa.Column("author_side", author_side_enum, nullable=False),
        sa.Column("author_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("period_label", sa.String(length=50), nullable=False),
        sa.Column("completion_pct", sa.Integer(), nullable=False),
        sa.Column("structured_data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )

    # 9. metric_sets
    op.create_table(
        "metric_sets",
        sa.Column("version", sa.String(length=20), primary_key=True, nullable=False),
        sa.Column("core_metrics", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("sector_modules", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column("change_log", sa.Text(), nullable=True),
    )

    # 10. reviews
    op.create_table(
        "reviews",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("engagement_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("engagements.id"), nullable=False),
        sa.Column("submitted_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("metric_version", sa.String(length=20), sa.ForeignKey("metric_sets.version"), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("core_scores", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("sector_scores", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("computed_score", sa.Float(), nullable=False),
        sa.Column("narrative_strengths", sa.Text(), nullable=True),
        sa.Column("narrative_weaknesses", sa.Text(), nullable=True),
        sa.Column(
            "state",
            review_state_enum,
            nullable=False,
            server_default="PUBLISHED",
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )

    # 11. tickets
    op.create_table(
        "tickets",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("review_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("reviews.id"), nullable=False),
        sa.Column("raised_by_org_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("ngo_public_reply", sa.Text(), nullable=True),
        sa.Column("dispute_reason", sa.Text(), nullable=True),
        sa.Column(
            "state",
            ticket_state_enum,
            nullable=False,
            server_default="OPEN",
        ),
        sa.Column("moderator_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("decision_notes", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )

    # 12. score_snapshots
    op.create_table(
        "score_snapshots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("ngo_org_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("trust_score", sa.Float(), nullable=False),
        sa.Column("performance_score", sa.Float(), nullable=False),
        sa.Column("confidence_level", confidence_level_enum, nullable=False),
        sa.Column("review_count", sa.Integer(), nullable=False),
        sa.Column("components", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("metric_version", sa.String(length=20), sa.ForeignKey("metric_sets.version"), nullable=False),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )

    # 13. audit_logs
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True, nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("target_type", sa.String(length=100), nullable=False),
        sa.Column("target_id", sa.String(length=100), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("prev_hash", sa.CHAR(length=64), nullable=False),
        sa.Column("entry_hash", sa.CHAR(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )

    # Helpful indexes for foreign keys and lookups
    op.create_index("ix_users_organization_id", "users", ["organization_id"])
    op.create_index("ix_documents_organization_id", "documents", ["organization_id"])
    op.create_index("ix_engagements_company_org_id", "engagements", ["company_org_id"])
    op.create_index("ix_engagements_ngo_org_id", "engagements", ["ngo_org_id"])
    op.create_index("ix_milestones_engagement_id", "milestones", ["engagement_id"])
    op.create_index("ix_evidence_milestone_id", "evidence", ["milestone_id"])
    op.create_index("ix_reviews_engagement_id", "reviews", ["engagement_id"])
    op.create_index("ix_score_snapshots_ngo_org_id", "score_snapshots", ["ngo_org_id"])
    op.create_index("ix_audit_logs_target", "audit_logs", ["target_type", "target_id"])


def downgrade() -> None:
    op.drop_index("ix_audit_logs_target", table_name="audit_logs")
    op.drop_index("ix_score_snapshots_ngo_org_id", table_name="score_snapshots")
    op.drop_index("ix_reviews_engagement_id", table_name="reviews")
    op.drop_index("ix_evidence_milestone_id", table_name="evidence")
    op.drop_index("ix_milestones_engagement_id", table_name="milestones")
    op.drop_index("ix_engagements_ngo_org_id", table_name="engagements")
    op.drop_index("ix_engagements_company_org_id", table_name="engagements")
    op.drop_index("ix_documents_organization_id", table_name="documents")
    op.drop_index("ix_users_organization_id", table_name="users")

    op.drop_table("audit_logs")
    op.drop_table("score_snapshots")
    op.drop_table("tickets")
    op.drop_table("reviews")
    op.drop_table("metric_sets")
    op.drop_table("status_reports")
    op.drop_table("evidence")
    op.drop_table("milestones")
    op.drop_table("engagements")
    op.drop_table("documents")
    op.drop_table("ngo_profiles")
    op.drop_table("users")
    op.drop_table("organizations")

    bind = op.get_bind()
    for enum_type in reversed(ALL_ENUMS):
        enum_type.drop(bind, checkfirst=True)
