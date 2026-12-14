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

export interface NGOProfile {
  id: string;
  organization_id: string;
  summary: string | null;
  sectors: string[];
  schedule_vii_clauses: string[];
  states_districts: Array<{ state: string; district: string }>;
  min_budget_inr: number;
  max_budget_inr: number;
  active_engagement_visibility: string;
}

export interface ScoreSnapshot {
  id: string;
  ngo_org_id: string;
  trust_score: number;
  performance_score: number;
  confidence_level: ConfidenceLevel;
  review_count: number;
  components: Record<string, unknown>;
  metric_version: string;
  computed_at: string;
}

export interface NGOListItem {
  organization: Organization;
  profile: NGOProfile | null;
  latest_score: ScoreSnapshot | null;
  approved_document_count: number;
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
}

export interface MilestoneItem {
  id: string;
  engagement_id: string;
  title: string;
  description: string | null;
  due_date: string;
  status: "PENDING" | "SUBMITTED" | "APPROVED" | "FLAGGED";
  evidence_items: EvidenceItem[];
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
  status: string;
  visibility: string;
  confirmed_by_company_at: string | null;
  confirmed_by_ngo_at: string | null;
  created_at: string;
  milestones: MilestoneItem[];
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
