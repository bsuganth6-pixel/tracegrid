# TRACEGRID Development Roadmap

> Realigned 2026-12-10 to the implemented models (`investigations/complaints/indicators/correlations/enrichment/evidence/risk_scores/reviews/notices` + RBAC users). Earlier tenant/case/assessment/workflow phases superseded. Principles: evidence-first, human-in-the-loop, local-first (Ollama only), deterministic risk scoring, no fake completion (a button/API must do the real thing), production engineering (strict schemas, migrations, tests, structured logs).

## Current State (audited)

**Done:** models (12 files, see DATABASE_DESIGN.md), `config.py` (Pydantic Settings), `database.py` (async SQLAlchemy), multi-stage Dockerfile, docker-compose (postgres/redis/minio/ollama/backend/workers/nginx), `init-db.sql`, frontend scaffold (Next.js 14, TS strict, Tailwind, package.json), docs (ARCHITECTURE, SYSTEM_DESIGN, SECURITY, THREAT_MODEL, DATABASE_DESIGN, API_SPECIFICATION, TESTING_STRATEGY).

**Broken/missing — in dependency order:**
1. ~~`app/models/monitoring.py` + `audit.py`~~ **Done 2026-12-10** (incl. hash-chained append-only `AuditLog`; also fixed latent `Investigation.match_rules` mapper bug).
2. ~~`app/main.py`, API routes (`app/api/v1/`), Pydantic schemas (`app/schemas/`)~~ **Skeleton done 2026-12-10**: app factory, lifespan, CORS, request-id, RFC7807 handlers, structlog, `/health`+`/ready` (real DB check), `/metrics`, common pagination/problem schemas. Resource routers still to add per vertical slice.
3. AuthN/Z implementation (PASETO, RBAC checks, MFA) — models/methods exist (`User.has_permission`), no service.
4. Alembic migrations (initial migration from models; `init-db.sql` alone is not a migration path).
5. Celery app + tasks (ingestion, extraction, enrichment, scoring, monitoring, reporting).
6. Business services: indicator extraction/normalisation, correlation engine, enrichment connectors, risk scoring, evidence integrity, review/notice workflows, reporting.
7. Frontend application code (pages/components/hooks; only scaffold exists).
8. Tests + CI/CD (strategy in TESTING_STRATEGY.md).

## Phase 0 — Foundation repairs (Week 1)
- [x] Add `monitoring.py`/`audit.py`; verify `python -c "import app.models"` (tests/test_skeleton.py::test_all_mappers_configure).
- [ ] Alembic async setup + initial migration; `make migrate` in compose.
- [x] FastAPI skeleton: `main.py` factory, health/ready, structured logging (structlog), RFC7807 error handler, request-id middleware, CORS from settings. (Per-resource routers land with Phases 1–2 slices.)
- [x] Shared Pydantic schemas: pagination (`PaginatedResponse`) + RFC7807 `ProblemDetail`. (Per-resource schemas with their slices; never leak `hashed_password/mfa_secret`.)
- **Exit:** app boots in compose, `/health` green, OpenAPI matches API_SPECIFICATION.md skeletons for users/investigations.

## Phase 1 — Auth & RBAC (Weeks 1–2)
- [ ] PASETO v4 access/refresh (15 min / 30-day rotating), login lockout (`failed_login_attempts/locked_until`), password reset + email verification flows, TOTP MFA (WebAuthn later).
- [ ] Dependency `require_permission(code)`; seed roles/permissions (admin, analyst, reviewer, executive-equivalents mapped to Permission codes).
- [ ] Investigation membership enforcement (owner/admin/analyst/viewer) in services.
- **Exit:** login→MFA→refresh→logout works; permission matrix tests pass; audit `auth.*` events written.

## Phase 2 — Core CRUD (Weeks 2–4)
- [ ] Users/roles, investigations+members, complaints+rows, indicators, evidence (MinIO upload, SHA-256, verify, download), all soft-delete aware, per API_SPECIFICATION.md.
- [ ] Evidence integrity service (recompute hash); planned `evidence_versions` model if versioning required by reviewers.
- **Exit:** investigator can create investigation → add complaint (+rows) → upload evidence → verify, end-to-end via API tests.

## Phase 3 — NCRP ingestion + indicator extraction (Phases C–E, Weeks 4–6)
- [ ] Import pipeline: signature/MIME/extension/size/row limits, header recognition performed, row validation, duplicate detection, SHA-256 artifact preservation, ImportJob progress + error files; sync vs async Celery split.
- [ ] Deterministic extractor: URL/domain/handle/UPI/email/phone/IP/bank/crypto patterns → canonicalisation/normalisation (incl. public-suffix rules), provenance (`source/complaint_id/first_seen`), dedup on `(type, normalized_value)`.
- [ ] Fraud categorisation: deterministic rules + local model suggestion (Ollama) with confidence; **human confirmation** before confirmed. 21-category taxonomy is configuration (seed data + admin UI later), not hard-coded branches.
- **Exit:** sample NCRP file imports with row-level errors; ≥95% extraction precision on golden set; every indicator traceable to complaint row.

## Phase 4 — Correlation & enrichment (Phases F–G, Weeks 6–8)
- [ ] Correlation engine over MatchRules: exact → canonical URL → domain similarity/look-alike → handle/UPI → infrastructure → temporal; confidence/score persisted with `match_details`; review queue via `review_decisions(correlation_validation)`.
- [ ] Enrichment connectors (passive only): DNS (dnspython), RDAP/WHOIS, SSL cert, plus API-key providers (VirusTotal, Shodan, AbuseIPDB, urlscan, OTX, Hybrid Analysis, Safe Browsing) behind per-provider rate limits/credit tracking; partial failure explicit per result.
- [ ] Safe website capture (Phase H): allowlist, IP classification, DNS-rebinding defence, redirect validation, isolated disposable browser, screenshot+metadata stored as Evidence. Ships only behind feature flag with network-isolation tests.
- **Exit:** indicator → enrichment results + correlation graph data; provider outage degrades to partial, never fabricated data.

## Phase 5 — Risk scoring (Phase J, Weeks 8–9)
- [ ] Deterministic scoring service: signals (threat intel, reputation, behavioural, infrastructure…) weighted → severity/reliability/freshness adjustments → 0–100 + band (`critical/high/medium/low/info`) + confidence (separate) + `ScoreExplanation` per factor. Methodology versioned; factors/weights snapshotted per score.
- [ ] Golden-case regression: same inputs ⇒ byte-identical scores/explanations. No LLM in scoring path.
- **Exit:** scoring replay tests pass; explanations shown in API + UI.

## Phase 6 — Review, notices, monitoring, reporting (Phases K–N, Weeks 9–12)
- [ ] Review workspace service: aggregate subject context; decide/escalate/reassign; immutable decisions.
- [ ] Notices: templates, draft→pending_review→approved(sent only after approval)→sent via worker with tracking; formula-injection-safe exports.
- [ ] Monitoring: Celery-beat schedules per MonitoredIndicator → Observations → Alerts (DNS/cert/content change, new complaint association).
- [ ] Reports: PDF/CSV/XLSX from persisted data with source refs + timestamps; async generation.
- **Exit:** full loop complaint→indicator→correlation→enrichment→risk→review→notice→report auditable in AuditLog with hash-chain verification.

## Phase 7 — Frontend (parallel from Phase 2, Weeks 3–12)
Next.js 14 App Router, TanStack Query, Radix/shadcn, Cytoscape graph. Pages: login/MFA, dashboard (real persisted metrics only), investigations, complaint import (with job progress), indicator explorer + graph, evidence viewer, risk/review workspace, notices, monitoring/alerts, audit explorer (permission-gated). No dead buttons: every control wired to API or explicitly disabled with reason.

## Phase 8 — Hardening & release (Weeks 12–14)
- [ ] Alembic discipline, backup/restore drill (Postgres + MinIO), PgBouncer, rate limits, security headers, secret management (env/K8s secrets, never in repo).
- [ ] Observability: Prometheus metrics, JSON logs, alerting on queue depth/provider failure/audit-chain break.
- [ ] Load test ingestion/enrichment; chaos tests (provider down, Redis down, worker kill) per TESTING_STRATEGY.md.
- [ ] Kubernetes prod manifests (API ≥3 replicas, KEDA workers, PG primary+replicas, Redis Sentinel/Cluster, MinIO distributed) — compose remains dev path.
- **Exit:** restore drill + load + security review pass; runbook written.

## Risks / Open Decisions
- Missing `monitoring/audit` models block import — Phase 0 item 1, do not defer.
- JSON-as-Text columns: plan JSONB migration before large tenants (GIN search/partitioning in DATABASE_DESIGN.md).
- Polymorphic review subjects and risk-score XOR scope need service validation + CHECK constraints.
- External enrichment APIs need keys, budgets, and offline/air-gapped fallbacks (DNS/RDAP/SSL always available locally).
- Safe capture (Phase H) is highest-risk component: feature-flagged, isolated network, separate review before enabling.
