import enum


class OrgType(str, enum.Enum):
    COMPANY = "COMPANY"
    NGO = "NGO"
    PLATFORM = "PLATFORM"


class VerificationStatus(str, enum.Enum):
    PENDING = "PENDING"
    VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"
    SUSPENDED = "SUSPENDED"


class UserRole(str, enum.Enum):
    COMPANY_ADMIN = "COMPANY_ADMIN"
    CSR_MANAGER = "CSR_MANAGER"
    REVIEWER = "REVIEWER"
    VIEWER = "VIEWER"
    NGO_ADMIN = "NGO_ADMIN"
    NGO_USER = "NGO_USER"
    PLATFORM_VERIFIER = "PLATFORM_VERIFIER"
    MODERATOR = "MODERATOR"


class VisibilityLevel(str, enum.Enum):
    PUBLIC = "PUBLIC"
    VERIFIED_COMPANIES = "VERIFIED_COMPANIES"
    PRIVATE = "PRIVATE"


class DocumentType(str, enum.Enum):
    CSR_1 = "CSR_1"
    REG_12A = "REG_12A"
    REG_80G = "REG_80G"
    AUTH_LETTER = "AUTH_LETTER"
    UTILIZATION_CERT = "UTILIZATION_CERT"


class DocumentReviewStatus(str, enum.Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    EXPIRED = "EXPIRED"


class SectorType(str, enum.Enum):
    WATER = "WATER"
    EDUCATION = "EDUCATION"


class EngagementStatus(str, enum.Enum):
    REQUESTED = "REQUESTED"
    UNDER_DISCUSSION = "UNDER_DISCUSSION"
    CONFIRMED = "CONFIRMED"
    ACTIVE = "ACTIVE"
    COMPLETED = "COMPLETED"
    FINAL_REVIEW = "FINAL_REVIEW"


class MilestoneStatus(str, enum.Enum):
    PENDING = "PENDING"
    SUBMITTED = "SUBMITTED"
    APPROVED = "APPROVED"
    FLAGGED = "FLAGGED"


class CaptureMethod(str, enum.Enum):
    IN_APP_CAMERA = "IN_APP_CAMERA"
    UPLOAD_WITH_EXIF = "UPLOAD_WITH_EXIF"


class EvidenceVerificationStatus(str, enum.Enum):
    PENDING = "PENDING"
    VERIFIED = "VERIFIED"
    FLAGGED = "FLAGGED"


class AuthorSide(str, enum.Enum):
    COMPANY = "COMPANY"
    NGO = "NGO"


class ReviewState(str, enum.Enum):
    PUBLISHED = "PUBLISHED"
    UNDER_TICKET_REVIEW = "UNDER_TICKET_REVIEW"
    SUPERSEDED = "SUPERSEDED"


class TicketState(str, enum.Enum):
    OPEN = "OPEN"
    UNDER_REVIEW = "UNDER_REVIEW"
    RESOLVED = "RESOLVED"
    REJECTED = "REJECTED"


class ConfidenceLevel(str, enum.Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
