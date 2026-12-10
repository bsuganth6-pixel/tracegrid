# TRACEGRID API Specification

> Status: **Design target — not yet implemented.** Models exist in `backend/app/models/`; `app/main.py`, routes, schemas, Celery tasks and auth are pending (see DEVELOPMENT_ROADMAP.md). Endpoints below are the contract those implementations must satisfy. Where a model file is referenced in `models/__init__.py` but missing (`monitoring.py`, `audit.py`), endpoints are marked *(planned model)*.

## Overview

FastAPI REST API, OpenAPI 3.1, JSON. Modular event-driven monolith: synchronous REST + async Celery/Redis workers. Local-first (Ollama); no external LLM APIs. Human-in-the-loop: AI may extract/correlate/recommend; only authorised investigators approve operational decisions, risk approvals, and notices.

Base URLs: prod `https://api.tracegrid.example.com/api/v1`, dev `http://localhost:8000/api/v1`.

All resource bodies inherit `BaseModel` (`backend/app/models/base.py`): `id` (UUID), `created_at`, `updated_at`, `deleted_at`, `is_deleted`. Soft-deleted records excluded from list/get unless `?include_deleted=true` (admin only). JSON-valued columns (`metadata`, `tags`, `raw_data`, `factors`, `weights`, etc.) are stored as `Text` JSON in current models — schemas must parse/validate them as JSON, not pass raw strings.

## Authentication & Authorization

PASETO v4: access 15 min (`Authorization: Bearer`), refresh 30 days (rotating). RBAC+ABAC: `User.has_permission(code)` (`user.py:273`) — superuser bypass, else `UserRole→Role→RolePermission→Permission.code`. Investigation-scoped access via `InvestigationMember` roles `owner/admin/analyst/viewer`.

```
POST /auth/login            {email, password, mfa_code?} -> {access_token, refresh_token, expires_in, user}
POST /auth/mfa/challenge    {method: totp|webauthn}
POST /auth/mfa/verify       {code} | {credential}
POST /auth/refresh          {refresh_token}
POST /auth/logout           {revoke_all_devices}
POST /auth/register         (only if enabled)
POST /auth/password/reset   {email}
POST /auth/password/confirm {token, new_password}
```

Login success: `{access_token:"v4.public.*", refresh_token:"v4.local.*", token_type:"Bearer", expires_in:900, user:{id,email,username,full_name,is_mfa_enabled,roles:[codes],permissions:[codes]}}`. MFA required: `{mfa_required:true, mfa_challenge_token, mfa_methods:[...], expires_in:300}`. Account lockout fields on User: `failed_login_attempts`, `locked_until`, `last_login_at/ip` updated by auth service.

## Headers, Errors, Pagination

Request: `Authorization` (required except login/health), `X-Request-ID` (optional UUID), `Idempotency-Key` (required on POST/PUT/PATCH, ≤256 chars), `Content-Type: application/json|multipart/form-data`.
Response: `X-Request-ID`, `X-RateLimit-*`, `ETag` (GET), `Link` (pagination).

Errors RFC 7807: `{type,title,status,detail,instance,errors:[{field,code,message}],request_id}`. Codes: 401 `authentication-required`, 403 `authorization-failed`, 404 `not-found`, 409 `conflict`, 422 `validation-error`, 429 `rate-limited`, 500 `internal-error`, 503 `service-unavailable`.

Pagination: `?page=1&page_size=20` (max 100), `?sort=-created_at`, filters `filter[field]=v`, `[eq|ne|gt|gte|lt|lte|like|ilike|in|nin]`, `[null]=true|false`, `[between]=a,b`. Response `{data:[], meta:{page,page_size,total_pages,total_items,has_next,has_prev}, links:{first,prev,next,last}}`.

Rate limits: login/MFA 10/min, refresh 20/min, evidence upload 50/min, batch 10/min, read 1000/min, write 100/min, report 5/min, audit export 2/hr, WS 50/min.

## Users, Roles, Permissions — `user.py`

```
GET    /users                        ?filter[is_active]=true
GET    /users/me
PATCH  /users/me                     {full_name, avatar_url, phone, timezone, locale, password_current?, password_new?}
POST   /users                        (admin) {email, username, full_name, password|send_invite, role_codes[]}
GET    /users/{id}
PATCH  /users/{id}                   (self|admin)
DELETE /users/{id}                   (admin, soft-delete)
GET    /users/me/mfa
POST   /users/me/mfa/totp ; POST /users/me/mfa/totp/verify ; DELETE /users/me/mfa/totp
GET    /roles ; POST /roles (admin) ; PATCH /roles/{id}
GET    /permissions
POST   /users/{id}/roles {role_code, expires_at?} ; DELETE /users/{id}/roles/{role_id}
```

User fields: `email, username, full_name, avatar_url, phone, timezone, locale, is_active, is_verified, is_superuser, is_mfa_enabled`. Never return `hashed_password`, `mfa_secret`, `backup_codes`, tokens.

## Investigations — `investigation.py`

Status: `draft|active|on_hold|closed|archived`. Priority: `low|medium|high|critical`.

```
GET    /investigations?filter[status]=active&filter[owner_id]=me&sort=-priority,-created_at
POST   /investigations        {title, description?, priority?, owner_id?, tags?:[], metadata?, due_date?} (owner defaults to caller)
GET    /investigations/{id}
PATCH  /investigations/{id}   {title, description, status, priority, tags, metadata, due_date, started_at, closed_at}
DELETE /investigations/{id}   (soft-delete, owner/admin)
GET    /investigations/{id}/members
POST   /investigations/{id}/members          {user_id, role: owner|admin|analyst|viewer}
PATCH  /investigations/{id}/members/{member_id} {role}
DELETE /investigations/{id}/members/{member_id}
POST   /investigations/{id}/close {summary}  -> status=closed, closed_at=now
GET    /investigations/{id}/summary          (counts: complaints, indicators, evidence, correlations, open reviews, latest risk band)
GET    /investigations/{id}/{complaints|indicators|correlations|enrichment-jobs|evidence|risk-scores|review-decisions|notice-drafts|monitored-indicators}
```

Access: owner, members, or permission `investigation.read_all`. Viewers read-only.

## Complaints & Import — `complaint.py`

Status: `pending|processing|processed|failed|archived`. Source: `manual|email|api|web_form|import|webhook`.

```
GET    /complaints?filter[status]=&filter[assigned_to_id]=me&filter[investigation_id]=
POST   /complaints          {reference_number, title, description?, source?, source_id?, source_url?,
                             complainant_{name,email,phone,address}?, incident_date?, investigation_id?,
                             assigned_to_id?, raw_data?, tags?, metadata?}   (201; duplicate reference -> 409)
GET    /complaints/{id}
PATCH  /complaints/{id}     {status, assigned_to_id, investigation_id, title, description, tags, metadata}
DELETE /complaints/{id}     (soft-delete)
GET    /complaints/{id}/rows?page=&page_size=
POST   /complaints/{id}/extract-indicators   -> enqueues extraction; {job_id} ; human confirmation required before indicators confirmed
GET    /complaints/{id}/indicators ; GET /complaints/{id}/evidence
```

`ComplaintRow` fields (read via rows): `row_number, row_type, date, amount, currency, sender/recipient_{name,account,bank}, platform, handle, message_content, url, domain, ip_address, upi_id, phone_number, email, is_processed, extraction_errors`. Row create/update only via import pipeline initially.

### Import Jobs (NCRP ingestion, Phase C)
```
POST /imports                        multipart file + {name, import_type, mapping_config?, options?}
                                     -> validates signature/MIME/extension/size/row limits, SHA-256, preserves artifact in MinIO
                                       202 {job_id, status:pending}
GET  /imports ; GET /imports/{id}    {status: pending|running|completed|failed|partial, total/processed/successful/failed_rows, error_log, duration_seconds}
POST /imports/{id}/retry
DELETE /imports/{id}                 (soft-delete)
```
Pipeline: signature → MIME → size/row limits → structure/header recognition → row validation → duplicate detection → SHA-256 → artifact preservation → job status updates. No partial silent success: `partial` requires `error_log`/`error_file_path`.

## Indicators — `indicator.py`

Type: `url|domain|handle|upi|ip_address|email|phone|bank_account|crypto_address|file_hash|cve|malware_family|threat_actor|other`. Status: `active|inactive|blocked|whitelisted|expired`. Confidence: `low|medium|high|confirmed`.

```
GET    /indicators?filter[type]=url&filter[status]=active&filter[investigation_id]=&filter[confidence]=
POST   /indicators            {type, value, description?, status?, confidence?, source?, source_id?, source_url?, investigation_id?, complaint_id?, tags?, metadata?, first_seen?, last_seen?, expires_at?}
                                server computes normalized_value (canonicalisation); duplicate (type,normalized_value) -> 409 or return existing per ?on_conflict=return
GET    /indicators/{id}
PATCH  /indicators/{id}       {status, confidence, description, tags, metadata, expires_at}
DELETE /indicators/{id}       (soft-delete)
GET    /indicators/{id}/correlations ; GET /indicators/{id}/enrichment-results ; GET /indicators/{id}/evidence ; GET /indicators/{id}/risk-signals
POST   /indicators/{id}/monitor            (register for continuous monitoring, Phase M)
```

Extraction (Phase D): regex + deterministic normalisation + public-suffix handling + de-dup + provenance (`source`, `complaint_id`, `first/last_seen`). LLM may suggest; persistence requires validated format.

## Correlations — `correlation.py`

Type: `exact_match|fuzzy_match|pattern_match|temporal|geographic|behavioral|infrastructure|attribution|custom`. Status: `pending|processing|completed|failed|reviewed|dismissed`.

```
GET    /correlations?filter[type]=&filter[status]=&filter[indicator_id]=&filter[investigation_id]=
POST   /correlations          {indicator_id, related_indicator_id, type, confidence?, score?, investigation_id?, match_details?, evidence?, notes?}
GET    /correlations/{id}
PATCH  /correlations/{id}     {status, confidence, score, notes, reviewed_at?, reviewed_by_id?}  (review action)
DELETE /correlations/{id}     (soft-delete)
GET    /match-rules?filter[type]=&filter[is_active]=true
POST   /match-rules           (admin) {name, description?, type, config, conditions, min_confidence, min_score, investigation_id?, indicator_types?, priority}
PATCH  /match-rules/{id} ; DELETE /match-rules/{id}
POST   /match-rules/{id}/run  -> 202 {job_id}; updates total_matches, last_run_at/duration_ms
```

Phase F matching order: exact → canonical URL → domain similarity/look-alike → handle → UPI → infrastructure → temporal. Every correlation must carry `match_details` evidence; no fabricated links.

## Enrichment — `enrichment.py`

Provider: `whois|dns|shodan|virustotal|abuseipdb|urlscan|google_safe_browsing|alienvault_otx|hybrid_analysis|custom`. Job status: `pending|queued|running|completed|failed|partial|cancelled`. Result status: `success|failed|partial|rate_limited|not_found`.

```
GET    /enrichment-jobs?filter[status]=&filter[investigation_id]=
POST   /enrichment-jobs       {name, description?, providers:[], indicator_ids?:[], investigation_id?, options?} -> 202 {job_id}
GET    /enrichment-jobs/{id}
GET    /enrichment-jobs/{id}/results?filter[provider]=&filter[status]=
POST   /enrichment-jobs/{id}/cancel
DELETE /enrichment-jobs/{id}  (soft-delete)
GET    /indicators/{id}/enrichment-results
```

Phase G: passive-only connectors (DNS/RDAP/SSL/threat intel). Partial failure allowed but must be explicit per-result; provider metadata (`request_id, credits_used, duration_ms, requested_at, completed_at`) preserved. Safe website capture (Phase H) is a separate planned endpoint `POST /indicators/{id}/capture` — allowlist, IP classification, DNS-rebinding defence, redirect validation, isolated browser; result stored as Evidence `screenshot`, never executed in app network.

## Evidence — `evidence.py`

Type: `document|image|video|audio|screenshot|log_file|network_capture|memory_dump|disk_image|email|chat_log|transaction_record|whois_record|dns_record|ssl_certificate|malware_sample|source_code|configuration|other`. Verification: `unverified|pending|verified|failed|tampered|expired`.

```
GET    /evidence?filter[type]=&filter[verification_status]=&filter[investigation_id]=&filter[complaint_id]=&filter[indicator_id]=
POST   /evidence              multipart {file, title, description?, type, investigation_id?, complaint_id?, indicator_id?,
                                          collected_at?, collected_from?, collection_method?, tags?, metadata?}
                                server: SHA-256 (+MD5/SHA1), MinIO content-addressed storage, 201 {id, file_hash_sha256, verification_status:pending}
POST   /evidence/batch        collector token; {items:[{filename,mime_type,size_bytes,content_hash,source_type,source_reference,metadata}], callback_url?} -> 202 {batch_id}
GET    /evidence/{id}
GET    /evidence/{id}/download?inline=false   (presigned MinIO URL / stream; audit-logged)
GET    /evidence/{id}/metadata
POST   /evidence/{id}/verify  {verification_method, verification_notes?} -> verified|failed (recompute hash vs stored)
GET    /evidence/{id}/versions               (planned: EvidenceVersion model not yet in code — add before exposing)
POST   /evidence/{id}/link    {investigation_id?|complaint_id?|indicator_id?}  (prefer PATCH on evidence; link endpoint kept for compat)
DELETE /evidence/{id}         (soft-delete/archive; legal-hold check server-side)
```

Phase I: SHA-256, storage key, collector version, provenance, verification status, integrity service, tamper-evident audit. Content immutable: corrections create new Evidence/version, never overwrite.

## Risk Scoring — `risk.py`

Band: `critical|high|medium|low|info|none`. Signal type/severity enums per `RiskSignalType/RiskSignalSeverity`.

```
GET    /risk-scores?filter[band]=critical&filter[investigation_id]=&filter[indicator_id]=&sort=-score
POST   /risk-scores           {investigation_id?|indicator_id?, methodology?, methodology_version?} -> triggers deterministic calculation (sync for single indicator, 202+job for investigation)
GET    /risk-scores/{id}
GET    /risk-scores/{id}/signals
GET    /risk-scores/{id}/explanations
POST   /risk-scores/{id}/recalculate {force?}   (new row; never mutate prior score except valid_until)
```

Response: `{id, score:0-100, band, confidence, signals_count, max_signal_score, methodology, methodology_version, factors, weights, calculated_at, valid_until, investigation_id, indicator_id, signals:[...], explanations:[...]}`. Phase J: weighted signals → severity/reliability/freshness adjustments → band → explanation. Pure deterministic function of persisted inputs; **no LLM in scoring path**; risk ≠ confidence (separate fields). Every score reproducible from `factors+weights+signals`.

## Reviews — `review.py`

Type: `investigation_closure|indicator_validation|correlation_validation|evidence_acceptance|risk_score_approval|notice_issuance|escalation|custom`. Status: `pending|in_progress|approved|rejected|needs_more_info|escalated|cancelled`.

```
GET    /reviews?filter[type]=&filter[status]=pending&filter[assigned_to_id]=me&filter[investigation_id]=
POST   /reviews               {type, subject_type?, subject_id?, investigation_id?, assigned_to_id?, due_date?, metadata?}
GET    /reviews/{id}
POST   /reviews/{id}/start    (in_progress)
POST   /reviews/{id}/decide   {decision, rationale, conditions?} -> approved|rejected|needs_more_info; sets reviewer_id, decided_at
POST   /reviews/{id}/escalate {escalation_reason, assigned_to_id?} -> creates linked/escalated review
POST   /reviews/{id}/reassign {assigned_to_id}
```

Phase K workspace aggregates evidence+indicators+correlations+enrichment+risk for the subject. Decisions immutable; corrections create new review.

## Notices — `notice.py`

Type: `cease_and_desist|takedown_request|warning|information_request|legal_notice|compliance_notice|custom`. Status: `draft|pending_review|approved|rejected|sent|delivered|failed|archived`. Channel: `email|postal|api|portal|fax|in_person|other`.

```
GET    /notice-templates?filter[type]=&filter[is_active]=true
POST   /notice-templates      (admin) {name, description?, type, subject_template, body_template, variables?, is_active?}
GET    /notice-templates/{id} ; PATCH /notice-templates/{id} ; DELETE /notice-templates/{id}
GET    /notices?filter[status]=&filter[type]=&filter[investigation_id]=
POST   /notices               {title, type, subject, body, recipients:[], channels:[], template_id?, investigation_id?, reference_number?, attachments?, metadata?}
GET    /notices/{id}
PATCH  /notices/{id}          (draft only) {title, subject, body, recipients, channels, attachments}
POST   /notices/{id}/submit-review
POST   /notices/{id}/approve  {conditions?}     (human + legal; permission notice.approve)
POST   /notices/{id}/reject   {rationale}
POST   /notices/{id}/send     -> records sent_at, sent_by_id, tracking_id; actual dispatch via worker (no fake send)
```

Phase L: verified evidence → template → draft → evidence references → approval workflow. No auto-issuance.

## Monitoring & Audit *(planned models)*

`models/__init__.py` imports `MonitoredIndicator, Observation, Alert` from `monitoring.py` and `AuditLog` from `audit.py`, but those files do not exist yet — create them before implementing:

```
GET    /monitored-indicators ; POST /monitored-indicators {indicator_id, investigation_id?, schedule/options}
GET    /monitored-indicators/{id}/observations
GET    /alerts?filter[status]= ; POST /alerts/{id}/acknowledge {assigned_to_id?}
GET    /audit?filter[event_type]=&filter[actor_id]=&filter[created_at][gte]=  (permission audit.read)
GET    /audit/{id}
POST   /audit/verify {start_id?, end_id?}   (hash-chain verification, audit.verify)
POST   /audit/export {format: jsonl|csv, filters, delivery: download|email|s3}
```

Audit log: append-only, SHA-256 hash-chained (prev_hash, entry_hash), records ingestion/extraction/scoring/review/notice/monitoring events. No update/delete endpoints.

## Reports (Phase N)

```
GET  /reports/templates
POST /reports                 {investigation_id, template_code, format: pdf|csv|xlsx, risk_score_id?, options?} -> 202 {report_id}
GET  /reports/{id} ; GET /reports/{id}/download
```
Reports generated from persisted data only, with source references + timestamps; CSV/XLSX cells escaped against formula injection (`=,+,-,@` prefix). No report model exists yet — planned.

## Workflows / Tasks

No workflow/task models exist in current code (review decisions are the interim workflow). Planned, only after models are added:

```
GET/POST /workflows/definitions ; GET /workflows/instances ; POST /workflows/instances
GET  /tasks?filter[assignee_id]=me&filter[status]=
POST /tasks/{id}/claim ; POST /tasks/{id}/decision {decision, rationale} ; POST /tasks/{id}/reassign {assignee_id, reason}
GET/POST /tasks/{id}/comments ; GET /tasks/{id}/history
```
Until then, use `/reviews` for human-in-the-loop routing.

## Health, WebSocket, Integrations

```
GET /health   {status, version, checks:{database, redis, storage, ollama}}
GET /ready    200|503
GET /metrics  (Prometheus, internal only)
WS  /ws       Sec-WebSocket-Protocol: bearer.<token>; subscribe {type:"subscribe", channels:["investigations:{id}","tasks:me","alerts:me"]}
              events: investigation.updated, indicator.created, risk_score.calculated, review.decided, alert.created
POST /collectors/{collector_id}/evidence   (batch, collector credential) -> 202 {batch_id} -> callback on completion
POST /webhooks/siem {alert_id, evidence_refs[], signature} -> validated, enqueued; 200 {received:true}
```

## Versioning & SDKs

URL versioning `/api/v1/`; breaking changes → new major version, 12-month deprecation (`Sunset`/`Deprecation` headers). SDKs (Python/TypeScript/Go): planned, generated from OpenAPI.

---
*Document Version: 2.0 (realigned to implemented models) | Last Updated: 2026-12-10*
