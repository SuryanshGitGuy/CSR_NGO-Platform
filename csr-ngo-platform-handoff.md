# Handoff: Verified CSR–NGO Trust Platform

*Written 12 December 2026 as a starting point for continuing this project with Claude. Everything here comes from earlier design discussions. Items marked **[DECIDED]** are settled, **[PROPOSED]** are suggestions not yet confirmed, and **[OPEN]** still need a decision. Items marked † are from background knowledge and must be verified against official sources before use.*

---

## 0. How to Use This File

When starting a new session, paste or attach this file and say which section you want to work on. Useful starting points:

- Draft the first-version metric framework (Section 8)
- Design the database schema and API (Section 6)
- Build the MVP in the order given in Section 11
- Write the certificate-extraction prompt and test cases (Section 7)
- Create the architecture diagram or the engagement-lifecycle diagram

Claude should treat [PROPOSED] items as discussable, ask before changing [DECIDED] ones, and flag anything marked † if it matters for a real decision.

## 1. One-Paragraph Summary

A two-sided platform where **companies (CSR teams) find and evaluate NGOs based on verified, evidence-backed track records** instead of Google searches and informal reference calls. NGOs register with legal documents, expertise and past work. Companies search by area and work type, engage NGOs through the platform, and report on projects using a standard metric set. Only companies that actually engaged an NGO can review it, with geotagged evidence behind the claims. Ratings are computed transparently, anomalies are flagged, and both sides have a right of reply. The idea is described in the model of PolicyBazaar or JustDial (bringing two parties together with comparison), but built on **verification and standardization** instead of open reviews.

## 2. The Problem

- Under Section 135 of the Companies Act, 2013, eligible companies must spend **2% of average net profit of the previous three years** on CSR. (Not 2% of revenue.) Total Indian CSR spend is stated as **₹42,000 Cr+**.
- Today CSR teams find NGOs through Google and word of mouth.
- Credibility is hard to check. The usual workaround is to ask the NGO for contacts at its previous client companies, then send those contacts feedback forms that get filled in manually, in inconsistent formats.
- There is no trusted, comparable, evidence-based record of an NGO's past work and no easy way to confirm that work lasted after the money was spent.
- Domain validation: the idea came from a senior CSR professional with 20+ years of experience, including All India CSR head roles, who describes exactly this pain. This is informal input so far; independent validation from at least one more CSR professional and one NGO is still needed. **[OPEN]**

## 3. Positioning and Differentiation

- **Existing players to differentiate from:** NGO Darpan (NITI Aayog), CSRBox, GiveIndia and others. The pitch must state what they don't do: **verified, evidence-backed, standardized track records with engagement-gated reviews.**
- **Why not a plain review site:** open reviews get gamed, NGO work isn't naturally comparable, and public complaints carry legal risk. The design answers these with verified engagement, standard metrics, structured scorecards, moderation and right of reply.
- **Hook for pitches:** "A company must spend ₹X crore on CSR. Today its manager picks an NGO through Google and word of mouth, with no way to verify past work. We give them a verified track record before they commit."

## 4. Users and Roles

| Role | What they do |
|---|---|
| **Company organization admin** | Registers the organization, manages users and roles, connects with NGOs |
| **Company users** (CSR manager, reviewer, viewer) | Search NGOs, send engagement requests, submit status updates and scorecards |
| **NGO admin** | Registers the NGO, uploads documents, manages profile and projects, responds to reviews |
| **NGO users** | Update project progress and evidence |
| **Platform admin / verifier** | Reviews organizations and documents, handles flagged items |
| **Moderator** | Handles flagged reviews and tickets |
| **Metrics committee** (later) | Approves metric changes with a change log |
| **Assessor / auditor** (future) | Submits third-party verification and impact assessment reports |

## 5. Features

### 5.1 Onboarding and verification **[DECIDED, with refinements PROPOSED]**

**NGOs**
- Register with expertise, focus areas, geography, past projects and evidence.
- Upload legal certificates, which companies can view. An AI step extracts expiry date, validity and other fields.
- Refinements: AI assists but does not verify alone; cross-check extracted fields against the profile; confidence score with a low-confidence admin queue; expiry tracking with reminders and automatic status downgrade; **tiered visibility** (companies see document type, number and validity status; full documents stay restricted because they can hold sensitive personal data).
- Live checks against government portals (CSR-1 on MCA, 12A and 80G on the income tax portal) may not be possible through official APIs. Start with extraction, consistency checks and admin review; treat live lookup as a later enhancement.

**Companies**
- **Sign up as a whole organization.** The organization admin manages users and NGO connections, so staff turnover is the company's responsibility.
- Refinements: verify the *first* admin through corporate email OTP, CIN match against public MCA records, a letterhead authorization letter and one-time manual approval; roles (admin, CSR manager, reviewer, viewer); reviews belong to the organization with a record of the submitting user; extra confirmation to change the org admin; optional maker-checker approval before a review is published.
- Avoid collecting individual employees' ID cards (privacy and data-protection burden).

### 5.2 Search and matching **[DECIDED]**

- Company states the area (state or district), type of work and scale; sees ranked NGOs for that need.
- Filters: Schedule VII category, geography, budget range, project size band, verification status, trust level, availability.
- Ranking separates **Trust**, **Performance** and **Fit** (Section 8). Fit is computed per search.

### 5.3 Engagement lifecycle **[DECIDED flow, PROPOSED refinements]**

Flow: company sends a request or contacts the NGO using the contact details shown; project details go with the request; if the deal proceeds the platform links the two parties and other companies can see the NGO is currently working with that organization.

Proposed state machine:
`Requested → Under discussion → Confirmed (both sides) → Active → Completed → Final review`

- An engagement exists only when the company proposes and the NGO **accepts on the platform**. Only confirmed engagements can earn a verified review. This also handles deals concluded off-platform, since NGOs want the verified record.
- "Currently working with" visibility is **opt-in** (public / verified companies only / private) because budgets and locations can be commercially sensitive.

### 5.4 Periodic reporting and evidence **[DECIDED, refinements PROPOSED]**

- Companies submit periodic status forms (done / remaining). Visible to the NGO admin, **not public**.
- Geotagged photos are the proof. No random photos.
- Refinements:
  - Prefer **in-platform capture** (live location, timestamp, file hash at capture). Keep EXIF validation for uploaded files as a secondary check, since metadata can be edited or stripped by apps like WhatsApp.
  - Tie evidence to **milestones**.
  - NGOs also submit their own progress report each period; large discrepancies between the two are a signal for the admin.
  - Minimum evidence by project size (for crore-value projects, add utilization certificates or third-party reports).
  - Beneficiary privacy: consent, and blurring for photos of children or patients.

### 5.5 Reviews and ratings **[DECIDED, refinements PROPOSED]**

- Only the company that engaged the NGO, through its authorized person, can review.
- The **public rating** is generated from the company's feedback with strengths and weaknesses.
- Refinement: the number comes from **structured scorecards and a transparent formula**; AI summarizes text, flags text-vs-score inconsistencies and anomalies; an admin can override. This avoids "why trust an AI-generated rating?".
- Reviews are **versioned**, never silently edited or deleted.

### 5.6 Anomaly and fraud detection **[DECIDED, refinement PROPOSED]**

- AI flags repetitive or anomalous reviews.
- Refinement: **flag to a moderation queue, don't auto-revert.** One company's team may reuse a template innocently. Also watch reciprocal reviews, one company repeatedly rating the same NGO, and sudden score jumps.

### 5.7 NGO right of reply and tickets **[DECIDED]**

- NGOs can add updates or responses, especially once an issue is resolved, and can raise a ticket on a review.
- Replies and resolution updates sit **beside** the original review, not in place of it.
- Ticket states: open → under review → resolved / rejected, with logged admin decisions. The score can be recalculated, with a visible timeline.

### 5.8 Governance and monitoring **[DECIDED]**

- A team monitors activity on the platform. In the product this means defined admin roles (verifier, moderator, metrics committee), role-based access, and audit logs on every admin action.
- Conflict-of-interest rule: moderators don't verify NGOs they're connected to.

## 6. Technical Plan

### 6.1 Architecture **[PROPOSED]**

- **Frontend:** web app (React or similar), responsive; in-platform evidence capture page (works on mobile browsers).
- **Backend:** REST API with role-based access control, background job queue for OCR and ML tasks.
- **Database:** relational (PostgreSQL or MySQL).
- **File storage:** object storage for documents and media, with hashes stored in the database.
- **Services:** authentication, verification workflow, engagement workflow, evidence pipeline, scoring, anomaly detection, notifications.

### 6.2 Suggested stack **[OPEN — pick based on comfort]**

- Frontend: React, Tailwind CSS, Recharts or Chart.js
- Backend: Python (FastAPI or Django) or Java Spring Boot
- Database: PostgreSQL or MySQL
- Security: JWT or session auth, RBAC, bcrypt, SHA-256 hashing, audit logs
- Data/ML: Python, pandas, scikit-learn
- Document and media: Tesseract or EasyOCR, OpenCV, Pillow and EXIF parsing, perceptual hashing
- Maps: Leaflet or Google Maps API
- DevOps: Git, Docker, CI via GitHub Actions
- Deployment: AWS, Render or Vercel

### 6.3 Core data model **[PROPOSED]**

- `Organization` (type: company or NGO; status; verification state)
- `User` (organization, role, status)
- `Document` (organization, type, file hash, extracted fields, expiry, confidence, review status)
- `NGOProfile` (focus areas, geography, expertise, contact info, visibility settings)
- `Engagement` (company, NGO, state, Schedule VII category, scale band, visibility)
- `Milestone` (engagement, description, due date, status)
- `Evidence` (milestone, file hash, capture method, location, timestamp, verification result)
- `StatusReport` (engagement, author side, period, structured fields)
- `Review` (engagement, submitting user, metric version, scorecard values, text, version number, state)
- `Ticket` (review, raised by, state, decision, notes)
- `ScoreSnapshot` (NGO, trust, performance, confidence, components, metric version, computed at)
- `MetricSet` (version, core metrics, sector modules, effective date, change log)
- `AuditLog` (actor, action, target, timestamp)

### 6.4 Security and integrity **[PROPOSED]**

- Evidence and documents hashed at upload or capture, with an append-only audit trail (a hash chain is enough; blockchain isn't needed).
- Strict access control so companies see only what they're entitled to.
- Beneficiary data minimization and consent. Check current requirements under India's DPDP Act.
- Terms of use state that the platform records and verifies information but doesn't guarantee an NGO's performance.

## 7. AI and ML Components

| Task | Technique | How it works |
|---|---|---|
| Read NGO certificates | OCR + rule-based extractor or LLM with structured JSON output | OCR yields text; patterns or a prompt extract registration number, validity dates, issuing authority |
| Summarize review text | LLM via prompting | Instructions + scorecard + text + output format; no training |
| Flag suspicious reviews | Classical ML and statistics (embedding similarity, outlier detection such as Isolation Forest, pattern rules) | Compares reviews with each other; no labelled "fake" data required |
| Detect reused or duplicate photos | Perceptual hashing + EXIF checks | Image-fingerprint similarity; no ML needed |
| Trust score and ranking | Transparent weighted formula | **Deliberately not AI**, for explainability |

**Guardrails:** AI suggests and a human decides; validate LLM output (dates valid, fields present, numbers match the scorecard, no invented facts); check data terms if using an external API, or use local open-source models; with no real reviews yet, test on a synthetic dataset (normal reviews plus planted duplicates and collusion patterns) and report that honestly.

## 8. Standard Metrics and Trust Score **[DECIDED concept, framework still to draft]**

**Core idea:** replace manual feedback forms in varying formats with **one standard metric set and procedure after every project**. A new company reads the latest data to judge fit. Metrics evolve as demands shift.

- **Two layers:**
  - *Core metrics (every project):* timeliness, budget adherence, fund-utilization transparency, reporting quality, communication, compliance documents, completion status.
  - *Sector modules (by Schedule VII category):* outcome metrics, for example water (households served, still working at 6 and 12 months), education (enrolment, attendance, learning outcomes). Consider borrowing from logframes, SDG indicators and IRIS+.
- **Versioning:** each review records the metric version it was collected under; old reviews are never silently recomputed.
- **Three separate measures:**
  - *Trust:* verification status, compliance, documentation, history
  - *Performance:* ratings and outcomes from completed projects
  - *Fit:* match to a specific company's project (sector, geography, scale, budget), computed per search
- **Fairness:** show a **confidence level** (verified projects and evidence behind the score), compare within category and size band, treat small samples cautiously (for example shrink toward a category average). A small rural NGO with two well-documented projects should read as "limited data, strong results".
- **Gaming and fatigue:** tie metrics to evidence, cross-check company and NGO reports, follow up at 6 and 12 months, and keep the standard form to roughly 10–15 minutes.
- **Admin override** on any score that looks wrong, with a logged reason.
- **Next artifact:** a first-draft metric framework (core + water + education) to be reviewed by a CSR domain expert. **[OPEN]**

## 9. Legal and Regulatory Context

*Compiled from official and professional sources plus background knowledge; the csr.gov.in legislation page itself could not be read. Verify † items.*

- Framework: Section 135 and Schedule VII of the Companies Act, 2013, plus the Companies (CSR Policy) Rules (2014, amended 2021 effective 22 Jan 2021).
- Applicability: net worth ₹500 Cr+, or turnover ₹1,000 Cr+, or net profit ₹5 Cr+†.
- CSR Committee formulates the policy, recommends spend and monitors; the Board approves the policy and ensures activities are carried out.
- Schedule VII lists eligible activities (amended over time). Only projects in India count.
- Unspent amounts: transfer to a Schedule VII fund within six months of year end (non-ongoing projects), or to an unspent CSR account to be spent within three financial years (ongoing projects). Penalties apply (verify amounts).
- Implementing agencies (Rule 4): Section 8 companies, registered public trusts or societies. †Need 12A and 80G and registration via **Form CSR-1** (since 1 Apr 2021).
- †Form CSR-2: annual reporting of CSR projects to MCA.
- †Impact assessment required for companies with average CSR obligation ≥ ₹10 Cr, for projects ≥ ₹1 Cr running at least a year.
- †Admin overheads capped at 5%; ongoing projects can run up to three years excluding the start year.

**Platform hooks:** validate implementing-agency status (CSR-1, 12A, 80G), match NGOs to Schedule VII categories, seed profiles from public CSR disclosures, and offer an impact-assessment upload and verification module.

## 10. Risks and Open Challenges

1. **Cold start:** an empty two-sided marketplace has no value. Seed NGO profiles from public CSR disclosures; get a pilot company and NGO early.
2. **Why would companies review?** Mitigation: short structured scorecards at project closure, standard forms that replace manual reference calls, and making verified reviews useful for their own CSR reporting.
3. **Positive bias** when only hiring companies review. Mitigation: structured criteria, NGO-side reports for cross-checking, outcome follow-ups.
4. **Legal exposure** from negative reviews: moderation, evidence requirements, right of reply, takedown process, clear terms.
5. **Gaming of standard metrics:** evidence-linked metrics, cross-checks, periodic weight review.
6. **Scope creep:** the feature list is large. See the build order below.
7. **Single-source validation:** gather at least one more CSR professional and one NGO perspective.
8. **Sustainability of the monitoring team** and the business model (who pays: companies, NGOs, subscriptions, or grants?). **[OPEN]**

## 11. Suggested Build Order (solo-realistic) **[PROPOSED]**

**Phase 1: Foundation**
- Auth, organization registration, role-based access
- NGO profile and document upload
- Admin verification queue with audit log

**Phase 2: Core marketplace**
- NGO search with filters and ranking (trust and fit basics)
- Engagement requests and the confirmation flow
- Basic NGO and company dashboards

**Phase 3: Evidence and reporting**
- Milestones and status reports (company and NGO sides)
- In-platform evidence capture with hashing and EXIF checks
- Duplicate-media detection

**Phase 4: Reviews and trust**
- Structured scorecards, versioned reviews, right of reply and tickets
- Transparent trust/performance scoring with confidence levels
- Metric framework v1 (core + two sector modules)

**Phase 5: Intelligence**
- OCR and LLM document extraction with confidence-based review queue
- Review summarization
- Anomaly detection on synthetic data, with moderation queue

**Phase 6: Pilot and hardening**
- Pilot with one real company and one NGO
- Security review, privacy review, terms of use
- Feedback loop for metric changes

**Smallest demo-able MVP:** registration and verification → company search → engagement confirmation → one milestone with captured evidence → scorecard review → rating update → NGO reply via ticket.

## 12. Future Scope

- Company dashboards: spend against the 2% obligation, CSR-2 and board reporting support, impact-assessment tracking, cross-project comparison
- NGO compliance reminders and a shared document vault
- Beneficiary feedback channel (form, voice or SMS in local languages)
- Assessor/auditor role and workflow
- Aggregated anonymized insights for government and research; alignment with MCA formats
- Extension to foundations and individual donors

## 13. Open Decisions Checklist

- [ ] Final name, positioning and whether this is a product, a service or an open platform
- [ ] Backend language and framework
- [ ] Hosting and budget
- [ ] Which two sector modules to build first (suggested: water and education)
- [ ] Who validates the first metric framework
- [ ] First pilot company and NGO
- [ ] Business model
- [ ] Which AI approach for extraction: external API versus local open-source models (privacy and cost trade-off)
- [ ] Data protection and legal review before any real user data

## 14. Assumptions to Re-Verify Before Relying on Them

- All † items in Sections 9 and 5.1
- Whether official government APIs exist for registration checks
- Current DPDP Act obligations and timelines
- Current Schedule VII and CSR rules (they change)
