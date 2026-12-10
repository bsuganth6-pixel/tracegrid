# TRACEGRID Testing Strategy

> Realigned 2026-12-10 to implemented models (`app.models`: User/Role/Permission, Investigation/Member, Complaint/Row/ImportJob, Indicator, Correlation/MatchRule, EnrichmentJob/Result, Evidence, RiskScore/Signal/Explanation, ReviewDecision, NoticeDraft/Template; Monitoring/Audit planned). Earlier tenant/case/assessment examples superseded. No test suite exists yet — this is the target strategy; Phase 0/1 of DEVELOPMENT_ROADMAP adds the harness.

## Principles
Evidence-first (`No Fake Completion` applies to tests too: green = real DB/Redis/MinIO behaviour), risk-score determinism is a hard invariant, human-in-the-loop gates tested as authz, local-first (no test may call public LLM APIs; Ollama mocked or local), everything untrusted (uploads, URLs, provider responses, LLM output) fuzzed/validated.

## Pyramid & Tooling
- **Unit (~60%)** — pure services: normalisation, extraction regexes, scoring math, permission checks, hash chaining. pytest, no DB (factories/`SimpleNamespace`), Hypothesis for parsers/normalisers.
- **Integration (~25%)** — FastAPI TestClient/httpx ASGITransport + real Postgres/Redis/MinIO via testcontainers (or compose services), Alembic-migrated schema. DB sessions rolled back per test.
- **Contract/API (~10%)** — OpenAPI schema snapshot vs API_SPECIFICATION.md; Pydantic response validation (secret fields never serialised).
- **E2E (~5%)** — Playwright critical journeys only. k6 for load. `bandit`/`pip-audit` security gates in CI.

Layout: `backend/tests/unit|integration|e2e|fixtures|golden/`, frontend `*.test.tsx` (Vitest) + Playwright `e2e/`. CI (GitHub Actions): lint (ruff/mypy strict), unit, integration (services), contract snapshot, security scan, coverage gate ≥85% services / ≥70% overall, build images.

## Fixtures (replace tenant/case fixtures)
```python
@pytest.fixture
def analyst(db_session):  # User(email, username, hashed_password) + Role(code=analyst) via UserRole, Permission codes
@pytest.fixture
def investigation(db_session, analyst):  # Investigation(title, owner_id=analyst.id, status=active) + InvestigationMember(owner)
@pytest.fixture
def complaint(db_session, analyst, investigation):  # reference_number unique, 3 ComplaintRows (UPI, URL, phone)
@pytest.fixture
def indicator(...):  # type=upi, normalized_value canonicalised
```
Factories in `tests/factories.py` (factory_boy/SQLAlchemy); golden files in `tests/golden/` (NCRP sample CSV/JSON, extraction expectations, scoring cases) version-controlled, checksums asserted.

## Unit Test Matrix (by service)
| Area | Cases |
|---|---|
| Indicator normalisation | URL canonicalisation (scheme/host case, trailing slash, default ports, tracking params), domain IDNA + public-suffix (e.g. `evil.co.uk` registrable domain), UPI handle regex, phone E.164, IP v4/v6, email; idempotent (normalize(normalize(x))==normalize(x)) |
| Extraction | Golden complaint text → exact indicator set; emails/quoted-printable, defanged `hxxp[://]` handling; no extraction from binary garbage; provenance fields set |
| Fraud categorisation | Rule hits deterministic; LLM suggestion never auto-confirms; low-confidence → human queue |
| Correlation scoring | Exact URL=1.0; look-alike domain edit-distance thresholds; temporal window edges; rule `min_confidence` filtering; self-correlation rejected |
| Risk scoring | Golden cases: empty→`none/0`, single critical signal band math, weights renormalise, freshness decay, reliability adjustment, band boundaries (use `>=` spec'd edges), reproducibility (same inputs ⇒ identical score+explanations), confidence ≠ score |
| RBAC | `has_permission` superuser bypass, expired `UserRole` denied, viewer cannot PATCH investigation, permission code chains |
| Evidence integrity | SHA-256 of known bytes; verify detects 1-byte tamper → `tampered`; storage key derived from hash |
| Audit chain (planned) | genesis prev_hash, sequential verification, tampered entry detected, out-of-order rejected |
| Notice rendering | Template variable substitution escapes HTML; missing variable → validation error, never literal `{var}` sent |
| CSV/XLSX export | Formula injection: cells starting `=,+,-,@,\t,\r` escaped |

## Integration Tests
- **Auth:** login (argon2/bcrypt verify), lockout after N failures (`locked_until`), refresh rotation + reuse detection, logout revocation, MFA TOTP enrol/verify/recovery, password reset single-use/expiry.
- **Investigations:** CRUD + membership authz (owner/admin/analyst/viewer), status/priority transitions, soft-delete hidden from lists, restore (admin).
- **Complaints/import:** multipart NCRP upload → 202 ImportJob → rows persisted, duplicate `reference_number`→409, row-level errors in `error_log` with `partial` status, oversize/bad-MIME/zip-bomb rejected, SHA-256 stored, job counters reconcile (`processed=success+failed`).
- **Indicators:** create→normalised dedup 409/return-existing, filters by type/status/investigation, expiry.
- **Evidence:** upload→MinIO object exists→download bytes equal→verify passes→tamper MinIO object→verify `failed/tampered`; batch collector endpoint auth.
- **Enrichment:** mocked providers (respx) success/partial/rate-limited/not-found mapping, credits/duration recorded; provider exception → job `partial`, result `failed` with error, others succeed.
- **Reviews/notices:** decide requires reviewer/admin permission; notice cannot send before `approved`; approved→sent records tracking via worker task (eager mode in tests).
- **Isolation:** user A (non-member) cannot read investigation B's complaints/evidence/risk (403/404 per spec); viewer read-only enforced on writes.
- **Celery:** tasks run eager + real-broker smoke in compose; failed task retries/dead-letter visible in job status.
- **Audit:** every mutating endpoint emits ≥1 audit entry with actor/subject; chain verifies over range.

## API/Contract Tests
OpenAPI snapshot diff in CI (fail on undocumented drift); each endpoint: happy path, 401 no token, 403 wrong permission, 404 unknown id, 422 bad payload (Pydantic field errors), 409 conflicts, pagination meta (`page/page_size/total_*`), filtering/sorting per spec. Idempotency-Key replay returns same result without duplicate rows.

## E2E (Playwright, ≤8 journeys)
1. Login+MFA → dashboard shows real counts. 2. Create investigation → add member. 3. Import sample NCRP → job completes → rows visible. 4. Extract indicators → confirm one → correlation graph renders (Cytoscape node count). 5. Enrich indicator (mock provider in test env) → results panel. 6. Upload evidence → verify badge. 7. Calculate risk → explanations visible → reviewer approves via ReviewDecision. 8. Draft notice from template → approve → send (sandbox channel) → tracking shown. No journey may pass on mocked API responses.

## Security Tests
STRIDE-mapped (THREAT_MODEL.md): unauthenticated access, token tamper/expiry, privilege escalation via role assignment, SQLi in filter params (parameterised queries), XSS in complaint text/notice body rendered in UI, SSRF/DNS-rebinding against capture/enrichment URLs (private-IP blocklist), path traversal in upload filenames, malicious archive limits, rate-limit on login/upload, secret leakage in logs/responses (grep guard), audit-log tamper detection.

## Performance & Chaos
k6: list endpoints p95 <200ms at 20-concurrency; import 10k rows completes with progress (no timeout masking), enrichment fan-out respects provider rate limits. Chaos (compose): kill worker mid-import → job resumes/retries without duplicate rows; Redis down → API degrades to 503 (not silent success); provider 500s → partial results; Postgres restart → health recovery. Scoring determinism under concurrency: parallel calculations for same inputs yield identical scores.

## Frontend Tests
Vitest + Testing Library: forms (Zod errors), permission-gated buttons hidden/disabled for viewers, TanStack Query cache invalidation after mutations, graph renders from API fixture (never hard-coded nodes). Playwright covers golden paths above with testcontainers-backed API.

## LLM/Ollama Tests
Mock Ollama transport in unit/integration; assert structured-output schema validation, timeout→deterministic-rule fallback, prompt-injection payload in complaint text cannot change extraction schema or trigger tool calls, no egress to non-local hosts (assert base URL config in tests).

## Exit Gates (per PR)
Unit+integration green, coverage thresholds, OpenAPI snapshot unchanged-or-reviewed, Alembic migration applies+reverts on empty DB, security scans clean (critical), golden scoring/extraction regressions pass. Release additionally: E2E journeys, load smoke, restore drill.
