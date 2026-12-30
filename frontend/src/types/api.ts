export type OrgType = "COMPANY" | "NGO" | "PLATFORM";
export type VerificationStatus = "PENDING" | "VERIFIED" | "REJECTED" | "SUSPENDED";
export type UserRole =
  | "COMPANY_ADMIN"
  | "CSR_MANAGER"
  | "REVIEWER"
  | "VIEWER"
  | "NGO_ADMIN"
  | "NGO_USER"
  | "PLATFORM_VERIFIER"
  | "MODERATOR";

export type ConfidenceLevel = "LOW" | "MEDIUM" | "HIGH";
export type SectorType = "WATER" | "EDUCATION";
export type VisibilityLevel = "PUBLIC" | "VERIFIED_COMPANIES" | "PRIVATE";
export type DocumentType =
  | "CSR_1"
  | "REG_12A"
  | "REG_80G"
  | "AUTH_LETTER"
  | "UTILIZATION_CERT";
export type DocumentReviewStatus = "PENDING" | "APPROVED" | "REJECTED" | "EXPIRED";
export type EngagementStatus =
  | "REQUESTED"
  | "UNDER_DISCUSSION"
  | "CONFIRMED"
  | "ACTIVE"
  | "COMPLETED"
  | "FINAL_REVIEW";
export type MilestoneStatus = "PENDING" | "SUBMITTED" | "APPROVED" | "FLAGGED";
export type TicketState = "OPEN" | "UNDER_REVIEW" | "RESOLVED" | "REJECTED";

export interface Organization {
  id: string;
  name: string;
  org_type: OrgType;
  registration_cin_or_darpan: string;
  verification_status: VerificationStatus;
  created_at: string;
}

export interface User {
  id: string;
  organization_id: string;
  full_name: string;
  email: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: User;
  organization: Organization;
}

export interface NGOProfileInput {
  summary?: string;
  sectors: SectorType[];
  schedule_vii_clauses: string[];
  states_districts: Array<{ state: string; district: string }>;
  min_budget_inr: number;
  max_budget_inr: number;
  active_engagement_visibility: VisibilityLevel;
}

export interface RegisterOrgPayload {
  organization_name: string;
  org_type: "COMPANY" | "NGO";
  registration_cin_or_darpan: string;
  full_name: string;
  email: string;
  password: string;
  ngo_profile?: NGOProfileInput;
}

export interface NGOProfile {
  id: string;
  organization_id: string;
  summary: string | null;
  sectors: string[];
  schedule_vii_clauses: string[];
  states_districts: Array<{ state: string; district: string }>;
  min_budget_inr: number;
  max_budget_inr: number;
  active_engagement_visibility: VisibilityLevel;
}

export interface ScoreSnapshot {
  id: string;
  ngo_org_id: string;
  trust_score: number;
  performance_score: number;
  confidence_level: ConfidenceLevel;
  review_count: number;
  components: {
    trust?: {
      docs_verified?: number;
      active_validity?: number;
      verified_engagements?: number;
      clean_moderation_record?: number;
    };
    performance?: {
      raw_review_scores?: number[];
      sector_prior?: number;
      smoothing_k?: number;
    };
  };
  metric_version: string;
  computed_at: string;
}

export interface DocumentSummary {
  id: string;
  organization_id: string;
  doc_type: DocumentType;
  doc_number: string;
  valid_until: string | null;
  review_status: DocumentReviewStatus;
  created_at: string;
}

export interface ExtractedDocumentFields {
  doc_type: string;
  doc_number: string | null;
  entity_name: string | null;
  pan_or_darpan: string | null;
  issued_date: string | null;
  valid_until: string | null;
  issuing_authority: string | null;
  mismatches: string[];
  notes: string | null;
  confidence: number;
  source?: "gemini" | "mock_fallback" | "unsupported" | string;
}

export interface DocumentDetail extends DocumentSummary {
  file_path: string;
  file_sha256: string;
  extracted_fields?: ExtractedDocumentFields | null;
  extraction_confidence?: number | null;
  reviewed_by: string | null;
}

export interface DocumentReviewResult {
  document: DocumentDetail;
  organization_verification_status: VerificationStatus;
  latest_score: ScoreSnapshot | null;
}

export interface ReviewItem {
  id: string;
  engagement_id: string;
  submitted_by: string;
  metric_version: string;
  version_number: number;
  core_scores: Record<string, number>;
  sector_scores: Record<string, number>;
  computed_score: number;
  narrative_strengths: string | null;
  narrative_weaknesses: string | null;
  state: "PUBLISHED" | "UNDER_TICKET_REVIEW" | "SUPERSEDED";
  created_at: string;
}

export interface ReviewCreatePayload {
  metric_version: string;
  core_scores: Record<string, number>;
  sector_scores: Record<string, number>;
  narrative_strengths?: string;
  narrative_weaknesses?: string;
}

export interface ReviewSubmitResult {
  review: ReviewItem;
  latest_score: ScoreSnapshot;
}

export interface NGOListItem {
  organization: Organization;
  profile: NGOProfile | null;
  latest_score: ScoreSnapshot | null;
  approved_document_count: number;
}

export interface NGODetail {
  organization: Organization;
  profile: NGOProfile | null;
  latest_score: ScoreSnapshot | null;
  documents: DocumentSummary[];
  reviews: ReviewItem[];
}

export interface NGOSearchParams {
  sector?: SectorType | "";
  state?: string;
  district?: string;
  min_budget?: number;
  max_budget?: number;
  verified_only?: boolean;
}

export interface NGOSearchItem {
  organization: Organization;
  profile: NGOProfile | null;
  fit_score: number;
  fit_breakdown: {
    sector_match: number;
    geography_match: number;
    budget_match: number;
  };
  trust_score: number;
  performance_score: number;
  confidence_level: ConfidenceLevel;
  review_count: number;
  active_engagement_count: number | null;
  active_engagement_visibility: VisibilityLevel;
  approved_document_count: number;
}

export interface DuplicateMatch {
  matched_evidence_id: string;
  milestone_id: string;
  engagement_id: string;
  engagement_title: string;
  ngo_name: string;
  same_engagement: boolean;
  match_type: "EXACT_SHA256" | "EXACT_DHASH" | "NEAR_DHASH" | string;
  hamming_distance: number;
  captured_at: string;
}

export interface DuplicateCheckResult {
  evidence_id: string;
  is_flagged: boolean;
  match_count: number;
  matches: DuplicateMatch[];
}

export interface EvidenceItem {
  id: string;
  milestone_id: string;
  uploaded_by: string;
  file_path: string;
  file_sha256: string;
  perceptual_hash: string | null;
  capture_method: "IN_APP_CAMERA" | "UPLOAD_WITH_EXIF";
  latitude: number | null;
  longitude: number | null;
  captured_at: string;
  beneficiary_consent_confirmed: boolean;
  verification_status: "PENDING" | "VERIFIED" | "FLAGGED";
  duplicate_check?: DuplicateCheckResult | null;
}

export interface MilestoneCreatePayload {
  title: string;
  description?: string;
  due_date: string;
}

export interface MilestoneItem {
  id: string;
  engagement_id: string;
  title: string;
  description: string | null;
  due_date: string;
  status: MilestoneStatus;
  evidence_items: EvidenceItem[];
}

export interface EngagementCreatePayload {
  ngo_org_id: string;
  title: string;
  sector: SectorType;
  state: string;
  district: string;
  budget_inr: number;
  visibility: VisibilityLevel;
  milestones: MilestoneCreatePayload[];
}

export interface EngagementItem {
  id: string;
  company_org_id: string;
  ngo_org_id: string;
  company_name: string;
  ngo_name: string;
  title: string;
  sector: SectorType;
  state: string;
  district: string;
  budget_inr: number;
  status: EngagementStatus;
  visibility: VisibilityLevel;
  confirmed_by_company_at: string | null;
  confirmed_by_ngo_at: string | null;
  created_at: string;
  milestones: MilestoneItem[];
}

export interface StatusReportItem {
  id: string;
  engagement_id: string;
  author_side: "COMPANY" | "NGO";
  author_user_id: string;
  period_label: string;
  completion_pct: number;
  structured_data: {
    done: string;
    remaining: string;
    blockers: string;
    spend_inr: number;
  };
  created_at: string;
}

export interface StatusReportCreatePayload {
  period_label: string;
  completion_pct: number;
  structured_data: {
    done: string;
    remaining: string;
    blockers: string;
    spend_inr: number;
  };
}

export interface TicketItem {
  id: string;
  review_id: string;
  raised_by_org_id: string;
  ngo_public_reply: string | null;
  dispute_reason: string | null;
  state: TicketState;
  moderator_id: string | null;
  decision_notes: string | null;
  updated_at: string;
}

export interface TicketCreatePayload {
  review_id: string;
  ngo_public_reply?: string;
  dispute_reason?: string;
}

export interface TicketModeratePayload {
  state: TicketState;
  decision_notes: string;
  recalculate_score?: boolean;
}

export interface MetricSet {
  version: string;
  core_metrics: Record<
    string,
    {
      label: string;
      weight: number;
      scale: [number, number];
      anchor_1?: string;
      anchor_5?: string;
    }
  >;
  sector_modules: Record<
    string,
    Record<
      string,
      {
        label: string;
        weight: number;
        scale: [number, number];
        description?: string;
      }
    >
  >;
  effective_date: string;
  change_log: string | null;
}

export interface AuditLogEntry {
  id: number;
  actor_user_id: string | null;
  action: string;
  target_type: string;
  target_id: string;
  payload: Record<string, unknown>;
  prev_hash: string;
  entry_hash: string;
  created_at: string;
}

export interface AuditChainVerify {
  valid: boolean;
  total_entries: number;
  latest_hash: string;
  broken_at_id: number | null;
  reason: string | null;
}
