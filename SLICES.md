# FM Global Logistics — Lead Generation & Social Profiling Platform

Planning baseline: 2026-10-19. This document is the implementation roadmap; it is not evidence that an application, integration, or business policy already exists. Update the progress table only after the acceptance criteria and applicable checks for a slice have been verified.

## A. Project overview

Build a secure lead operations platform for callers, researchers, managers, administrators, and sales users. It should connect lead and company data, ownership, stage history, calls and follow-ups, social profile references and verification, research evidence, human qualification, and confirmed booking outcomes.

The intended business path is discovery → enrichment → profile matching → profile verification → AI analysis → human qualification → qualified/not relevant → sales handoff. Operational call dispositions (for example, interested or follow-up) are separate from lifecycle stages. Qualification is a human decision based on approved criteria and evidence; AI results and social matches cannot qualify a lead. A confirmed booking is a further, separately recorded outcome.

The first usable release must work without AI services. Deliver core data, operational workflows, manual research, governance, reports, and an end-to-end non-AI workflow first. Automated matching and AI analysis are the final implementation phase, after permissions, provenance, verification, audit, and evaluation foundations exist.

## B. Repository findings

### Confirmed facts

- The repository root is `/workspaces/Lead-Managment`; the current branch is `main`, tracking `origin/main`, at initial commit `3bfe409`.
- The only tracked/project file found is `README.md`, containing `# Lead-Managment`. No application source, package manifests, backend or frontend entry point, migrations, CI files, tests, Docker configuration, architecture documents, or contributor instructions were found in the inspected tree.
- A search for `AGENTS.md` in the parent tree found none. The repository has no established framework, database, authentication, API, UI system, reusable modules, integrations, deployment convention, or test command to preserve.
- No briefing image or PDF was present in the repository or provided alongside the pasted brief.
- The working tree was clean before this planning document was created.

### Assumptions and recommendations (not approved facts)

- The brief's suggested Django + Django REST Framework, PostgreSQL, React + TypeScript + Vite, REST API, and Docker direction is a candidate baseline only. Obtain architecture approval before selecting dependencies or scaffolding.
- Until the stack is approved and the first executable project slice establishes scripts, exact test/lint/build commands are unknown. Slices that establish them must document the canonical commands in the repository and later slices must cite those exact commands.
- The application is assumed to be a modular monolith unless requirements or repository discovery at implementation time justify a different design. Do not introduce distributed infrastructure by default.
- Reinspect the repository before every slice. This baseline may become stale if another contributor adds code or instructions.

## C. Requirements traceability

The brief asks to map “all 17 management decisions” but does not provide a separate numbered management-decision list. For traceability, this plan treats its 17 numbered functional areas (5.1–5.17) as those 17 areas. The explicit open decisions in section H remain approval items, not assumed answers.

| Brief requirement area | Coverage |
|---|---|
| 5.1 Lead capture, validation, normalization, imports, source and configurable fields | S06–S10, S26–S28 |
| 5.2 Deterministic duplicate checks, review, safe linking/merge, history | S09–S10, S21 |
| 5.3 Lifecycle stages, guarded transitions, history, human qualification boundary | S12, S16, S21, S32 |
| 5.4 Manual/admin assignment, notifications, owner and ownership history | S11, S15, S21 |
| 5.5 Call notes, outcomes, activity states, follow-ups, overdue and reminders | S13–S15 |
| 5.6 Manual profile references, association, verification, rejection, correction, review | S17–S18, S20, S30–S31 |
| 5.7 Business research, permitted sources, provenance, retention, no bulk raw social content | S19, S25, S27–S31 |
| 5.8 Human qualification, reasons, evidence, approvals, separate readiness states | S16, S20, S22–S23, S32 |
| 5.9 Complete lead detail and history | S20, S21, S30, S33 |
| 5.10 Search, filters, dashboards, reports, access consistency | S08, S23–S24 |
| 5.11 Booking outcomes and KPI definitions/cohorts | S22–S23 |
| 5.12 Roles, object permissions, server enforcement, sensitive actions | S04, S11, S16, S18, S24–S25, S29, S34 |
| 5.13 Audit coverage, actor/time/target/change details, sensitive-data limits | S21, S24–S25, S30, S34 |
| 5.14 Archive/deletion, retention, historical reporting | S25 |
| 5.15 AI summaries and matching, evidence, limits, no sensitive inferences or automatic decisions | S30–S33 |
| 5.16 AI history, provider/model/prompt versions, failures, retries, cost and evaluation | S30, S33–S34 |
| 5.17 Configurable fields and relational/lookup/JSON/custom-field trade-offs | S06, S26 |
| Non-AI first; incremental migrations; security, reliability, backup, diagnostics | S02–S05, S25, S27–S29, S34 |
| CSV/XLSX safety, size/type validation, import reporting and formula injection protection | S10, S24 |
| Testing across unit/API/permissions/DB/UI/E2E and AI quality | Every slice; S03, S29, S34 |

## D. Architecture and data model

### Proposed shape (subject to approval)

Use the approved existing application conventions once established. If the repository remains empty and the proposed stack is approved, prefer a modular monolith with a relational PostgreSQL database, documented REST API, React/TypeScript client, and deployment configuration appropriate to the chosen host. Keep authorization and validation in the server. Use private object storage only if approved import/export requirements need it. Keep AI behind an optional replaceable provider interface; the non-AI application must continue to work when no provider is configured or available. No microservices, message broker, vector database, or separate event platform is justified by the current brief.

### Candidate entities and relationships

Names are conceptual, not a mandate for one table per noun. Final schema follows the selected framework and approved policies.

- **User, Role, Team, RoleAssignment**: identity and access; use the approved identity source and avoid storing credentials unless required by that design.
- **Company**: normalized business identity (name, domain, website, industry, location); one company may relate to many leads. Domain uniqueness/merging rules require approval and must handle subsidiaries/shared domains.
- **Lead**: contact and business qualification facts; belongs to a company where known; includes normalized searchable identifiers and separate lifecycle, qualification, and completeness state. Business email and phone are optional unless an approved intake policy says otherwise.
- **LeadFieldDefinition / LeadFieldValue**: only if approved configuration exceeds a small stable set of relational columns. Prefer typed relational columns for stable/search-critical data, lookup tables for managed vocabularies, and a narrowly bounded JSON field only for low-risk extensions where validation/reporting are clear. Avoid an untyped custom-field builder by default.
- **LeadAssignment, LeadStageHistory**: append-only ownership and stage transitions with actor, timestamps, prior/current values, and reason; current owner/stage may be denormalized on Lead only as a transactionally maintained query aid.
- **Activity / FollowUp**: call or task facts, disposition, scheduled/done/cancelled state, due/completed/rescheduled timestamps, actor, and notes; distinguish call disposition from lifecycle stage.
- **SocialProfile, LeadProfileAssociation, VerificationReview**: platform, URL, association and review state, evidence/source, reviewer, timestamps, correction/rejection history. A link is not verification. Avoid collecting bulk social content.
- **ResearchSource / ResearchObservation**: approved source URL/type, retrieval and update timestamps, concise business-relevant fact/summary, evidence reference, reviewer and retention metadata. Keep company research useful without a social profile.
- **QualificationDecision**: authorized human decision, criteria/version, reasons, supporting evidence, reviewer, approval if required, and timestamp. It is separate from AI analysis and booking.
- **ImportBatch / ImportRowResult**: uploader, source, mapping/schema version, counts, errors, duplicate decisions, file metadata and retention; do not retain uploaded files longer than approved.
- **Campaign**: optional attribution lookup if campaigns are approved; avoid speculative fields.
- **BookingOutcome**: confirmed booking records tied to originating lead and attribution, with correction history and approved multi-booking rules.
- **AuditEvent**: actor/action/time/target and minimal necessary change detail. Restrict access; never copy secrets or unnecessary personal data into events.
- **Notification**: in-platform assignment/follow-up notice only if approved; delivery/read state and deduplication. No SMS, WhatsApp, email delivery, or telephony provider without explicit approval.
- **AIInsight / AIInsightVersion / MatchSuggestion**: create only in Phase 7. Store evidence references, verified fact/hypothesis/missing-information categories, provider/model/prompt version, status, limitations, reviewer action and timestamps; retain only approved outputs.

### Integrity, security, and transaction rules

Normalize email (trim/case policy), phone (country-aware canonical form where possible), domain (case/host normalization), and contact name for deterministic duplicate candidates. Exact email/phone and combinations involving domain/name may flag candidates; name or company alone must never auto-merge. Explain each match reason. Review, link, and merge need explicit authorization, transactional reassignment of references, preserved history, and a reversible/approved resolution strategy.

Use database constraints for stable invariants, indexes for approved search paths, and incremental migrations. Important transaction boundaries: create lead plus initial source/import provenance; resolve duplicate/merge with all foreign references and history; reassign owner plus history/audit/notification; transition stage plus history; qualify plus evidence/approval/history; and change booking outcome plus audit/KPI source records. Do not let read models or AI results become another source of truth.

Object-level access must be enforced at every API operation, including list, detail, search, export, and nested history. Apply least privilege and log defined sensitive operations. Uploads require type/size/row limits, safe parsing, and clear row-level errors; exports must prevent spreadsheet formula injection. Protect contact data, secrets, and logs. Define backups, restore checks, monitoring, rate limits, and safe errors before deployment.

## E. Ordered implementation slices

Each slice is intended for roughly one developer working day unless marked otherwise. Estimates exclude waiting for business approval or provider access. “Commands” means the repository-approved check commands: none are known yet; S03 must establish and document them. Do not run a whole-suite or unrelated migration command as a substitute for the focused checks of a slice.

### Phase 0 — Discovery and planning

#### S00 — Repository and requirement baseline

1. **Priority / phase:** P0, Phase 0.
2. **Business objective:** Establish a reliable baseline before implementation. **User story:** As the product team, we need confirmed repository facts and requirement traceability before choosing what to build.
3. **Scope / non-scope:** Inspect instructions, source, stack, test/deploy conventions and brief; record facts versus assumptions and open questions. No application implementation.
4. **Dependencies:** None.
5. **Likely files:** `README.md`, repository instructions/docs, then `SLICES.md`.
6. **Backend/API:** N/A. **Database:** N/A. **Frontend:** N/A.
7. **Permissions/security:** Do not expose credentials while inspecting. **Errors/edges:** Mark absent evidence unknown rather than inventing it.
8. **Tests:** N/A; evidence is repository inventory and review.
9. **Acceptance:** Findings and all 5.1–5.17 areas are recorded in this plan with unknowns identified.
10. **Definition of done:** Findings reviewed; no source code changed.
11. **Effort / uncertainty / external dependency:** Done for this baseline; repeat at the start of future implementation sessions. Stack approval is external.

#### S01 — Business and architecture approval gate

1. **Priority / phase:** P0, Phase 0.
2. **Business objective:** Approve a buildable scope and resolve decisions that affect foundations. **User story:** As an implementation team, we need authorized definitions before encoding policy.
3. **Scope / non-scope:** Review proposed architecture, minimum intake fields, access model, stage transition policy, qualification/handoff boundary, privacy/data-source rules, MVP boundaries and acceptance owners. Does not implement features.
4. **Dependencies:** S00.
5. **Likely files:** `SLICES.md`; later architecture/decision records where approved.
6. **Backend/API, database, frontend:** N/A until choices are approved.
7. **Permissions/security:** Confirm identity source, user lifecycle, record visibility and sensitive export approvers. **Errors/edges:** unresolved decisions stay explicit; unrelated work may proceed only when safe.
8. **Tests:** N/A; approval evidence recorded.
9. **Acceptance:** Requester approval of the proposal principles and any remaining implementation gates are recorded; detailed policies stay explicit and block only their dependent slices until approved.
10. **Definition of done:** Approved decisions are captured; blocked slices remain unstarted.
11. **Effort / uncertainty / external dependency:** 0.5–2 days elapsed business time; depends on product, operations, security and data-owner availability.

##### S01 review packet — proposals awaiting approval

These recommendations were explicitly approved by the requester in chat on 2026-10-19. The requester’s name and organizational title were not available, so this records the approval source without inferring a job role. Detailed policies intentionally deferred below remain open and must be approved before their dependent slices implement them.

| Topic | Proposal to review | Required approver | Status |
|---|---|---|---|
| Stack and architecture | If no existing organizational standard applies, use a modular monolith with Django + Django REST Framework, PostgreSQL, React + TypeScript + Vite, and Docker as deployment packaging. Hosting, identity provider, and vendors still require their owners' approval. | Requester (explicit chat approval; name/title unavailable) | APPROVED — 2026-10-19 |
| Minimum lead intake | Require contact name and at least one usable business context/contact value (business email, phone, or company); keep the other fields optional and validate formats when supplied. | Requester (explicit chat approval; name/title unavailable) | APPROVED — 2026-10-19 |
| Access and assignment | Enforce Admin, Manager, and Caller/Researcher roles on the server. Start with manual Admin/Manager assignment and ownership history. Caller visibility scope remains an explicit policy decision before S04. | Requester (explicit chat approval; name/title unavailable) | PRINCIPLE APPROVED — detail open |
| Lifecycle policy | Use the requested lifecycle stages and keep call dispositions separate. Transition gates, overrides/reopen rules, and role permissions remain an explicit policy decision before S12. | Requester (explicit chat approval; name/title unavailable) | APPROVED — 2026-10-26: managers/admins may move a lead to any defined stage with a reason; no additional transition gates. |
| Qualification and handoff | Require an authorized human decision, reason and supporting evidence; keep qualification, handoff readiness, and booking separate; set no numeric thresholds in this plan. On 2026-10-26, requester approved manager/admin-only Qualified/Not Qualified decisions with required reason/evidence, no second approval, and handoff readiness remaining unassessed until Sales defines its checklist. | Requester (explicit chat approval; name/title unavailable) | APPROVED — 2026-10-26; Sales handoff checklist remains open |
| Profiles and research | MVP uses manually entered profile/source URLs and concise business research with provenance. Do not scrape or automatically collect social content. Platform/source policy and reviewer authority remain decisions before S17–S19. | Requester (explicit chat approval; name/title unavailable) | PRINCIPLE APPROVED — detail open |
| Retention and MVP boundary | Archive by default; do not enable permanent deletion or provider integrations until policies are approved. The non-AI product must work with manual research and no external provider. Retention periods and source-specific exceptions remain decisions before S19/S25/S27. | Requester (explicit chat approval; name/title unavailable) | PRINCIPLE APPROVED — detail open |
| Acceptance ownership | Approval to proceed with the proposal is recorded. Named UAT owner, security reviewer, technical owner, and release-risk approver still need to be assigned before MVP readiness. | Requester (explicit chat approval; name/title unavailable) | PRINCIPLE APPROVED — owner names open |

**Current S01 result:** The requester approved the proposal principles above. S01 is complete at the planning-gate level; detailed decisions remain tracked in H and must be resolved before dependent slices implement them. S02 may proceed using the approved candidate stack, subject to confirming no organizational standard supersedes it during implementation.

### Phase 1 — Foundations

#### S02 — Approved application skeleton and configuration

1. **Priority / phase:** P0, Phase 1.
2. **Business objective / user story:** Create a minimal maintainable application following the approved stack so engineers can add features consistently.
3. **Scope / non-scope:** Bootstrap server/client only if both are approved; config loading, local developer setup, health endpoint and documented run instructions. No lead models or feature screens.
4. **Dependencies:** S01.
5. **Likely files:** New project files according to approved framework; root README/developer docs.
6. **Backend/API:** Minimal health/error conventions. **Database:** Connection config only; no business schema. **Frontend:** App shell and routing entry only.
7. **Permissions/security:** Environment-based secrets, safe defaults, no committed credentials. **Errors/edges:** Clear missing-config failure without secret values.
8. **Tests:** Smoke tests for startup/health; use only newly approved commands.
9. **Acceptance:** A developer can set up and run the empty application from documented instructions; health check reveals no secrets.
10. **Definition of done:** Setup, config sample and focused checks documented; no business feature added.
11. **Effort / uncertainty / external dependency:** 1 day; framework and hosting choices are external gates.

#### S03 — Database, migration, test and CI conventions

1. **Priority / phase:** P0, Phase 1.
2. **Business objective / user story:** Give each future slice repeatable schema and quality checks.
3. **Scope / non-scope:** Configure approved relational DB, migration baseline, deterministic test DB/fixtures, lint/type/build/test commands and CI workflow if CI is approved. No domain tables.
4. **Dependencies:** S02.
5. **Likely files:** DB/migration/test config, CI workflow and contributor docs.
6. **Backend/API:** Standard validation/error response and test setup. **Database:** Empty baseline migration. **Frontend:** Test/build command only if a client exists.
7. **Permissions/security:** CI uses least-privilege secrets; no live provider calls. **Errors/edges:** Tests fail clearly when configuration is absent.
8. **Tests:** Prove baseline checks run locally/CI; commands become canonical for subsequent slices.
9. **Acceptance:** Fresh setup can apply/revert a non-destructive empty baseline and execute documented checks deterministically.
10. **Definition of done:** Exact approved commands are recorded in README and pipeline; no production DB touched.
11. **Effort / uncertainty / external dependency:** 1 day; CI service and DB version require approval.

#### S04 — Authentication, roles and object-permission foundation

1. **Priority / phase:** P0, Phase 1.
2. **Business objective / user story:** Ensure a signed-in user can only access allowed functions and records.
3. **Scope / non-scope:** Integrate approved identity/session flow; Admin, Manager, Caller/Researcher role mapping; server permission primitives and deny-by-default policy. No external identity provider unless approved.
4. **Dependencies:** S01–S03.
5. **Likely files:** Auth middleware, user/role schema, API permission layer, login/session UI and tests.
6. **Backend/API:** Authenticated identity and role checks. **Database:** User/role mapping as chosen. **Frontend:** Sign-in and unauthorized states as appropriate.
7. **Permissions/security:** Enforce on server and object querysets; protect session/CSRF/token lifecycle. **Errors/edges:** Expired, disabled, unknown-role and direct-ID access denied safely.
8. **Tests:** Allowed/denied role and unauthenticated API tests; direct identifier access test.
9. **Acceptance:** Role gates are effective at the API even when UI checks are bypassed; no unauthorized record leakage.
10. **Definition of done:** Identity source and role semantics documented; focused tests pass.
11. **Effort / uncertainty / external dependency:** 1–2 days; identity provider and account provisioning approval.

#### S05 — Shared API and user-interface patterns

1. **Priority / phase:** P1, Phase 1.
2. **Business objective / user story:** Keep future workflows consistent and accessible.
3. **Scope / non-scope:** Shared form, table, loading/empty/error, validation, API client and navigation patterns using an approved design direction. No feature-specific lead UI.
4. **Dependencies:** S02–S04.
5. **Likely files:** Shared frontend components, API client, styles and component tests.
6. **Backend/API:** Align error envelope/pagination conventions. **Database:** N/A. **Frontend:** Shared shell/components.
7. **Permissions/security:** Hide unavailable actions for usability while relying on API enforcement; avoid sensitive data in client logs. **Errors/edges:** Network and validation errors are recoverable and understandable.
8. **Tests:** Component and API-client tests using deterministic mocks.
9. **Acceptance:** Shared patterns support keyboard-accessible forms and consistent server-error display.
10. **Definition of done:** Patterns documented with examples and checks.
11. **Effort / uncertainty / external dependency:** 1 day; design system approval.

### Phase 2 — Core lead management

#### S06 — Company and lead data model

1. **Priority / phase:** P0, Phase 2.
2. **Business objective / user story:** Store company and contact facts without duplicating company identity unnecessarily.
3. **Scope / non-scope:** Approved fields, stable lookup vocabularies, optional lead-to-company link, normalization helpers and initial indexes. No custom-field builder, import UI, AI or social matching.
4. **Dependencies:** S03–S04, S01 field-policy decisions.
5. **Likely files:** Domain models, migrations, serializers/schema and factories.
6. **Backend/API:** Read/write schema foundations. **Database:** Company and Lead plus constraints/indexes. **Frontend:** N/A beyond shared components.
7. **Permissions/security:** Restrict contact data by role. **Errors/edges:** Optional email/phone/company; duplicate company domain policy is not assumed.
8. **Tests:** Constraints, normalization, nullable fields and relationship tests.
9. **Acceptance:** Store the approved core contact/company facts, industry/source and optional logistics needs/trade lanes with timestamps, plus nullable current-owner and lifecycle-stage references. Qualification decisions/evidence and profile references remain separate related models introduced in S16–S18; do not add a speculative qualification status here.
10. **Definition of done:** Incremental migration reviewed; no speculative mandatory field.
11. **Effort / uncertainty / external dependency:** 1 day; field list and vocabulary approval.

#### S07 — Manual lead create, edit and validation

1. **Priority / phase:** P0, Phase 2.
2. **Business objective / user story:** Let authorized staff add or correct a lead with clear validation.
3. **Scope / non-scope:** Form/API create and edit, normalization, required versus optional rules, field-level errors and attribution. No import, duplicate merge or qualification decision.
4. **Dependencies:** S05–S06.
5. **Likely files:** Lead endpoints/forms, validators, API and workflow tests.
6. **Backend/API:** Validated create/update. **Database:** Use S06 schema. **Frontend:** Accessible create/edit form.
7. **Permissions/security:** Server role/object checks; prevent mass assignment of owner, stage or qualification fields. **Errors/edges:** Invalid email/URL/phone formats handled according to approved policy; blanks remain valid where optional.
8. **Tests:** API validation, permissions, normalization and UI error-state tests.
9. **Acceptance:** Authorized user saves a valid lead and sees normalized values; invalid fields identify correction; unauthorized user cannot create/edit.
10. **Definition of done:** Focused checks pass and audit/provenance requirements are not bypassed (full audit in S21).
11. **Effort / uncertainty / external dependency:** 1 day; required-field policy approval.

#### S08 — Lead list, search and filters

1. **Priority / phase:** P1, Phase 2.
2. **Business objective / user story:** Find permitted leads quickly by useful business criteria.
3. **Scope / non-scope:** Paginated list and search by approved contact/company identifiers; filters for stage/status, owner/team, company/industry, source/campaign when available, location, qualification, verification later, follow-up later and date ranges as capabilities arrive. No analytics dashboard.
4. **Dependencies:** S04–S07; later filter facets extend after relevant slices.
5. **Likely files:** Lead query/API, indexes, list/search UI.
6. **Backend/API:** Permission-scoped query and pagination. **Database:** Justified search indexes only. **Frontend:** Search/filter/list states.
7. **Permissions/security:** Same row access as detail; validate sort/filter fields; rate-limit abusive queries. **Errors/edges:** Empty result, invalid filter and large result set.
8. **Tests:** Search/filter combinations and cross-owner denial.
9. **Acceptance:** Results never include inaccessible leads; documented filters return reproducible records.
10. **Definition of done:** Query performance checked against realistic fixtures; focused checks pass.
11. **Effort / uncertainty / external dependency:** 1 day; team visibility rules approval.

#### S09 — Deterministic duplicate review and safe resolution

1. **Priority / phase:** P0, Phase 2.
2. **Business objective / user story:** Review likely duplicates before records multiply, with understandable evidence and preserved history.
3. **Scope / non-scope:** Normalize email/phone/domain/name; deterministic candidate rules and reasons; authorized review, link or approved merge, resolution log. No probabilistic/AI matching; never auto-merge on name/company alone.
4. **Dependencies:** S06–S08, S04; merge policy approval before merge action.
5. **Likely files:** Duplicate service/API, review UI, transactional merge and tests.
6. **Backend/API:** Candidate and resolution operations. **Database:** Candidate/resolution reference only if needed. **Frontend:** Review queue/detail comparison.
7. **Permissions/security:** Restrict resolution; recheck object access and transaction; audit resolution in S21 when available. **Errors/edges:** Concurrent resolution, self-match, missing identifiers, conflicting company facts.
8. **Tests:** Identifier match reasons, false-positive guard, denied resolution, rollback/reference preservation.
9. **Acceptance:** Candidate reason is visible; records link/merge only by authorized review; history and associations survive; no identity-only automatic merge.
10. **Definition of done:** Resolution semantics and recovery path documented; checks pass.
11. **Effort / uncertainty / external dependency:** 1–2 days; business approval needed for whether merge is enabled and how survivor fields are chosen.

#### S10 — CSV/XLSX imports and import reporting

1. **Priority / phase:** P1, Phase 2.
2. **Business objective / user story:** Load approved lead lists with row-level feedback and source history.
3. **Scope / non-scope:** CSV/XLSX upload, mapping/preview, validation/normalization, duplicate review, import batch and row results, summary counts. No automated provider ingestion.
4. **Dependencies:** S06–S09; reuse the export-safety policy defined before S24 where applicable.
5. **Likely files:** Upload/API/parser, import models/migrations, preview/summary UI, fixtures.
6. **Backend/API:** Bounded upload and transactional row handling. **Database:** Import batch/results. **Frontend:** Mapping/preview/report view.
7. **Permissions/security:** Admin-authorized import; file type/size/row limits, content validation, malware handling per hosting capability, safe parser; temporary-file cleanup. **Errors/edges:** Bad headers, malformed workbook, partial rows, duplicate rows, retry/idempotency.
8. **Tests:** Malformed/oversize files, row errors, duplicates, permissions and import totals; no live services.
9. **Acceptance:** User sees accepted/rejected/duplicate counts and row-specific reasons; source/uploader/time are traceable; unsafe files are rejected.
10. **Definition of done:** Retention and recovery behavior documented; focused checks pass.
11. **Effort / uncertainty / external dependency:** 1–2 days; approved file limits and uploaded-file retention policy.

### Phase 3 — Ownership and operational workflows

#### S11 — Assignment and ownership history

1. **Priority / phase:** P0, Phase 3.
2. **Business objective / user story:** Make current ownership visible and reassignment traceable.
3. **Scope / non-scope:** Admin/manager manual assign/reassign, current owner, assignment history and in-platform notification hook. Design extension seam for future round-robin/territory/campaign rules; do not build them.
4. **Dependencies:** S04, S06–S08; S15 for delivered notification behavior.
5. **Likely files:** Assignment service/API, history schema, owner controls and tests.
6. **Backend/API:** Transactional assignment. **Database:** Assignment history. **Frontend:** Owner display and permitted controls.
7. **Permissions/security:** Only approved roles assign; team scoping enforced. **Errors/edges:** Disabled user, self-reassignment, concurrent update, unchanged owner.
8. **Tests:** Allowed/denied, history ordering, atomic update and notification event.
9. **Acceptance:** New owner and past ownership are visible to permitted roles; reassignment never erases activities/history.
10. **Definition of done:** Auditable transaction; future assignment strategies have a documented extension point.
11. **Effort / uncertainty / external dependency:** 1 day; team model and notification policy.

#### S12 — Lifecycle transitions and stage history

1. **Priority / phase:** P0, Phase 3.
2. **Business objective / user story:** Track progress through defined stages with accountable, valid transitions.
3. **Scope / non-scope:** Stages Discovered, Enrichment, Profile Matching, Profile Verification, AI Analysis, Lead Qualification, Qualified/Not Relevant, Ready for Sales Handoff; approved transition table, required data gates, actor/time/reason history. AI stage is a workflow label only; no AI work here.
4. **Dependencies:** S06–S08, S04, S01 stage policy.
5. **Likely files:** Transition service/API, stage history migration, stage UI.
6. **Backend/API:** Enforce transition graph centrally. **Database:** Current stage plus append-only history. **Frontend:** Stage state/action.
7. **Permissions/security:** Server authorization on transition. **Errors/edges:** stale state, invalid skip, missing gate data, reopened/disqualified leads.
8. **Tests:** Full transition matrix, guard failures, concurrency and history attribution.
9. **Acceptance:** Every accepted transition records prior/new stage, user and timestamp; rejected transitions do not partially update; disposition remains separate.
10. **Definition of done:** Transition table and gate fields approved and documented.
11. **Effort / uncertainty / external dependency:** 1 day; operations policy approval.

#### S13 — Calls, notes and activity history

1. **Priority / phase:** P0, Phase 3.
2. **Business objective / user story:** Give callers a time-ordered, attributed account of contacts and work.
3. **Scope / non-scope:** Call date/time, notes, disposition enum (including Interested, Follow-up, Not Interested and approved other values), actor, timestamps, scheduled/completed/cancelled state. No telephony integration.
4. **Dependencies:** S04, S06–S08, S05.
5. **Likely files:** Activity model/API, call form, timeline component.
6. **Backend/API:** Create/update with immutable attribution. **Database:** Activity and approved disposition lookup/enum. **Frontend:** Call entry and history.
7. **Permissions/security:** Limit note visibility if approved; prevent unauthorized edits; protect personal data in notes. **Errors/edges:** Time zone, backdated call, empty note, correction.
8. **Tests:** State distinction, actor/time, disposition validation and permission cases.
9. **Acceptance:** A call is distinguishable from task/follow-up and its disposition never changes lifecycle stage automatically.
10. **Definition of done:** Timestamp and correction rules documented; checks pass.
11. **Effort / uncertainty / external dependency:** 1 day; disposition values and note policy approval.

#### S14 — Follow-up scheduling, completion and overdue state

1. **Priority / phase:** P0, Phase 3.
2. **Business objective / user story:** Let users plan, reschedule and complete next actions and spot overdue work.
3. **Scope / non-scope:** Follow-up date/time, assignee, completion/cancellation/reschedule history and computed overdue state. No external reminder channel.
4. **Dependencies:** S11, S13.
5. **Likely files:** Follow-up service/API, task schema, lead panel/list indicators.
6. **Backend/API:** State transitions and due-time queries. **Database:** Follow-up/task records. **Frontend:** Schedule/edit/complete controls and overdue badges.
7. **Permissions/security:** Owner/team rules on updates. **Errors/edges:** Timezone/DST, past due scheduling, duplicate completion, reassignment.
8. **Tests:** Time-boundary and state transition tests with frozen clock.
9. **Acceptance:** Scheduled, completed, cancelled and overdue are distinguishable; reschedule preserves history; overdue is derived consistently.
10. **Definition of done:** Timezone policy documented; focused checks pass.
11. **Effort / uncertainty / external dependency:** 1 day; business timezone and escalation policy.

#### S15 — In-platform notifications and reminder policy

1. **Priority / phase:** P1, Phase 3.
2. **Business objective / user story:** Notify users of relevant assignments and follow-up obligations inside the application.
3. **Scope / non-scope:** In-app notification list/read state for approved assignment and due/overdue events; configurable escalation rules only if policy is decided. No Sales Reminder dependency, email/SMS/WhatsApp/telephony provider.
4. **Dependencies:** S11, S14.
5. **Likely files:** Notification model/API, event hooks, UI badge/list and tests.
6. **Backend/API:** Idempotent notification creation/read. **Database:** Notification state if needed. **Frontend:** In-app inbox.
7. **Permissions/security:** Recipient-only reads; avoid leaking lead details in notification summaries. **Errors/edges:** duplicate events, disabled recipient, stale notification.
8. **Tests:** Event-to-notification, deduplication, recipient access and read state.
9. **Acceptance:** Approved assignment/follow-up events create an in-app notice visible only to intended users.
10. **Definition of done:** Trigger/escalation behavior is documented and independently testable.
11. **Effort / uncertainty / external dependency:** 1 day; notification and escalation policy approval.

#### S16 — Human qualification and sales handoff readiness

1. **Priority / phase:** P0, Phase 3.
2. **Business objective / user story:** Allow an authorized human to qualify or reject a lead with reasons and evidence.
3. **Scope / non-scope:** Required decision fields, configurable approved criteria, reason/evidence, reviewer/time, optional manager approval, qualification history and separate handoff-ready state. Do not set thresholds without approval; no AI automation.
4. **Dependencies:** S12–S13; S01 qualification policy. Verification gates and audit hooks can be added when their slices are implemented.
5. **Likely files:** Qualification service/API/schema, review UI and tests.
6. **Backend/API:** Human decision and approval workflow. **Database:** QualificationDecision. **Frontend:** Qualification form/history.
7. **Permissions/security:** Authorized reviewer and manager gates enforced server-side. **Errors/edges:** Incomplete evidence, withdrawn decision, missing approver, concurrent review.
8. **Tests:** Gate/role matrix, reasons, evidence references, history and no-AI-autoqualification.
9. **Acceptance:** Qualification is distinct from completeness, profile verification, AI insight, handoff and booking; only authorized human decisions change it.
10. **Definition of done:** Criteria and reason taxonomy approved; no invented threshold.
11. **Effort / uncertainty / external dependency:** 1–2 days; sales management approval.

### Phase 4 — Research and social profile operations without AI

#### S17 — Manual social profile references

1. **Priority / phase:** P1, Phase 4.
2. **Business objective / user story:** Record a user-supplied professional profile URL against the correct lead for review.
3. **Scope / non-scope:** LinkedIn, Instagram, Facebook and other approved platform values; URL, source, association, unverified state and correction history. No crawling or automated match.
4. **Dependencies:** S06–S08, S04.
5. **Likely files:** Profile/association schema and API, lead profile UI.
6. **Backend/API:** Manual add/correct endpoints. **Database:** SocialProfile and LeadProfileAssociation or equivalent. **Frontend:** URL entry and association list.
7. **Permissions/security:** Validate safe URL scheme/host; restrict who can attach; protect against URL-based server-side request forgery by never fetching arbitrary URLs. **Errors/edges:** Invalid/duplicate URL, unavailable link, shared profile.
8. **Tests:** URL validation, associations, permission and no-fetch behavior.
9. **Acceptance:** A newly linked URL is visibly unverified and has source/actor/time.
10. **Definition of done:** Approved platform list and URL rules recorded.
11. **Effort / uncertainty / external dependency:** 1 day; platform policy approval.

#### S18 — Profile verification and review workflow

1. **Priority / phase:** P1, Phase 4.
2. **Business objective / user story:** Let a reviewer confirm, reject, or flag uncertain profile identity with evidence.
3. **Scope / non-scope:** Suggested/pending/verified/rejected/unavailable-or-unresolved states, reviewer/time, evidence, correction and review history; configurable manager approval for approved high-value conditions. No automated identity claims.
4. **Dependencies:** S17, S04. Emit audit-ready review events; central audit coverage is added in S21.
5. **Likely files:** Verification service/review schema, review queue/detail and tests.
6. **Backend/API:** Enforce allowed state transitions and review roles. **Database:** VerificationReview/history. **Frontend:** Review and correction controls.
7. **Permissions/security:** Reviewer and manager permissions; source evidence access scoped. **Errors/edges:** Conflicting reviews, withdrawn match, inaccessible source.
8. **Tests:** Transition matrix, reviewer identity/time, manager gate, correction preservation.
9. **Acceptance:** Association alone never becomes verified; rejection/uncertainty and evidence remain inspectable.
10. **Definition of done:** Review policy and high-value rule are configurable and approved.
11. **Effort / uncertainty / external dependency:** 1 day; review policy approval.

#### S19 — Research provenance and manual business research

1. **Priority / phase:** P1, Phase 4.
2. **Business objective / user story:** Record concise business research with source and retrieval context so call preparation has evidence.
3. **Scope / non-scope:** Company facts, professional designation, relevant public business activities/developments/announcements and logistics/trade information; source URL/type, retrieval/updated dates, summary/evidence and reviewer. No bulk raw social content or unapproved collection.
4. **Dependencies:** S06, S17–S18, S04; approved retention policy from S01 gates persistence.
5. **Likely files:** Research source/observation API/schema, lead/company research UI.
6. **Backend/API:** Manual observation entry and source references. **Database:** Provenance entities. **Frontend:** Concise evidence panel.
7. **Permissions/security:** Approved source and purpose; no arbitrary URL fetching; retention/access policy. **Errors/edges:** Missing retrieval date/source, stale evidence, unavailable URL.
8. **Tests:** Required provenance, permissions, retention metadata and company research without social link.
9. **Acceptance:** Each saved claim links to a source and retrieval date; unavailable evidence is not represented as confirmation.
10. **Definition of done:** Source classes and evidence policy approved.
11. **Effort / uncertainty / external dependency:** 1 day; privacy/legal/data-owner approval.

#### S20 — Complete lead profile and operational history

1. **Priority / phase:** P1, Phase 4.
2. **Business objective / user story:** Prepare for a call from one lead page with relevant context and allowed history.
3. **Scope / non-scope:** Lead/company, owner, lifecycle and history, calls/follow-ups/overdue, profile references/reviews, research evidence, qualification and booking when available, and permission-filtered audit. AI area remains an empty optional extension until Phase 7.
4. **Dependencies:** S07–S19. S21 and S22 extend the profile with audit and booking history when those capabilities arrive.
5. **Likely files:** Lead detail route/view, composed API/read model and accessibility tests.
6. **Backend/API:** Efficient scoped detail endpoint(s). **Database:** Read joins only. **Frontend:** Sections/tabs for call preparation.
7. **Permissions/security:** Every nested record follows object access; hide unauthorized evidence. **Errors/edges:** Empty/pending/unavailable data clearly distinct.
8. **Tests:** Role-based detail, missing data, history ordering and critical workflow UI test.
9. **Acceptance:** User can review core call context without unrelated screens; states are not conflated; pre-AI profile is complete and usable.
10. **Definition of done:** Query loading and accessibility reviewed; focused checks pass.
11. **Effort / uncertainty / external dependency:** 1–2 days; depends on completion of prior workflow slices.

### Phase 5 — Reporting, administration and data governance

#### S21 — Audit event coverage and history controls

1. **Priority / phase:** P0, Phase 5.
2. **Business objective / user story:** Explain who changed important business state and when.
3. **Scope / non-scope:** Audit lead edits, imports, duplicate resolutions, assignments, transitions, verification, qualification, follow-up, booking, exports, permissions and admin actions; actor/action/time/target/minimal change details. Define immutable event classes and correction behavior.
4. **Dependencies:** S04, S07, S09–S19; extend to later slices.
5. **Likely files:** Audit service/schema, domain mutation hooks and permission-filtered history UI.
6. **Backend/API:** Central audit write/read policy. **Database:** Append-only audit records/indexes. **Frontend:** Authorized history view.
7. **Permissions/security:** Restrict audit access; do not store passwords, secrets or unnecessary personal data; prevent ordinary edit/delete. **Errors/edges:** Transaction rollback must not leave false audit events; sensitive fields redacted.
8. **Tests:** Event coverage, actor/target, redaction, immutability and authorization.
9. **Acceptance:** Enumerated sensitive changes produce auditable records atomically; corrections are represented without erasing required history.
10. **Definition of done:** Event taxonomy and retention approved; focused checks pass.
11. **Effort / uncertainty / external dependency:** 1–2 days; audit retention/security policy approval.

#### S22 — Confirmed booking outcomes

1. **Priority / phase:** P1, Phase 5.
2. **Business objective / user story:** Attribute confirmed bookings back to lead records without treating qualification as booking.
3. **Scope / non-scope:** Authorized create/correct booking outcome, confirmation date/status/source and lead attribution; history. No assumption that CRM/booking system exists; no external sync.
4. **Dependencies:** S06, S16, S21; booking policy approval.
5. **Likely files:** Booking model/API/form and audit integration.
6. **Backend/API:** Validated booking updates. **Database:** BookingOutcome. **Frontend:** Booking panel/history.
7. **Permissions/security:** Restrict outcome edits and sensitive exports. **Errors/edges:** Multiple bookings, cancellation, reopened/disqualified lead, attribution changes.
8. **Tests:** Attribution, state correction, multiple booking policy, qualification ≠ booking.
9. **Acceptance:** Only explicit confirmed outcome counts; changes are auditable and tied to original lead.
10. **Definition of done:** Cohort/attribution rules approved and documented.
11. **Effort / uncertainty / external dependency:** 1 day; sales/finance attribution decision.

#### S23 — KPI definitions, dashboards and reports

1. **Priority / phase:** P1, Phase 5.
2. **Business objective / user story:** Give managers comparable operational and conversion views.
3. **Scope / non-scope:** Total/by-stage/by-owner, pending verification, qualified/not-relevant, overdue/completed follow-ups, confirmed bookings and conversion. Define Lead-to-Booking Conversion = qualified leads that result in confirmed bookings / qualified leads in same approved cohort ×100; Social Match Rate = leads with ≥1 usable matched profile / leads submitted for matching ×100; Verified Match Rate = leads with ≥1 reliable verified profile / leads submitted for matching ×100. No analytics infrastructure.
4. **Dependencies:** S08, S11–S16, S18, S22; S21 for audited snapshots where needed.
5. **Likely files:** Aggregate/query service/API, dashboard/report UI and KPI tests.
6. **Backend/API:** Permission-scoped aggregates. **Database:** Query/index changes only if justified. **Frontend:** Dashboard and report filters.
7. **Permissions/security:** Same visibility as underlying records; no counts leaking inaccessible records. **Errors/edges:** Explicit cohort/period, pending/incomplete exclusions, zero denominator, multiple bookings, reopened/disqualified rules.
8. **Tests:** Numerator/denominator fixtures, boundary dates, permission filtering and zero denominator.
9. **Acceptance:** Every KPI exposes period/cohort/definition; missing/pending is not counted as success; qualification and confirmed booking remain distinct.
10. **Definition of done:** Management signs KPI glossary; results reconcile to fixture records.
11. **Effort / uncertainty / external dependency:** 1–2 days; cohort and attribution approval.

#### S24 — Secure exports

1. **Priority / phase:** P1, Phase 5.
2. **Business objective / user story:** Allow approved users to export useful permitted records safely.
3. **Scope / non-scope:** Approved CSV/XLSX export fields, filters, audit event, access control, spreadsheet formula injection defenses. No unrestricted bulk dump.
4. **Dependencies:** S04, S08, S21, S23.
5. **Likely files:** Export service/API, UI action, audit and security tests.
6. **Backend/API:** Stream or bounded jobs per approved scale. **Database:** N/A. **Frontend:** Export control and result/error.
7. **Permissions/security:** Explicit role/scope/field allowlist, audit, rate/size limits, safe formula escaping and private storage if async. **Errors/edges:** Large export, partial failure, stale filters.
8. **Tests:** Formula payloads, denied fields/records, size limit and audit entry.
9. **Acceptance:** Export contains only authorized rows/columns; spreadsheet formulas are neutralized; export action is logged.
10. **Definition of done:** Retention/download expiry defined if files are stored.
11. **Effort / uncertainty / external dependency:** 1 day; export roles/fields policy approval.

#### S25 — Archive, retention, deletion and recovery controls

1. **Priority / phase:** P0, Phase 5.
2. **Business objective / user story:** Preserve operational history while meeting approved retention and deletion obligations.
3. **Scope / non-scope:** Archive/deactivate as default; authorized permanent deletion path only after policy approval; related imports, profile/research and future AI data handling; historical report behavior; deletion audit without prohibited data; backup/restore and operational diagnostics plan. No irreversible unapproved deletion.
4. **Dependencies:** S21–S24; privacy/retention policy decision.
5. **Likely files:** Archive/deletion services, retention docs/config, operational runbook and tests.
6. **Backend/API:** Restricted lifecycle operations. **Database:** Deletion/cascade/retention strategy. **Frontend:** Archive and approved deletion states.
7. **Permissions/security:** Strong authorization and confirmation safeguards; redact audit appropriately; backup access controlled. **Errors/edges:** Legal hold, linked booking, shared company, partially retained history.
8. **Tests:** Archive/report inclusion, deletion relationship behavior, authorization, audit minimization and restore procedure evidence.
9. **Acceptance:** Archived records remain correctly represented in historical reports; permanent deletion follows approved policy and leaves no prohibited data.
10. **Definition of done:** Retention/deletion, backup and recovery rules approved and documented; no deletion enabled before approval.
11. **Effort / uncertainty / external dependency:** 1–2 days; legal/privacy/security and hosting owners.

#### S26 — Configurable fields and managed vocabularies

1. **Priority / phase:** P2, Phase 5.
2. **Business objective / user story:** Adapt optional business fields without frequent major redesign.
3. **Scope / non-scope:** Decide and implement the smallest approved extension: stable relational columns/lookups first; typed definitions/values only where justified, with validation/search/report policy. Avoid a broad arbitrary builder.
4. **Dependencies:** S06–S10, S23; custom-field policy approval.
5. **Likely files:** Field definition/value schema/API, admin form and validation/search tests.
6. **Backend/API:** Type-aware validation and field registry. **Database:** Only approved extension tables/columns. **Frontend:** Admin configuration and lead form rendering as needed.
7. **Permissions/security:** Admin-only definitions; validate type changes and access. **Errors/edges:** Field retirement, incompatible type change, old values, filter/index cost.
8. **Tests:** Type validation, lifecycle, filtering, permission and migration compatibility.
9. **Acceptance:** Approved optional field can be configured and validated without arbitrary code changes; fixed required fields remain stable.
10. **Definition of done:** Trade-off and limits recorded; implementation is justified by actual use cases.
11. **Effort / uncertainty / external dependency:** 1–2 days; field owners and reporting requirements.

### Phase 6 — Approved integrations and non-AI readiness

#### S27 — Data-source integration and provenance foundation

1. **Priority / phase:** P1, Phase 6.
2. **Business objective / user story:** Add approved sources incrementally with traceable inputs and failure handling.
3. **Scope / non-scope:** Source registry, approval metadata, adapter boundary, provenance, rate-limit/error/status handling, source restrictions and retention. No provider credential or connector is assumed; no scraping.
4. **Dependencies:** S19, S21, S25, S04; named source approval.
5. **Likely files:** Integration interface/config, source metadata schema, operational diagnostics and tests.
6. **Backend/API:** Internal adapter contracts. **Database:** Source/run provenance as justified. **Frontend:** Source health/status if user-facing.
7. **Permissions/security:** Secrets manager/environment configuration, least privilege, allowlist, terms and privacy review. **Errors/edges:** Timeout, throttling, partial response, malformed/stale data, revoked access.
8. **Tests:** Contract tests with fakes; no live third-party call in unit tests.
9. **Acceptance:** An unapproved source cannot run; a failed source is visible and does not corrupt manual workflows.
10. **Definition of done:** Source approval checklist and secret handling documented.
11. **Effort / uncertainty / external dependency:** 1 day; integration owner and security/privacy approval.

#### S28 — First individually approved non-AI connector (conditional)

1. **Priority / phase:** P2, Phase 6.
2. **Business objective / user story:** Enrich approved business data through one permitted source where it materially helps.
3. **Scope / non-scope:** Implement one source only if an authorized provider, permitted method, use case, terms, credentials process, rate limits and retention are approved. Otherwise keep this slice blocked and use manual entry.
4. **Dependencies:** S27 and named-source approval.
5. **Likely files:** One source adapter, mapping/provenance, admin configuration and contract tests.
6. **Backend/API:** Idempotent request/result handling. **Database:** Provenance extensions only. **Frontend:** Trigger/status if approved.
7. **Permissions/security:** No credential in code; scoped access and audit. **Errors/edges:** Provider outage, rate limits, denied fields, empty response.
8. **Tests:** Stubbed success/error/rate-limit contracts and data provenance.
9. **Acceptance:** Provider data is clearly sourced and timestamped; failures do not block lead operations; no unsupported collection occurs.
10. **Definition of done:** Provider owner and operational runbook identified.
11. **Effort / uncertainty / external dependency:** 1–3 days; entirely provider/contract dependent. Do not invent a connector to fill this slot.

#### S29 — Non-AI end-to-end readiness and security regression

1. **Priority / phase:** P0, Phase 6.
2. **Business objective / user story:** Prove the MVP works through its complete human workflow before AI begins.
3. **Scope / non-scope:** Critical journey from lead entry/import through dedupe, assignment, stage, call/follow-up, manual research/profile review, qualification, booking/report, export/archive; permission/security review; dependency/config checks; logging/rate limits/backup verification. No AI dependency.
4. **Dependencies:** S07–S28 except optional S28 may be omitted or replaced by manual workflow.
5. **Likely files:** End-to-end tests, security fixes, deployment/runbook docs.
6. **Backend/API:** Fix integration gaps. **Database:** Migration/restore checks. **Frontend:** Critical journey checks.
7. **Permissions/security:** Object-level access, ID guessing, exports, uploads, secrets, safe errors and logs reviewed. **Errors/edges:** Provider absent, empty records, interrupted operations and recovery.
8. **Tests:** Deterministic E2E and regression checks with fixtures; execute exact commands documented in S03.
9. **Acceptance:** Non-AI journey succeeds without AI configuration or third-party live calls; security findings are resolved or explicitly accepted by owner.
10. **Definition of done:** MVP acceptance recorded; operational and recovery documentation reviewed.
11. **Effort / uncertainty / external dependency:** 2–4 days; security reviewer, user acceptance participants and deployment environment.

### Phase 7 — AI and automated matching (last)

#### S30 — AI provider boundary, governance and configuration

1. **Priority / phase:** P1, Phase 7.
2. **Business objective / user story:** Add optional AI capability without coupling core workflows to one provider.
3. **Scope / non-scope:** Provider interface, approved model/config, data minimization, timeout/retry/cost limits, feature flags, secret configuration and disabled/unavailable behavior. No automated matching or qualification.
4. **Dependencies:** S29 accepted, plus S19, S21, S25, S27 and AI/privacy/security approval.
5. **Likely files:** AI service interface/config, provider contract tests, operations docs.
6. **Backend/API:** Async or bounded processing as approved. **Database:** Minimal job/status metadata only if needed. **Frontend:** Disabled/unavailable state.
7. **Permissions/security:** No raw sensitive data by default; provider terms and retention reviewed. **Errors/edges:** Timeout, quota, malformed output, provider outage.
8. **Tests:** Fake provider contracts, failures, timeouts, no-key operation.
9. **Acceptance:** Core product remains usable when provider is off; provider can be swapped behind stable boundary.
10. **Definition of done:** Approved data flow, model and cost controls documented.
11. **Effort / uncertainty / external dependency:** 1–2 days; provider/security/privacy approval.

#### S31 — Approved-source profile match suggestions and human review integration

1. **Priority / phase:** P1, Phase 7.
2. **Business objective / user story:** Offer explainable profile candidates for a human reviewer using only permitted sources.
3. **Scope / non-scope:** Suggestions with evidence, source, timestamp, confidence representation and insufficient-evidence state; separate identity confidence from lead quality; route to S18 review. No auto-verification, no fixed unmeasured percentages, no scraping.
4. **Dependencies:** S18–S19, S27, S30; verified examples and source approval.
5. **Likely files:** Match service, suggestion persistence/API, review UI changes.
6. **Backend/API:** Suggestion generation and state; no direct qualification write. **Database:** MatchSuggestion/version if needed. **Frontend:** Candidate evidence and explicit reviewer action.
7. **Permissions/security:** Approved access and rate limits. **Errors/edges:** Missing/conflicting identity evidence, provider restriction, duplicate candidates.
8. **Tests:** Grounded/ungrounded fixtures, false-positive evaluation, reviewer flow and failure cases.
9. **Acceptance:** Suggestions always identify evidence and uncertainty; human review determines verified/rejected state; no suggestion changes qualification.
10. **Definition of done:** Evaluation set and acceptance threshold approved based on measured examples.
11. **Effort / uncertainty / external dependency:** 2–4 days; higher uncertainty; provider and labeled examples required.

#### S32 — Evidence-based AI business insights

1. **Priority / phase:** P1, Phase 7.
2. **Business objective / user story:** Help a researcher prepare relevant questions and logistics context from sourced business evidence.
3. **Scope / non-scope:** Company/research summaries, logistics needs, possible trade lanes/markets, expansion signals, relevant roles, sales approach/questions; separate verified facts, hypotheses and missing information, cite sources/timestamps. No sensitive personal, psychological or unsupported personality inference; no qualification automation.
4. **Dependencies:** S16, S19–S20, S25, S30; approved prompt/data policy.
5. **Likely files:** Insight generation/service, schema/API, lead profile insight section and evaluation fixtures.
6. **Backend/API:** Generate bounded insight from authorized evidence. **Database:** Insight records as appropriate. **Frontend:** Clearly labeled evidence/hypothesis/missing sections.
7. **Permissions/security:** Data minimization and record permission checks on generation and display. **Errors/edges:** Unsupported claim, stale/missing sources, conflicting facts.
8. **Tests:** Evidence attribution, prohibited inference checks, missing-data behavior and no qualification side effect.
9. **Acceptance:** Every result distinguishes fact/hypothesis/unknown, links sources and retrieval times, and cannot alter stage or qualification.
10. **Definition of done:** Business reviewers approve examples and limitations.
11. **Effort / uncertainty / external dependency:** 2–4 days; prompt/model evaluation and policy approval.

#### S33 — AI history, versioning and reviewer feedback

1. **Priority / phase:** P1, Phase 7.
2. **Business objective / user story:** Let users see what generated an insight and how it changed.
3. **Scope / non-scope:** Latest plus approved previous summaries; generation time, source refs, model/prompt version, status, limitations, reviewer actions and practical change comparison. Avoid retaining unnecessary raw prompts/personal data.
4. **Dependencies:** S30–S32, S21, S25.
5. **Likely files:** Insight version schema/API, history UI, retention controls and tests.
6. **Backend/API:** Immutable version creation and authorized review. **Database:** AIInsight/AIInsightVersion. **Frontend:** Version/source/review history.
7. **Permissions/security:** Restricted history; source visibility and deletion policy apply. **Errors/edges:** Partial generation, retries, superseded result, source deleted.
8. **Tests:** Version ordering, provenance, access, retention and reviewer action.
9. **Acceptance:** Current and prior approved versions are traceable without treating outputs as authoritative facts.
10. **Definition of done:** Version and retention policy approved; no unnecessary prompt storage.
11. **Effort / uncertainty / external dependency:** 1 day; provider metadata and retention policy.

#### S34 — AI evaluation, failure/cost controls and full workflow release gate

1. **Priority / phase:** P0, Phase 7.
2. **Business objective / user story:** Validate safe, useful AI behavior and preserve the complete product when AI fails.
3. **Scope / non-scope:** Evaluation on verified examples, confidence calibration, quality/error states, retries/timeouts, cost monitoring/limits, abuse/rate controls, AI security review and final end-to-end workflow. No launch threshold invented by engineering.
4. **Dependencies:** S29–S33.
5. **Likely files:** Evaluation suite, monitoring/config, end-to-end tests, security and deployment docs.
6. **Backend/API:** Operational limits and visible failure state. **Database:** Retention/cost metadata only as approved. **Frontend:** Retry/unavailable and review guidance.
7. **Permissions/security:** Final privacy/security review; provider unavailable behavior; no auto-approval. **Errors/edges:** Prompt injection in source text, hallucinations, malformed output, outage, budget exhaustion.
8. **Tests:** AI-specific deterministic evaluation and failure cases plus full workflow regression; commands from S03.
9. **Acceptance:** Measured quality meets explicitly approved criteria; no unsupported result is treated as verified; users can complete non-AI workflows during provider failure.
10. **Definition of done:** UAT, security acceptance, deployment readiness and documentation approved; no remaining release blocker.
11. **Effort / uncertainty / external dependency:** 2–5 days; high uncertainty; labeled evaluation data, security review and business sign-off required.

## F. Daily execution protocol

For each implementation session, Codex must:

1. Read current repository instructions and this `SLICES.md`.
2. Select the earliest unfinished slice whose dependencies are complete and whose approval gates are satisfied.
3. Inspect current repository state and relevant existing code; confirm this plan still matches reality.
4. Tell the user the selected slice, scope, dependencies, expected files/changes and known decisions.
5. Implement only that slice.
6. Add or update tests for its behavior.
7. Run the exact relevant quality checks documented by the repository (establish them in S03 if still unknown).
8. Review the diff for unrelated changes, permission gaps, sensitive-data handling, and regressions.
9. Report actual results, failures and unresolved risks; never claim an unrun check passed.
10. Update the progress table only with verified outcomes and the actual test status.
11. Stop after the slice; do not automatically begin the next one. Report blockers requiring business decisions or external approval.

A slice is complete only when observable acceptance criteria and applicable checks pass, or an explicit exception is approved and recorded. Code written alone is not completion. Keep changes reviewable and recoverable.

## G. Progress tracking

All implementation slices start `NOT STARTED`; S00 is planning work completed for this baseline and S01 is DONE at the proposal-principle level. “Acceptance” and “Tests” remain `NOT RUN` until verified. Detailed policy questions remain open as gates for their dependent slices. Dependencies refer to slice IDs above.

| ID | Slice | Status | Dependencies | Acceptance | Tests | Notes / blockers |
|---|---|---|---|---|---|---|
| S00 | Repository and requirement baseline | DONE | — | VERIFIED | N/A | Confirmed only README and Git metadata; see B. |
| S01 | Business and architecture approval gate | DONE | S00 | VERIFIED | N/A | Requester approved proposal principles on 2026-10-19; role-specific details remain gated in H. |
| S02 | Approved application skeleton and configuration | DONE | S01 | VERIFIED | PASS | Backend tests (2 passed), frontend production build, Docker image builds, Compose startup, healthy PostgreSQL, and `/api/health/` HTTP 200 with `{"status":"ok"}` verified. Initial Docker content-store/RWLayer errors cleared after builder-cache cleanup and container recreation. Removed accidental zero-byte files from the S02 commit. |
| S03 | Database, migration, test and CI conventions | DONE | S02 | VERIFIED | PASS | Added empty reversible core migration, isolated PostgreSQL test DB guard and test, Ruff/mypy/TypeScript commands, documented local workflow, and least-privilege GitHub Actions checks using ephemeral PostgreSQL 17. Locally verified migration apply/reverse/reapply, backend check, 3 backend tests, Ruff, mypy, frontend typecheck/build. GitHub Actions itself will run on push/PR. |
| S04 | Authentication, roles and object-permission foundation | DONE | S01–S03 | VERIFIED | PASS | Django session sign-in/out, explicit role provisioning, deny-by-default role/object/queryset gates; 10 backend tests, Django check, migration check, Ruff, mypy, and frontend production build passed. No external identity provider configured; organizational provider decision remains open under D01. |
| S05 | Shared API and user-interface patterns | DONE | S02–S04 | VERIFIED | PASS | Added documented API error and pagination contracts; typed CSRF-aware API client, accessible shared shell/form/table/page-state components; 8 frontend and 11 backend tests, build, lint, typing, and migration checks passed. |
| S06 | Company and lead data model | DONE | S03–S04, S01 | VERIFIED | PASS | Company/Lead schema, serializers, normalized lookup fields, approved minimum-intake and stage constraints, owner/stage references, and justified indexes. Applied migration 0003 locally; 19 backend tests, Django check, migration check, Ruff and mypy passed. S07 records email/phone intake formats; domain uniqueness is not assumed and qualification decisions remain separate for S16. |
| S07 | Manual lead create, edit and validation | DONE | S05–S06 | VERIFIED | PASS | Authenticated manual lead/company create and lead edit, server validation, normalization and source attribution; owner/stage remain read-only. 26 backend tests and frontend tests/build pass. |
| S08 | Lead list, search and filters | DONE | S04–S07 | VERIFIED | PASS | Paginated list, identifier search, stage/owner/company/industry/source/location/date filters. D08 scope enforced consistently on list and detail. 35 backend tests (including EXPLAIN ANALYZE with 5,000 synthetic leads), 12 frontend tests/build, Django checks, migration check, Ruff and mypy pass. |
| S09 | Deterministic duplicate review and safe resolution | IN PROGRESS | S04, S06–S08 | NOT RUN | NOT RUN | Candidate review and link/not-duplicate decisions implemented; merge remains disabled pending survivor/recovery policy. Checks not yet run. |
| S10 | CSV/XLSX imports and import reporting | IN PROGRESS | S06–S09 | NOT RUN | NOT RUN | Admin-only CSV/XLSX mapping, preview, validation, duplicate skipping, row reports, idempotent commit, and import history implemented. Limits: 5 MB, 5,000 non-empty rows, 40 columns. Uploaded contents are parsed in memory and discarded; reports retain no raw row values. Checks not yet run. |
| S11 | Assignment and ownership history | IN PROGRESS | S04, S06–S08 | NOT RUN | NOT RUN | Admin/manager assign-at-creation, reassign and unassign UI; active-caller choices; expected-owner concurrency guard; transactional append-only history with reason/actor/time; post-commit `assignment_committed` hook for S15. No team model exists, so assignment follows the approved global visibility policy. Checks not yet run. |
| S12 | Lifecycle transitions and stage history | IN PROGRESS | S04, S06–S08 | NOT RUN | NOT RUN | D05 approved 2026-10-26: managers/admins may move to any defined stage with a reason; no additional data gates. Transactional expected-stage guard, append-only actor/time/reason history, role-restricted UI/API implemented. Focused tests not run. |
| S13 | Calls, notes and activity history | DONE | S04–S08 | VERIFIED | PASS | D10 approved 2026-10-26: Interested/Follow-up/Not Interested only; caller notes follow assigned-lead visibility; managers/admins see all; researchers denied; original notes immutable and corrections append-only. Call log, scheduled/completed/cancelled state, disposition audit events, note corrections, scoped APIs and paginated lead timeline implemented. 43 backend tests pass, including caller/manager/admin/researcher permission cases, immutable corrections, actor/time/disposition history and no automatic lifecycle transition; frontend build, Django checks, Ruff and migration check pass. |
| S14 | Follow-up scheduling and overdue state | DONE | S11, S13 | VERIFIED | PASS | D09 approved 2026-10-26: browser-local entry/display with UTC storage; assigned lead follow-ups track the caller owner; unassigned leads use manager/admin assignees; pending follow-ups transfer with reassignment while terminal items stay unchanged; overdue is derived; no reminders/escalation in S14. API, immutable event history, DST-aware form, overdue state, assignment transfers and role-scoped detail panel implemented. 48 backend tests pass; frontend production build passes. |
| S15 | In-platform notifications | DONE | S11, S14 | VERIFIED | PASS | Recipient-only inbox with unread count/read state, idempotent assignment/follow-up notices, and overdue notices materialized on inbox access; generic summaries omit lead contact details. Backend access checks, event wiring, migration and inbox UI implemented. No email/SMS/telephony/external delivery. 51 backend tests pass; frontend build, Django checks and Ruff pass. |
| S16 | Human qualification and handoff readiness | DONE | S12–S13 | VERIFIED | PASS | D06 default approved 2026-10-26: manager/admin-only Qualified or Not Qualified decision, required free-text reason and evidence reference, no fixed thresholds or second approval. Append-only decision history, withdrawal, stale-update protection, assigned-caller read access and server permission tests implemented. Qualification does not change lifecycle stage. Handoff readiness is exposed separately as Not assessed until the Sales checklist in D07 is approved. 55 backend tests pass; frontend build, Django checks and Ruff pass. |
| S17 | Manual social profile references | DONE | S04, S06–S08 | VERIFIED | PASS | D11 platform rule approved 2026-10-26: LinkedIn, Instagram and Facebook only, HTTPS official domains, manual entry and no fetching. Lead-scoped add/list/correction APIs and UI; URL host/scheme validation, canonical duplicate check, unverified status, source, actor/time and append-only correction history implemented. Uses existing lead visibility rules; 60 backend tests pass, frontend build, Django checks, Ruff and migration checks pass. Reviewer/verification authority remains for S18. |
| S18 | Profile verification workflow | NOT STARTED | S04, S17 | NOT RUN | NOT RUN | Review/high-value policy. |
| S19 | Research provenance and manual research | NOT STARTED | S04, S06, S17–S18 | NOT RUN | NOT RUN | Source/retention policy. |
| S20 | Complete lead profile and operational history | NOT STARTED | S07–S19 | NOT RUN | NOT RUN | Dependent workflow slices. |
| S21 | Audit event coverage | NOT STARTED | S04, S07, S09–S20 | NOT RUN | NOT RUN | Audit policy. |
| S22 | Confirmed booking outcomes | NOT STARTED | S06, S16, S21 | NOT RUN | NOT RUN | Attribution rules. |
| S23 | KPI definitions and dashboards | NOT STARTED | S08, S11–S16, S18, S22 | NOT RUN | NOT RUN | Cohort definitions. |
| S24 | Secure exports | NOT STARTED | S04, S08, S21, S23 | NOT RUN | NOT RUN | Field/role policy. |
| S25 | Archive, retention, deletion and recovery | NOT STARTED | S21–S24 | NOT RUN | NOT RUN | Privacy/security approval. |
| S26 | Configurable fields and vocabularies | NOT STARTED | S06–S10, S23 | NOT RUN | NOT RUN | Justification/field owners. |
| S27 | Integration and provenance foundation | NOT STARTED | S04, S19, S21, S25 | NOT RUN | NOT RUN | Must name approved source. |
| S28 | First approved non-AI connector | NOT STARTED | S27 | NOT RUN | NOT RUN | Conditional on provider approval. |
| S29 | Non-AI end-to-end readiness | NOT STARTED | S07–S28 (S28 optional) | NOT RUN | NOT RUN | UAT/security/deploy access. |
| S30 | AI provider boundary and governance | NOT STARTED | S19, S21, S25, S27, S29 | NOT RUN | NOT RUN | AI provider/policy approval. |
| S31 | AI profile match suggestions | NOT STARTED | S18–S19, S27, S30 | NOT RUN | NOT RUN | Sources and verified examples. |
| S32 | Evidence-based AI business insights | NOT STARTED | S16, S19–S20, S25, S30 | NOT RUN | NOT RUN | Evaluation and data approval. |
| S33 | AI history and reviewer feedback | NOT STARTED | S21, S25, S30–S32 | NOT RUN | NOT RUN | Version/retention policy. |
| S34 | AI evaluation and full release gate | NOT STARTED | S29–S33 | NOT RUN | NOT RUN | UAT/security/business approval. |

Approval-dependent decisions are listed separately in H. A blocked conditional integration does not block manual non-AI workflow acceptance if S29 explicitly records the omission and the business approves that MVP boundary.

## H. Business decisions and open questions

The requester approved the S01 proposal principles on 2026-10-19. The remaining questions below are detailed policies or external approvals that the S01 packet explicitly left open; they must be resolved before the listed dependent slices implement them. Product/business means the FM Global Logistics business owner; security/privacy means the designated internal owner or counsel.

| ID | Question and why it matters | Recommended default for approval | Approver | Dependent slices |
|---|---|---|---|---|
| D01 | The candidate stack is approved if no organizational standard supersedes it. Which hosting and identity source will be used, and are there existing organizational standards to honor? | Use the approved modular Django/DRF + PostgreSQL + React/TypeScript/Vite direction; confirm hosting/identity before configuring them. | Technical lead/security | S02–S04, S27–S34 |
| D02 | Which formats and detailed normalization rules apply at lead creation/import? | The minimum is approved: contact name plus at least one of business email, phone, or company; other fields remain optional. S06 normalization: trim/collapse and casefold names, trim/casefold email, remove common phone display separators while retaining `+`, and lowercase domain hostnames. S07 uses Django email and URL validation and permits phone digits plus an optional leading `+` and common spaces/parentheses/period/hyphen separators. Revisit accepted formats before imports. | Sales/product | S06–S10, S26 |
| D03 | How are companies identified, and can domains be shared across subsidiaries? | Do not enforce global domain uniqueness until ownership/subsidiary rules are defined. | Sales/data owner | S06, S09–S10 |
| D04 | Which normalized identifiers and thresholds create duplicate candidates, and who may link/merge? | Exact email/phone strongest; domain plus name is review-only; name/company alone never auto-merge. Merge disabled until survivor and recovery rules approved. | Data owner/manager | S09–S10, S21 |
| D05 | What transition gates, override/reopen rules, and role permissions apply? | Requested lifecycle stages and separation from call disposition are approved; operations must define the detailed transition table before implementation. | Operations | S12–S16 |
| D06 | What qualification criteria, evidence, rejection reasons, thresholds and manager approvals apply? | Approved by requester 2026-10-26: an admin/manager records Qualified or Not Qualified with a required free-text reason and evidence/source reference; no fixed numeric thresholds, AI decision or second approval. Decisions may be withdrawn with a reason and remain in history. | Sales leadership (requester approval in chat) | S16, S23, S30–S34 |
| D07 | When is a qualified lead ready for handoff, and what must sales receive? | Separate handoff-ready state with checklist approved by Sales. | Sales leadership | S16, S20, S23 |
| D08 | Which assignment visibility/team rules and future assignment strategies are needed? | Manual admin/manager assignment first; retain history; no round-robin until requirements exist. Visibility approved by requester on 2026-10-26: admins/managers see all leads, callers see only assigned leads, unassigned leads are admin/manager only, researchers cannot access lead records. | Operations | S04, S08, S11, S15 |
| D09 | Which assignment/follow-up notifications, escalation timing and timezone apply? | Approved by requester 2026-10-26 for S14: enter/display in browser local timezone and store UTC; assigned follow-ups stay with the lead's caller owner; unassigned follow-ups belong to an authorized manager/admin; pending follow-ups transfer on lead reassignment with prior assignee history preserved; completed/cancelled follow-ups stay unchanged; overdue is scheduled UTC time passed while pending; support scheduled/completed/cancelled plus reschedule history; no S14 reminder, notification or escalation. S15 implements an in-app inbox only: notify newly assigned callers and relevant follow-up assignees/creators, materialize overdue notices when inbox is opened, restrict reads to each recipient, and omit external delivery/escalation. | Operations/IT (requester approval in chat) | S11, S14–S15 |
| D10 | Which call dispositions, note edit/correction policy and sensitive-note visibility apply? | Approved by requester 2026-10-26: exactly Interested, Follow-up, Not Interested; callers read/write call notes only for assigned leads; managers/admins for all leads; researchers denied; saved notes immutable and corrections append-only with actor/time; audit call disposition and corrections; avoid unnecessary sensitive personal details. Existing lead-access policy unchanged. | Operations/privacy (requester approval in chat) | S13–S14, S20–S21 |
| D11 | Which social platforms are allowed and who verifies matches or requires manager review? | Approved by requester 2026-10-26 for S17: LinkedIn, Instagram and Facebook only; HTTPS on the platform's official domain/subdomains; manually supplied links only and never fetched by the server. S18 reviewer/manager authority still needs approval. | Research lead/privacy (platform rule approved in chat) | S17–S19, S31 |
| D12 | Which public/business sources and collection methods are permitted, and under what provider terms? | Manual research first, no scraping assumption, and no bulk raw social storage are approved; each automated source still needs separate approval. | Legal/privacy/data owner | S19, S27–S32 |
| D13 | What retention periods apply to leads, notes, imports, research, profile data, audit and future AI output? | Archive by default and no permanent deletion or provider integration before policy approval are approved; set exact retention periods before dependent work. | Privacy/legal/records owner | S10, S19, S21, S25, S27, S33 |
| D14 | Which optional/custom fields are actually needed and how must they be filtered/reported? | Stable relational columns/lookups first; typed extension only where justified; avoid general builder. | Product/data owner | S06, S23, S26 |
| D15 | How are campaigns and booking attribution defined; can one lead have multiple bookings and how are cancellations/reopens handled? | Preserve original lead attribution and full outcome history; define cohort rules before KPI release. | Sales/finance | S22–S23 |
| D16 | Which exports, fields, roles, size limits and external sharing are approved? | Explicit field/role allowlist, audited export, formula-safe CSV/XLSX. | Security/business owner | S24–S25 |
| D17 | Which AI provider/data, model, confidence criteria, evaluation set, cost cap, reviewer policy and retention are approved? | AI disabled by default until evidence-based evaluation; no fixed confidence threshold without measured examples; no auto-verification/qualification. | Business, privacy, security | S30–S34 |
| D18 | What backup, restore objectives, monitoring and incident ownership are required for production? | Define RPO/RTO and test restore before production readiness; avoid promising availability before hosting is chosen. | IT/operations | S03, S25, S29, S34 |
| D19 | What is the MVP boundary if no non-AI provider is approved or available? | Manual research/import and a useful non-AI workflow are approved as the baseline; S28 remains conditional on an individually approved provider. | Product/business | S27–S29 |

## I. Milestones and planning estimate

The brief's ten weeks is a planning hypothesis, not a committed delivery date. With one developer, one working day per ordinary slice, there are 35 slices including discovery/approval work, several 2–4 day slices, interruptions, business review and external approvals. The sequence below is therefore a rough range; it may exceed ten calendar weeks.

| Milestone | Slice range | Planning estimate | Exit evidence / main dependency |
|---|---|---:|---|
| Requirements and architecture approval | S00–S01 | 2–5 working days plus review time | Scope, stack, owners and gating decisions recorded |
| Foundations | S02–S05 | 4–6 working days | App setup, DB/test conventions, auth and shared patterns |
| Core lead management | S06–S10 | 5–7 working days | Create/edit/search/dedupe/import flow accepted |
| Ownership and operations | S11–S16 | 6–8 working days | Assignment, lifecycle, activity, follow-up and human qualification |
| Data and profile workflows | S17–S20 | 4–6 working days | Manual references, verified review, provenance and complete lead view |
| Governance, booking and reporting | S21–S26 | 7–10 working days | Audit, booking, KPIs, exports, retention and approved field strategy |
| Integrations and non-AI readiness | S27–S29 | 4–8 working days, plus provider/UAT wait | Approved source boundary and end-to-end non-AI acceptance |
| AI implementation | S30–S33 | 6–11 working days | Optional provider, suggestions, insights, history, evaluation data |
| Security review, UAT and deployment readiness | S34 plus findings | 3–7 working days plus remediation | Business/security sign-off, recovery/runbook and release decision |

Main schedule risks are unresolved field/qualification/retention decisions, identity and hosting approvals, source-provider terms and credentials, evaluation examples, report cohort definitions, security findings, and availability of callers/researchers for user acceptance. The plan deliberately places AI work after S29; if non-AI data provenance, permissions, manual verification and audit are incomplete, AI slices must wait. Milestones can be shortened only by reducing approved scope or adding capacity without skipping acceptance and security checks.
