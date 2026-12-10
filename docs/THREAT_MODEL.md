# TRACEGRID Threat Model (STRIDE)

## Overview

This document presents a comprehensive STRIDE threat model for the TRACEGRID platform. Each threat category is analyzed with specific attack vectors, likelihood assessments, impact ratings, and detailed mitigations.

## System Boundaries

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                            TRACEGRID SYSTEM                                  │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐   │
│  │   Web UI     │  │   REST API   │  │  WebSocket   │  │  Collector   │   │
│  │  (React)     │  │  (FastAPI)   │  │  Server      │  │  Endpoint    │   │
│  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘  └──────┬───────┘   │
│         │                 │                 │                 │           │
│         └─────────────────┼─────────────────┼─────────────────┘           │
│                           ▼                                                 │
│              ┌────────────────────────┐                                   │
│              │   Application Core     │                                   │
│              │  (Services + Domain)   │                                   │
│              └───────────┬────────────┘                                   │
│                          │                                                 │
│         ┌───────────────┼───────────────┐                                 │
│         ▼               ▼               ▼                                 │
│  ┌────────────┐ ┌────────────┐ ┌────────────┐                            │
│  │ PostgreSQL │ │   Redis    │ │   MinIO    │                            │
│  │  (Primary) │ │ (Cache/Queue)│ │ (Evidence) │                            │
│  └────────────┘ └────────────┘ └────────────┘                            │
└─────────────────────────────────────────────────────────────────────────────┘
                              │
         ┌────────────────────┼────────────────────┐
         ▼                    ▼                    ▼
┌──────────────────┐ ┌──────────────┐ ┌──────────────────┐
│  External Users  │ │  Collectors  │ │  Integrations    │
│  (Analysts,      │ │  (SIEM,      │ │  (Ticketing,     │
│   Executives)    │ │   Email,     │ │   Threat Intel)  │
│                  │ │   File Watch)│ │                  │
└──────────────────┘ └──────────────┘ └──────────────────┘
```

## Data Flow Diagram (Level 1)

```mermaid
flowchart TD
    subgraph EXT [External Entities]
        U[User\nAnalyst/Executive]
        C[Collector\nSIEM/Email/File]
        I[Integration\nTicketing/ThreatIntel]
    end
    
    subgraph DMZ [DMZ]
        WAF[WAF/TLS Termination]
        LB[Load Balancer]
    end
    
    subgraph APP [Application Tier]
        API[FastAPI Application]
        WS[WebSocket Server]
        AUTH[Auth Service]
    end
    
    subgraph WORKER [Worker Tier]
        ING[Ingestion Worker]
        ASSESS[Assessment Worker]
        WF[Workflow Worker]
        NOTIF[Notification Worker]
    end
    
    subgraph DATA [Data Tier]
        PG[(PostgreSQL\nPrimary + Replicas)]
        REDIS[(Redis Cluster)]
        MINIO[(MinIO Cluster)]
    end
    
    subgraph AUDIT [Audit Tier]
        ALOG[Audit Log Service]
        ADB[(Audit DB\nAppend-Only)]
    end
    
    U -->|HTTPS/WSS| WAF
    C -->|HTTPS| WAF
    I -->|HTTPS| WAF
    
    WAF --> LB
    LB --> API
    LB --> WS
    
    API --> AUTH
    WS --> AUTH
    
    API --> PG
    API --> REDIS
    API --> MINIO
    API --> ALOG
    
    ING --> PG
    ING --> REDIS
    ING --> MINIO
    ING --> ALOG
    
    ASSESS --> PG
    ASSESS --> REDIS
    ASSESS --> ALOG
    
    WF --> PG
    WF --> REDIS
    WF --> ALOG
    
    NOTIF --> REDIS
    NOTIF --> WS
    NOTIF --> ALOG
    
    ALOG --> ADB
```

## STRIDE Analysis

### S - Spoofing

| ID | Threat | Attack Vector | Likelihood | Impact | Risk |
|----|--------|---------------|------------|--------|------|
| S-01 | **User Credential Theft** | Phishing, credential stuffing, keyloggers, password reuse | High | High | 🔴 Critical |
| S-02 | **Session Hijacking** | Token theft via XSS, MITM, log leakage | Medium | High | 🟠 High |
| S-03 | **Service Impersonation** | Compromised service token, mTLS cert theft | Low | Critical | 🟠 High |
| S-04 | **Collector Spoofing** | Fake evidence submission via stolen collector creds | Medium | High | 🟠 High |
| S-05 | **API Key Leakage** | Keys in logs, repos, container images | Medium | High | 🟠 High |

#### Mitigations for Spoofing

| Threat | Mitigations |
|--------|-------------|
| S-01 | - MFA mandatory for all human users (TOTP/WebAuthn)<br>- Rate limiting + account lockout on failed attempts<br>- Breached password checking (HaveIBeenPwned API)<br>- Passwordless auth option (WebAuthn)<br>- Device fingerprinting + risk-based auth |
| S-02 | - Short-lived PASETO access tokens (15 min)<br>- Token binding to device fingerprint/IP<br>- Secure, HttpOnly, SameSite=Strict cookies for refresh<br>- Automatic token revocation on password/MFA change<br>- WebSocket tokens separate from REST tokens |
| S-03 | - mTLS with SPIFFE/SPIRE for service identity<br>- Short-lived service tokens (1 hour, auto-rotate)<br>- Certificate rotation via cert-manager (90 days)<br>- Service mesh (Istio/Linkerd) for zero-trust networking |
| S-04 | - Per-collector asymmetric keys (Ed25519)<br>- Collector registration with approval workflow<br>- Evidence signing by collector private key<br>- Rate limiting per collector<br>- Anomaly detection on submission patterns |
| S-05 | - Secret scanning in CI/CD (truffleHog, git-secrets)<br>- No secrets in container images (Vault injection)<br>- Automatic key rotation<br>- Audit log of all key usage |

---

### T - Tampering

| ID | Threat | Attack Vector | Likelihood | Impact | Risk |
|----|--------|---------------|------------|--------|------|
| T-01 | **Evidence Modification** | Direct DB write, storage tampering, API manipulation | High | Critical | 🔴 Critical |
| T-02 | **Assessment Score Manipulation** | Factor weight tampering, calculation logic bypass | Medium | Critical | 🔴 Critical |
| T-03 | **Audit Log Tampering** | Log deletion, modification, truncation | Low | Critical | 🔴 Critical |
| T-04 | **Workflow State Tampering** | Task status bypass, approval forgery | Medium | High | 🟠 High |
| T-05 | **Risk Factor Catalog Tampering** | Factor definition modification, weight changes | Medium | High | 🟠 High |
| T-06 | **Database Injection** | SQL injection via evidence metadata, search | Low | Critical | 🟠 High |
| T-07 | **File Storage Tampering** | MinIO object replacement, path traversal | Low | Critical | 🟠 High |

#### Mitigations for Tampering

| Threat | Mitigations |
|--------|-------------|
| T-01 | - **Content-addressable storage**: Evidence keyed by SHA-256 hash<br>- **Immutable writes**: MinIO versioning + WORM (GOVERNANCE mode)<br>- **Merkle trees**: Batch integrity verification<br>- **Hash verification**: Re-compute hash on every read<br>- **Database constraints**: `content_hash` immutable after insert |
| T-02 | - **Deterministic scoring**: Pure functions, no external state<br>- **Input hashing**: `calculation_inputs_hash` stored with each version<br>- **Reproducibility test**: CI verifies identical inputs → identical outputs<br>- **Version pinning**: `scoring_model_version` locked per assessment<br>- **Approval workflow**: Human sign-off required for finalization |
| T-03 | - **Append-only audit table**: No UPDATE/DELETE permissions<br>- **Hash chaining**: `current_hash = SHA256(prev_hash \|\| payload)`<br>- **Merkle proofs**: Batch verification of log integrity<br>- **External log shipping**: Immutable copy to WORM storage (S3 Object Lock)<br>- **Scheduled verification**: Daily cryptographic audit log verification job |
| T-04 | - **State machine enforcement**: DB constraints + application validation<br>- **Transition logging**: Every state change in audit log<br>- **Digital signatures**: Task decisions signed by user's key<br>- **SLA timers**: Server-side, not client-controlled |
| T-05 | - **Versioned risk factors**: Changes create new versions<br>- **Assessment snapshots**: Factor weights frozen at calculation time<br>- **Change approval**: Admin-only with audit trail<br>- **GitOps for factor catalog**: Changes via PR with review |
| T-06 | - **Parameterized queries only**: SQLAlchemy ORM / `text()` with bind params<br>- **Input validation**: Pydantic models with strict schemas<br>- **Least privilege DB users**: App user has no DDL, no raw SQL<br>- **WAF rules**: SQL injection pattern blocking |
| T-07 | - **Path sanitization**: No user-controlled paths in storage<br>- **MinIO policies**: No overwrite, versioning enabled<br>- **Presigned URLs**: Short-lived, scoped to single object<br>- **Integrity checks**: Periodic hash verification of stored objects |

---

### R - Repudiation

| ID | Threat | Attack Vector | Likelihood | Impact | Risk |
|----|--------|---------------|------------|--------|------|
| R-01 | **Action Denial** | User claims "I didn't approve that assessment" | Medium | High | 🟠 High |
| R-02 | **Evidence Submission Denial** | Collector claims "I didn't submit that file" | Low | High | 🟠 High |
| R-03 | **Workflow Decision Repudiation** | Reviewer claims "I didn't make that decision" | Medium | High | 🟠 High |
| R-04 | **Timestamp Manipulation** | System clock drift, NTP attack | Low | Medium | 🟡 Medium |

#### Mitigations for Repudiation

| Threat | Mitigations |
|--------|-------------|
| R-01 | - **Digital signatures**: Assessment approvals signed with user's WebAuthn credential<br>- **Non-repudiation log**: Audit entries include user's public key fingerprint<br>- **MFA at approval**: Step-up auth required for high-value actions |
| R-02 | - **Collector signatures**: Evidence signed by collector's private key<br>- **Certificate-based auth**: mTLS for collector endpoints<br>- **Submission receipts**: Signed acknowledgment returned to collector |
| R-03 | - **Task decision signing**: WebAuthn/TOTP challenge at decision time<br>- **Rationale requirement**: Free-text justification mandatory<br>- **Witness option**: Second reviewer for critical decisions |
| R-04 | - **NTP hardening**: Chrony with multiple trusted sources, authentication<br>- **Logical clocks**: Hybrid logical clocks (HLC) for event ordering<br>- **Trusted timestamping**: RFC 3161 timestamps for critical events |

---

### I - Information Disclosure

| ID | Threat | Attack Vector | Likelihood | Impact | Risk |
|----|--------|---------------|------------|--------|------|
| I-01 | **Evidence Data Leakage** | Unauthorized API access, backup theft, log leakage | Medium | Critical | 🔴 Critical |
| I-02 | **PII Exposure** | User data, reporter info in evidence metadata | Medium | High | 🟠 High |
| I-03 | **Assessment Intelligence Leak** | Risk scores, factor details to unauthorized parties | Medium | High | 🟠 High |
| I-04 | **API Key/Token Exposure** | Logs, error messages, browser dev tools | Medium | High | 🟠 High |
| I-05 | **Side-Channel Attacks** | Timing attacks on scoring, cache timing | Low | Medium | 🟡 Medium |
| I-06 | **Backup/Archive Theft** | Unencrypted backups, misconfigured storage | Low | Critical | 🟠 High |

#### Mitigations for Information Disclosure

| Threat | Mitigations |
|--------|-------------|
| I-01 | - **Encryption at rest**: AES-256 for all data stores<br>- **Encryption in transit**: TLS 1.3 everywhere<br>- **Field-level encryption**: PII columns encrypted with pgcrypto<br>- **Access controls**: RBAC + ABAC on all resources<br>- **Data classification**: Labels drive handling requirements |
| I-02 | - **PII minimization**: Don't collect unnecessary PII<br>- **Pseudonymization**: Hash emails for lookups<br>- **Metadata scrubbing**: Auto-remove EXIF, author info from uploads<br>- **Access logging**: All PII access logged and alerted |
| I-03 | - **Need-to-know basis**: Executive role sees summaries only<br>- **Compartmentalization**: Analysts see assigned cases only<br>- **Export controls**: Watermarked, logged, time-limited downloads |
| I-04 | - **Token hygiene**: No tokens in URLs, logs, error responses<br>- **Short TTLs**: 15-min access tokens<br>- **Rotation**: Automatic key rotation<br>- **Scoping**: Tokens scoped to minimal permissions |
| I-05 | - **Constant-time operations**: Scoring algorithm constant-time<br>- **Cache isolation**: Per-tenant Redis namespaces<br>- **Rate limiting**: Prevents timing oracle construction |
| I-06 | - **Backup encryption**: Separate KEK for backups<br>- **Backup isolation**: Separate network, access controls<br>- **Regular restore tests**: Verify integrity & encryption |

---

### D - Denial of Service

| ID | Threat | Attack Vector | Likelihood | Impact | Risk |
|----|--------|---------------|------------|--------|------|
| D-01 | **API Flood** | HTTP flood, slowloris, large payloads | High | Medium | 🟠 High |
| D-02 | **Evidence Upload DoS** | Massive files, zip bombs, decompression bombs | Medium | High | 🟠 High |
| D-03 | **Database Exhaustion** | Complex queries, lock contention, connection pool exhaustion | Medium | High | 🟠 High |
| D-04 | **Queue/Worker Exhaustion** | Task flooding, poison pills, resource exhaustion | Medium | High | 🟠 High |
| D-05 | **Storage Exhaustion** | Evidence spam, version proliferation | Low | High | 🟡 Medium |
| D-06 | **Algorithmic Complexity** | ReDoS, hash collision, pathological inputs | Low | Medium | 🟡 Medium |

#### Mitigations for Denial of Service

| Threat | Mitigations |
|--------|-------------|
| D-01 | - **WAF rate limiting**: Per-IP, per-user, per-endpoint<br>- **API Gateway**: Kong/Envoy with circuit breakers<br>- **Request size limits**: Nginx `client_max_body_size`<br>- **Timeouts**: Strict request/response timeouts<br>- **Auto-scaling**: HPA based on CPU, queue depth, latency |
| D-02 | - **File size limits**: Per-tenant, per-type (default 500MB)<br>- **Streaming upload**: No full file in memory<br>- **Magic byte validation**: Reject mismatched content<br>- **Decompression limits**: Max ratio, max depth, max size<br>- **Virus scanning**: ClamAV on upload (async) |
| D-03 | - **Query timeouts**: `statement_timeout = 30s`<br>- **Connection pooling**: PgBouncer, max connections enforced<br>- **Read replicas**: Offload analytical queries<br>- **Query analysis**: `pg_stat_statements`, slow query alerts<br>- **Partitioning**: Time-based partitioning for large tables |
| D-04 | - **Queue priorities**: Critical vs. batch queues<br>- **Worker autoscaling**: KEDA based on queue depth<br>- **Task timeouts**: Hard limits per task type<br>- **Dead letter queues**: Poison pill isolation<br>- **Rate limiting per tenant**: Fair queuing |
| D-05 | - **Quotas**: Per-tenant storage limits<br>- **Retention policies**: Auto-archive/delete old evidence<br>- **Deduplication**: Content-addressable storage prevents duplicates<br>- **Monitoring**: Disk usage alerts at 70%, 85%, 95% |
| D-06 | - **Regex hardening**: No user-supplied regex, use RE2<br>- **Hash algorithm**: SHA-256 (no known collisions)<br>- **Input limits**: Max array sizes, string lengths, nesting depth |

---

### E - Elevation of Privilege

| ID | Threat | Attack Vector | Likelihood | Impact | Risk |
|----|--------|---------------|------------|--------|------|
| E-01 | **RBAC Bypass** | Parameter tampering, IDOR, missing authz checks | Medium | Critical | 🔴 Critical |
| E-02 | **Admin Function Exposure** | Hidden endpoints, debug interfaces, Swagger UI | Low | Critical | 🟠 High |
| E-03 | **Container Escape** | Kernel exploit, misconfigured capabilities | Low | Critical | 🟠 High |
| E-04 | **Service Account Compromise** | Token theft, lateral movement | Medium | High | 🟠 High |
| E-05 | **Workflow Privilege Escalation** | Task reassignment to self, state manipulation | Medium | High | 🟠 High |
| E-06 | **Database Privilege Escalation** | SQL injection → superuser, extension abuse | Low | Critical | 🟠 High |

#### Mitigations for Elevation of Privilege

| Threat | Mitigations |
|--------|-------------|
| E-01 | - **Centralized authz**: Policy engine (OPA/Cedar) for all decisions<br>- **Attribute-based checks**: Every resolver validates permissions<br>- **IDOR prevention**: UUIDs + ownership checks, not sequential IDs<br>- **Integration tests**: Authz test matrix for every endpoint |
| E-02 | - **No debug endpoints in prod**: Feature flags, env-based<br>- **Swagger disabled in prod**: Or IP-restricted<br>- **Admin API separate**: Different port, mTLS, network policy |
| E-03 | - **Distroless/Scratch containers**: No shell, minimal attack surface<br>- **Non-root user**: `USER 1000:1000` in Dockerfile<br>- **Dropped capabilities**: `CAP_DROP=ALL`, only `CAP_NET_BIND_SERVICE` if needed<br>- **Seccomp/AppArmor**: Default profiles<br>- **gVisor/Kata Containers**: For high-security deployments |
| E-04 | - **Short-lived service tokens**: 1 hour, auto-rotate<br>- **Workload identity**: SPIFFE/SPIRE, no static keys<br>- **Network policies**: Service-to-service allowlist<br>- **Audit all service calls**: Including internal |
| E-05 | - **Role-based task assignment**: Not user-controlled<br>- **State machine validation**: Server-side only<br>- **Escalation workflow**: Automatic, not user-triggered |
| E-06 | - **App DB user**: No CREATE, DROP, ALTER, GRANT<br>- **Migrations via CI**: Separate privileged role, time-limited<br>- **Extension allowlist**: Only approved extensions installed |

---

## Attack Trees

### Attack Tree: Compromise Evidence Integrity (T-01)

```
Compromise Evidence Integrity
├── Direct Database Attack
│   ├── SQL Injection → UPDATE evidence SET storage_path=...
│   │   └── MITIGATED: Parameterized queries, least privilege DB user
│   ├── Compromise DB Credentials
│   │   └── MITIGATED: Vault dynamic credentials, rotation
│   └── Physical/Backup Theft
│       └── MITIGATED: Encryption at rest, backup encryption
├── Storage Layer Attack
│   ├── MinIO Object Replacement
│   │   └── MITIGATED: WORM/GOVERNANCE mode, versioning, no overwrite
│   ├── Path Traversal → Overwrite Other Objects
│   │   └── MITIGATED: Content-addressable paths (hash-based), no user paths
│   └── Compromise MinIO Credentials
│       └── MITIGATED: Short-lived presigned URLs, mTLS for internal
├── Application Logic Bypass
│   ├── API Parameter Tampering (evidence_id)
│   │   └── MITIGATED: Ownership checks, UUIDs, authz policy
│   ├── Race Condition (TOCTOU)
│   │   └── MITIGATED: Database constraints, optimistic locking
│   └── Hash Collision Attack
│       └── MITIGATED: SHA-256 (no practical collisions), Merkle verification
└── Insider Threat
    ├── Admin Direct DB Access
    │   └── MITIGATED: Audit log all admin actions, 4-eyes principle
    └── Backup Restore Tampering
        └── MITIGATED: Signed backups, verification on restore
```

### Attack Tree: Unauthorized Assessment Approval (R-01 + E-01)

```
Unauthorized Assessment Approval
├── Credential Compromise
│   ├── Phishing Senior Analyst
│   │   └── MITIGATED: MFA (WebAuthn), device trust, risk-based auth
│   ├── Session Hijack
│   │   └── MITIGATED: Short tokens, binding, secure cookies
│   └── Token Theft (XSS, Logs)
│       └── MITIGATED: CSP, HttpOnly, no tokens in logs
├── Authorization Bypass
│   ├── IDOR on /assessments/{id}/approve
│   │   └── MITIGATED: Policy engine check: principal.can_approve(assessment)
│   ├── Role Escalation via API
│   │   └── MITIGATED: RBAC changes require admin + audit, no self-assign
│   └── Workflow Manipulation
│       └── MITIGATED: State machine enforced server-side
├── Approval Forgery
│   ├── Replay Previous Approval Request
│   │   └── MITIGATED: Nonce/timestamp in approval, idempotency keys
│   ├── CSRF
│   │   └── MITIGATED: SameSite=Strict, CSRF tokens for state-changing
│   └── Clickjacking
│       └── MITIGATED: X-Frame-Options: DENY, CSP frame-ancestors 'none'
└── Insider Threat
    ├── Legitimate Access Misused
    │   └── MITIGATED: MFA at approval, digital signature, rationale required
    └── Collusion
        └── MITIGATED: Dual approval for critical assessments, audit review
```

---

## Risk Register Summary

| Risk ID | Category | Residual Risk | Owner | Review Cadence |
|---------|----------|---------------|-------|----------------|
| S-01 | Spoofing | 🟡 Medium | Security Team | Quarterly |
| S-02 | Spoofing | 🟡 Medium | Platform Team | Quarterly |
| T-01 | Tampering | 🟢 Low | Platform Team | Monthly |
| T-02 | Tampering | 🟢 Low | Data Science | Quarterly |
| T-03 | Tampering | 🟢 Low | Security Team | Monthly |
| R-01 | Repudiation | 🟢 Low | Legal/Compliance | Quarterly |
| I-01 | Info Disclosure | 🟡 Medium | Platform Team | Monthly |
| I-02 | Info Disclosure | 🟢 Low | Privacy Officer | Quarterly |
| D-01 | DoS | 🟡 Medium | Platform Team | Monthly |
| D-02 | DoS | 🟢 Low | Platform Team | Quarterly |
| E-01 | EoP | 🟢 Low | Security Team | Quarterly |
| E-03 | EoP | 🟢 Low | Platform Team | Semi-annual |

**Residual Risk Rating:**
- 🔴 Critical: Immediate action required
- 🟠 High: Action required within 30 days
- 🟡 Medium: Action required within 90 days
- 🟢 Low: Acceptable with monitoring

---

## Threat Model Maintenance

| Activity | Frequency | Responsible |
|----------|-----------|-------------|
| Full STRIDE review | Quarterly | Security Architect |
| New feature threat model | Per feature (PR) | Feature Team + Security |
| Incident-driven update | Post-incident | Incident Commander |
| Penetration test findings | After each test | Security Team |
| Dependency threat review | Monthly | DevSecOps |