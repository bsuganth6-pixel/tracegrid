# TRACEGRID Database Design

> Aligned to implemented SQLAlchemy models in `backend/app/models/` (PostgreSQL 16, SQLAlchemy 2.0 async). No `tenants`/`cases`/`assessments`/`risk_factors`/`workflows` tables exist in code — earlier drafts describing them were superseded. `models/__init__.py` imports `monitoring.py`/`audit.py` which **do not yet exist**; designs below are planned, marked accordingly.

## Conventions (all tables)

`BaseModel` (`base.py`): `id UUID PK default uuid4`, `created_at`/`updated_at` (timestamptz, server_default/onupdate `now()`), soft-delete: `deleted_at`, `is_deleted` (default false) + `is_active` property, `soft_delete()/restore()`. Queries must filter `is_deleted=false` (repository layer). JSON payloads (`metadata`, `tags`, `raw_data`, `factors`, `weights`, `config`, `providers`, `evidence`, …) are currently `Text` columns holding JSON — schemas parse them; a future migration should convert hot columns to `JSONB` with GIN indexes. Text `tags` likewise JSON-array text.

## ERD (implemented)

```mermaid
erDiagram
    USER ||--o{ USER_ROLE : has
    ROLE ||--o{ USER_ROLE : assigned
    ROLE ||--o{ ROLE_PERMISSION : grants
    PERMISSION ||--o{ ROLE_PERMISSION : granted_by
    USER ||--o{ INVESTIGATION : owns
    INVESTIGATION ||--o{ INVESTIGATION_MEMBER : has
    USER ||--o{ INVESTIGATION_MEMBER : joins
    INVESTIGATION ||--o{ COMPLAINT : contains
    USER ||--o{ COMPLAINT : creates_assigned
    COMPLAINT ||--o{ COMPLAINT_ROW : rows
    COMPLAINT ||--o{ INDICATOR : yields
    INVESTIGATION ||--o{ INDICATOR : contains
    INDICATOR ||--o{ CORRELATION : source
    INDICATOR ||--o{ CORRELATION : target
    MATCH_RULE ||--o{ CORRELATION : produces
    INVESTIGATION ||--o{ ENRICHMENT_JOB : runs
    ENRICHMENT_JOB ||--o{ ENRICHMENT_RESULT : yields
    INDICATOR ||--o{ ENRICHMENT_RESULT : enriched
    INVESTIGATION ||--o{ EVIDENCE : holds
    COMPLAINT ||--o{ EVIDENCE : backed_by
    INDICATOR ||--o{ EVIDENCE : supports
    INVESTIGATION ||--o{ RISK_SCORE : scored
    INDICATOR ||--o{ RISK_SCORE : scored
    RISK_SCORE ||--o{ RISK_SIGNAL : comprises
    RISK_SCORE ||--o{ SCORE_EXPLANATION : explained_by
    INDICATOR ||--o{ RISK_SIGNAL : contributes
    INVESTIGATION ||--o{ REVIEW_DECISION : reviewed
    REVIEW_DECISION ||--o{ REVIEW_DECISION : escalates_from
    NOTICE_TEMPLATE ||--o{ NOTICE_DRAFT : instantiated
    INVESTIGATION ||--o{ NOTICE_DRAFT : sent_for
```

## Tables by Model File

### `user.py` — `users`, `roles`, `permissions`, `user_roles`, `role_permissions`
Users: unique `email`, unique `username`, `hashed_password` (never exposed), `full_name, avatar_url, phone, timezone=UTC, locale=en`, auth `is_active, is_verified, is_superuser, is_mfa_enabled, mfa_secret, backup_codes`, security `last_login_at/ip, failed_login_attempts, locked_until, password_changed_at`, tokens `email_verification_*`, `password_reset_*`. Roles: unique `name/code`, `is_system, is_default, priority`. Permissions: unique `name/code`, `resource, action, is_system`. Join tables unique `(user_id,role_id)` / `(role_id,permission_id)`; `user_roles.expires_at` + `is_active` property for temporary elevation. Indexes: email/username/is_active/expiry.

### `investigation.py` — `investigations`, `investigation_members`
Investigations: `title, description, status(draft|active|on_hold|closed|archived), priority(low|medium|high|critical), owner_id FK users RESTRICT, started_at, closed_at, due_date, tags, metadata`. Indexes `(owner_id,status)`, `(status,priority)`, `due_date`. Members: unique `(investigation_id,user_id)`, `role(owner|admin|analyst|viewer)`, `invited_by_id`, `joined_at`, cascade delete.

### `complaint.py` — `complaints`, `complaint_rows`, `import_jobs`
Complaints: unique `reference_number`, `title, description, status(pending|processing|processed|failed|archived), source(manual|email|api|web_form|import|webhook), source_id, source_url`, complainant `name/email/phone/address`, FKs `investigation_id SET NULL`, `assigned_to_id SET NULL`, `created_by_id RESTRICT`, `incident_date, reported_at, processed_at, raw_data, tags, metadata`. Indexes `(status,source)`, `(investigation_id,status)`, `(assigned_to_id,status)`, `reported_at`, complainant_email/source_id.
Rows: unique `(complaint_id,row_number)` cascade; transaction/communication fields (`sender/recipient_*`, `amount, currency, platform, handle, message_content`) + digital indicators (`url, domain, ip_address, upi_id, phone_number, email`), `is_processed, processed_at, extraction_errors`.
ImportJobs: `name, status(pending|running|completed|failed|partial), file_name/size/type/path/hash(SHA-256), import_type, mapping_config, options, total/processed/successful/failed_rows, error_log, error_file_path, started_at, completed_at, duration_seconds, created_by_id`.

### `indicator.py` — `indicators`
`type(14 values: url,domain,handle,upi,ip_address,email,phone,bank_account,crypto_address,file_hash,cve,malware_family,threat_actor,other), value, normalized_value, status(active|inactive|blocked|whitelisted|expired), confidence(low|medium|high|confirmed), description, tags, metadata, source, source_id, source_url`, FKs `investigation_id/complaint_id SET NULL`, `created_by_id RESTRICT`, `first_seen, last_seen, expires_at`. Unique `(type, normalized_value)` — global de-dup across investigations (canonical IOC identity). Indexes `(type,status)`, `(investigation_id,type)`, `(complaint_id,type)`, `first/last_seen`, `expires_at`, `source`.

### `correlation.py` — `correlations`, `match_rules`
Correlations: `type(9 values), status(pending|processing|completed|failed|reviewed|dismissed), confidence float, score float`, `indicator_id` + `related_indicator_id` (both CASCADE, distinct sides), `investigation_id SET NULL, match_rule_id SET NULL, created_by_id SET NULL, match_details, evidence, notes, matched_at, reviewed_at, reviewed_by_id`. Unique `(indicator_id, related_indicator_id, type)`. Note: directed rows — `(A,B)` ≠ `(B,A)`; writers must canonicalise ordering or accept both in queries.
MatchRules: `name, description, type, is_active, priority, config, conditions` (JSON text), `min_confidence=0.5, min_score=0, investigation_id CASCADE nullable (null=global), indicator_types, created_by_id, total_matches, last_run_at, last_run_duration_ms`.

### `enrichment.py` — `enrichment_jobs`, `enrichment_results`
Jobs: `name, status(pending|queued|running|completed|failed|partial|cancelled), providers` JSON array (10 providers), `indicator_ids` JSON, `investigation_id SET NULL, options`, counters `total/processed/successful/failed_indicators`, timing, `error_log`, `created_by_id`. Results: unique `(job_id,indicator_id,provider)` cascade, `status(success|failed|partial|rate_limited|not_found)`, `data, raw_response, error, request_id, credits_used, duration_ms, requested_at, completed_at`.

### `evidence.py` — `evidence`
`title, description, type(19 values), verification_status(unverified|pending|verified|failed|tampered|expired)`, file: `file_name, file_size, mime_type, file_hash_sha256/md5/sha1, storage_path, storage_provider` (MinIO), custody: `collected_at, collected_by_id, collected_from, collection_method`, verification: `verified_at, verified_by_id, verification_method, verification_notes`, FKs `investigation_id/complaint_id/indicator_id SET NULL`, `created_by_id RESTRICT`, `tags, metadata`. Indexes per-FK+type, verification_status, sha256, collected_at. **Planned:** `evidence_versions` (immutable versioning/migration of content) — not in current model; add before claiming version endpoints.

### `risk.py` — `risk_scores`, `risk_signals`, `score_explanations`
Scores: `score float 0–100, band(critical|high|medium|low|info|none)`, scoped to `investigation_id` XOR `indicator_id` (both CASCADE nullable — enforce XOR in service/`CHECK` constraint, to add), `methodology, methodology_version, factors, weights` (JSON snapshots), `signals_count, max_signal_score, confidence`, `created_by_id SET NULL`, `calculated_at, valid_until`. Scores are immutable calculation records: recalculation inserts a new row (supersede via `valid_until`/latest `calculated_at` per scope), never updates in place.
Signals: `risk_score_id CASCADE, indicator_id SET NULL, type(13), severity(5), score, weight, source, provider, title, description, evidence, metadata`. Explanations: `risk_score_id CASCADE, factor, contribution, description, details`.

### `review.py` — `review_decisions`
`type(8: investigation_closure|indicator_validation|correlation_validation|evidence_acceptance|risk_score_approval|notice_issuance|escalation|custom), status(pending|in_progress|approved|rejected|needs_more_info|escalated|cancelled)`, subject `investigation_id CASCADE nullable, subject_type, subject_id` (polymorphic — no FK, validate in service), `decision, rationale, conditions`, `reviewer_id/assigned_to_id SET NULL`, `requested_at, started_at, decided_at, due_date`, self-FK `escalated_from_id, escalation_reason`, `metadata`. Indexes `(status,type)`, `(investigation_id,status)`, `(assigned_to_id,status)`, `due_date`.

### `notice.py` — `notice_templates`, `notice_drafts`
Templates: `name, description, type(7), subject_template, body_template, variables` (JSON schema), `is_active, is_system, version`, `created_by_id`. Drafts: `title, type, status(draft|pending_review|approved|rejected|sent|delivered|failed|archived), subject, body, attachments, recipients, channels` (JSON arrays), `template_id SET NULL, investigation_id SET NULL, reference_number`, tracking `sent_at, delivered_at, delivery_status, tracking_id`, `created_by_id RESTRICT, approved_by_id/sent_by_id SET NULL`, `metadata`.

### Planned — `monitoring.py`, `audit.py` (missing files; `__init__` already imports them, so package import currently fails)
- `monitored_indicators`: `indicator_id CASCADE FK, investigation_id, created_by_id, schedule/interval, options, is_active, last_checked_at, next_check_at`.
- `observations`: `monitored_indicator_id, checked_at, status, data` (JSON: DNS/cert/content diff), `changed bool`.
- `alerts`: `monitored_indicator_id?/observation_id?, investigation_id, status, severity, title, description, assigned_to_id, acknowledged_by_id/at`.
- `audit_log`: append-only `actor_id FK users SET NULL, event_type, subject_type/id, investigation_id?, metadata, prev_hash, entry_hash, created_at` (no updated_at/deletes). Hash = SHA-256(prev_hash‖canonical_json‖created_at). Partition monthly when volume warrants; verify chain via job.

Fix first: creating these two files (or removing imports) is a prerequisite for the app to import at all.

## Integrity Rules (enforce in service + constraints to add)
- FK delete behaviours already specified per column above; audit/review subject polymorphism validated in service.
- Unique constraints listed per table are the dedup contract (indicators, correlations, complaints.reference_number, users).
- `risk_scores` XOR scope CHECK; `correlation.indicator_id <> related_indicator_id` CHECK; score/confidence range CHECKs (0–100 / 0–1).
- Evidence hash uniqueness is **not** DB-unique currently (same artifact may support multiple investigations) — dedup at storage layer by SHA-256 key, track per-evidence rows.

## Migrations, Extensions, Indexing Notes
Alembic (async) is the migration path; `scripts/init-db.sql` installs extensions (`pgcrypto` for `gen_random_uuid`, optionally `pg_trgm` for fuzzy correlation, `btree_gin`). Full-text search over complaint text/message content: add `tsvector` generated column + GIN when search ships (not in current models). Partitioning: defer until `audit_log`/`complaint_rows` exceed ~10M rows; then monthly range partitions on `created_at`. Pooling: PgBouncer in prod; async engine pool sizing in `app/database.py`/`config.py`.

## Performance Targets
List endpoints paginated (default 20, max 100) with composite indexes above; indicator lookups by `(type, normalized_value)`; correlation traversal indexed by both indicator FKs + investigation; risk latest-per-scope via `(scope, calculated_at DESC)` index (add). Avoid N+1 via `selectinload` on complaint→rows, score→signals/explanations, job→results.
