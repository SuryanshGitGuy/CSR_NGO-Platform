## 1. Metric Framework v1 (`MetricSet` v1.0.0)

Every review records the exact `metric_version` (`1.0.0`) it was submitted under so historical ratings never silently shift when metrics evolve.

### A. Core Metrics (60% of Performance Score — All Projects)
Scored on a **1–5 scale** by the engaging company's authorized reviewer at project completion:

| Key | Metric | Weight | Anchor Definition (1 vs. 5) |
| :--- | :--- | :--- | :--- |
| `timeliness` | Schedule Adherence | 15% | 1 = Missed major milestones without notice; 5 = All milestones delivered on or before due date |
| `budget_adherence` | Budget Discipline | 15% | 1 = Unexplained cost overruns >20%; 5 = Delivered within approved budget with zero unapproved variance |
| `fund_transparency` | Fund-Utilization Transparency | 10% | 1 = Incomplete vouchers/UC delays; 5 = Itemized, reconciled utilization statements submitted on time |
| `evidence_quality` | Reporting & Geotagged Proof | 10% | 1 = Missing or inconsistent field proof; 5 = Complete milestone-linked geotagged evidence & reports |
| `communication` | Responsiveness & Escalation | 5% | 1 = Slow responses, reactive issue handling; 5 = Proactive updates, clear escalation of ground blockers |
| `compliance_hygiene` | Statutory & Safeguarding Compliance | 5% | 1 = Lapsed certificates or missing beneficiary consent; 5 = All certificates current; full consent & privacy adherence |

### B. Sector Modules (40% of Performance Score — Schedule VII Specific)

**Module 1: Water & Sanitation (`sector = WATER`)**
- `water_functionality_rate` (15%): % of installed/restored water points functional at handover and 6-month check (mapped to 1–5 band).
- `households_reached_ratio` (10%): Actual verified households served vs. committed target (1–5).
- `water_quality_testing` (10%): Lab/field water-quality test records logged per source (1–5).
- `community_om_handover` (5%): Local water committee formed and trained for ongoing maintenance (1–5).

**Module 2: Education (`sector = EDUCATION`)**
- `student_retention_attendance` (15%): Verified attendance/retention rate across the project cycle vs. baseline (1–5).
- `learning_outcome_delta` (15%): Pre- vs. post-assessment improvement on standardized literacy/numeracy rubrics (1–5).
- `infrastructure_utilization` (5%): Active classroom/digital-lab usage verified via geotagged check-ins (1–5).
- `teacher_community_engagement` (5%): Teacher training completion and parent/SMC participation logs (1–5).

### C. Deterministic Scoring Formulas (No Black-Box AI)

1. **Trust Score (0–100):**
   `Trust = DocsVerified (40) + ActiveValidity (20) + VerifiedEngagements (25, capped at 5 projects) + CleanModerationRecord (15)`
   *(Drops automatically if CSR-1, 12A, or 80G expires or an admin flags unresolved discrepancies.)*

2. **Performance Score (0–100) — Bayesian-smoothed:**
   - Convert weighted scorecard (1–5) to raw score: `R = ((WeightedAvg - 1) / 4) * 100`
   - Apply small-sample shrinkage toward sector prior (`P_prior = 70`, smoothing constant `k = 2`):
     `Performance = (n * R + k * P_prior) / (n + k)`
   - **Confidence Badge:** `LOW` (`n < 2` reviews), `MEDIUM` (`2 <= n <= 4`), `HIGH` (`n >= 5`).

3. **Fit Score (0–100%) — Computed per company search query:**
   `Fit = SectorMatch (40%) + StateDistrictMatch (35%) + BudgetBandMatch (25%)`

## 2. PostgreSQL Relational Schema (`CSRseVikaas`)

All 13 core entities structured for SQLAlchemy 2.0 + Alembic migrations:

### `organizations`
- `id`: UUID, Primary Key
- `name`: VARCHAR(255), NOT NULL
- `org_type`: ENUM(`COMPANY`, `NGO`, `PLATFORM`), NOT NULL
- `registration_cin_or_darpan`: VARCHAR(100), UNIQUE, NOT NULL
- `verification_status`: ENUM(`PENDING`, `VERIFIED`, `REJECTED`, `SUSPENDED`), DEFAULT `PENDING`
- `created_at`: TIMESTAMPTZ, DEFAULT `now()`

### `users`
- `id`: UUID, Primary Key
- `organization_id`: UUID, FK -> `organizations.id`, NOT NULL
- `full_name`: VARCHAR(255), NOT NULL
- `email`: VARCHAR(255), UNIQUE, NOT NULL
- `password_hash`: VARCHAR(255), NOT NULL
- `role`: ENUM(`COMPANY_ADMIN`, `CSR_MANAGER`, `REVIEWER`, `VIEWER`, `NGO_ADMIN`, `NGO_USER`, `PLATFORM_VERIFIER`, `MODERATOR`), NOT NULL
- `is_active`: BOOLEAN, DEFAULT `TRUE`
- `created_at`: TIMESTAMPTZ, DEFAULT `now()`

### `ngo_profiles`
- `id`: UUID, Primary Key
- `organization_id`: UUID, FK -> `organizations.id`, UNIQUE, NOT NULL
- `summary`: TEXT
- `sectors`: JSONB, NOT NULL (e.g., `["WATER", "EDUCATION"]`)
- `schedule_vii_clauses`: JSONB, NOT NULL (e.g., `["(i) Safe drinking water", "(ii) Promoting education"]`)
- `states_districts`: JSONB, NOT NULL (e.g., `[{"state": "Rajasthan", "district": "Jaipur"}]`)
- `min_budget_inr`: BIGINT, NOT NULL
- `max_budget_inr`: BIGINT, NOT NULL
- `active_engagement_visibility`: ENUM(`PUBLIC`, `VERIFIED_COMPANIES`, `PRIVATE`), DEFAULT `VERIFIED_COMPANIES`

### `documents`
- `id`: UUID, Primary Key
- `organization_id`: UUID, FK -> `organizations.id`, NOT NULL
- `doc_type`: ENUM(`CSR_1`, `REG_12A`, `REG_80G`, `AUTH_LETTER`, `UTILIZATION_CERT`), NOT NULL
- `doc_number`: VARCHAR(100), NOT NULL
- `file_path`: VARCHAR(512), NOT NULL (S3 key or local `/uploads` path)
- `file_sha256`: CHAR(64), NOT NULL
- `valid_until`: DATE, NULLABLE
- `extracted_fields`: JSONB, NULLABLE (Populated by multimodal LLM extractor in Build 2)
- `extraction_confidence`: FLOAT, NULLABLE
- `review_status`: ENUM(`PENDING`, `APPROVED`, `REJECTED`, `EXPIRED`), DEFAULT `PENDING`
- `reviewed_by`: UUID, FK -> `users.id`, NULLABLE
- `created_at`: TIMESTAMPTZ, DEFAULT `now()`

### `engagements`
- `id`: UUID, Primary Key
- `company_org_id`: UUID, FK -> `organizations.id`, NOT NULL
- `ngo_org_id`: UUID, FK -> `organizations.id`, NOT NULL
- `title`: VARCHAR(255), NOT NULL
- `sector`: ENUM(`WATER`, `EDUCATION`), NOT NULL
- `state`: VARCHAR(100), NOT NULL
- `district`: VARCHAR(100), NOT NULL
- `budget_inr`: BIGINT, NOT NULL
- `status`: ENUM(`REQUESTED`, `UNDER_DISCUSSION`, `CONFIRMED`, `ACTIVE`, `COMPLETED`, `FINAL_REVIEW`), DEFAULT `REQUESTED`
- `visibility`: ENUM(`PUBLIC`, `VERIFIED_COMPANIES`, `PRIVATE`), DEFAULT `VERIFIED_COMPANIES`
- `confirmed_by_company_at`: TIMESTAMPTZ, NULLABLE
- `confirmed_by_ngo_at`: TIMESTAMPTZ, NULLABLE
- `created_at`: TIMESTAMPTZ, DEFAULT `now()`

### `milestones`
- `id`: UUID, Primary Key
- `engagement_id`: UUID, FK -> `engagements.id`, NOT NULL
- `title`: VARCHAR(255), NOT NULL
- `description`: TEXT
- `due_date`: DATE, NOT NULL
- `status`: ENUM(`PENDING`, `SUBMITTED`, `APPROVED`, `FLAGGED`), DEFAULT `PENDING`

### `evidence`
- `id`: UUID, Primary Key
- `milestone_id`: UUID, FK -> `milestones.id`, NOT NULL
- `uploaded_by`: UUID, FK -> `users.id`, NOT NULL
- `file_path`: VARCHAR(512), NOT NULL
- `file_sha256`: CHAR(64), NOT NULL
- `perceptual_hash`: VARCHAR(64), NULLABLE
- `capture_method`: ENUM(`IN_APP_CAMERA`, `UPLOAD_WITH_EXIF`), NOT NULL
- `latitude`: DOUBLE PRECISION, NULLABLE
- `longitude`: DOUBLE PRECISION, NULLABLE
- `captured_at`: TIMESTAMPTZ, NOT NULL
- `exif_metadata`: JSONB, NULLABLE
- `beneficiary_consent_confirmed`: BOOLEAN, NOT NULL
- `verification_status`: ENUM(`PENDING`, `VERIFIED`, `FLAGGED`), DEFAULT `PENDING`

### `status_reports`
- `id`: UUID, Primary Key
- `engagement_id`: UUID, FK -> `engagements.id`, NOT NULL
- `author_side`: ENUM(`COMPANY`, `NGO`), NOT NULL
- `author_user_id`: UUID, FK -> `users.id`, NOT NULL
- `period_label`: VARCHAR(50), NOT NULL (e.g., `"Q1-2026"`)
- `completion_pct`: INT, NOT NULL
- `structured_data`: JSONB, NOT NULL (Keys: `done`, `remaining`, `blockers`, `spend_inr`)
- `created_at`: TIMESTAMPTZ, DEFAULT `now()`

### `metric_sets`
- `version`: VARCHAR(20), Primary Key (e.g., `"1.0.0"`)
- `core_metrics`: JSONB, NOT NULL
- `sector_modules`: JSONB, NOT NULL
- `effective_date`: DATE, NOT NULL
- `change_log`: TEXT

### `reviews`
- `id`: UUID, Primary Key
- `engagement_id`: UUID, FK -> `engagements.id`, NOT NULL
- `submitted_by`: UUID, FK -> `users.id`, NOT NULL
- `metric_version`: VARCHAR(20), FK -> `metric_sets.version`, NOT NULL
- `version_number`: INT, DEFAULT `1` (Append-only versioning; never overwrite)
- `core_scores`: JSONB, NOT NULL
- `sector_scores`: JSONB, NOT NULL
- `computed_score`: FLOAT, NOT NULL
- `narrative_strengths`: TEXT
- `narrative_weaknesses`: TEXT
- `state`: ENUM(`PUBLISHED`, `UNDER_TICKET_REVIEW`, `SUPERSEDED`), DEFAULT `PUBLISHED`
- `created_at`: TIMESTAMPTZ, DEFAULT `now()`

### `tickets`
- `id`: UUID, Primary Key
- `review_id`: UUID, FK -> `reviews.id`, NOT NULL
- `raised_by_org_id`: UUID, FK -> `organizations.id`, NOT NULL
- `ngo_public_reply`: TEXT
- `dispute_reason`: TEXT
- `state`: ENUM(`OPEN`, `UNDER_REVIEW`, `RESOLVED`, `REJECTED`), DEFAULT `OPEN`
- `moderator_id`: UUID, FK -> `users.id`, NULLABLE
- `decision_notes`: TEXT, NULLABLE
- `updated_at`: TIMESTAMPTZ, DEFAULT `now()`

### `score_snapshots`
- `id`: UUID, Primary Key
- `ngo_org_id`: UUID, FK -> `organizations.id`, NOT NULL
- `trust_score`: FLOAT, NOT NULL
- `performance_score`: FLOAT, NOT NULL
- `confidence_level`: ENUM(`LOW`, `MEDIUM`, `HIGH`), NOT NULL
- `review_count`: INT, NOT NULL
- `components`: JSONB, NOT NULL
- `metric_version`: VARCHAR(20), FK -> `metric_sets.version`, NOT NULL
- `computed_at`: TIMESTAMPTZ, DEFAULT `now()`

### `audit_logs`
- `id`: BIGSERIAL, Primary Key
- `actor_user_id`: UUID, FK -> `users.id`, NULLABLE
- `action`: VARCHAR(100), NOT NULL (e.g., `"DOC_APPROVED"`, `"ENGAGEMENT_CONFIRMED"`, `"TICKET_RESOLVED"`)
- `target_type`: VARCHAR(100), NOT NULL
- `target_id`: VARCHAR(100), NOT NULL
- `payload`: JSONB, NOT NULL
- `prev_hash`: CHAR(64), NOT NULL (SHA-256 hash of previous log entry; `"0"*64` for genesis row)
- `entry_hash`: CHAR(64), NOT NULL (SHA-256 of `prev_hash + action + target_type + target_id + payload + created_at`)
- `created_at`: TIMESTAMPTZ, DEFAULT `now()`