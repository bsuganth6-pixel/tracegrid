# TRACEGRID Security Architecture

## Security Principles

| Principle | Implementation |
|-----------|----------------|
| **Zero Trust** | No implicit trust; every request authenticated & authorized |
| **Defense in Depth** | Multiple security layers: network, application, data |
| **Least Privilege** | RBAC with granular permissions; service accounts scoped |
| **Audit by Default** | All state changes logged with tamper-evident audit trail |
| **Data Minimization** | Collect only necessary data; encrypt at rest & in transit |
| **Fail Secure** | Default deny; errors don't leak information |
| **Immutability** | Evidence & audit logs append-only; cryptographic verification |

## Threat Model Summary (STRIDE)

| Threat | Likelihood | Impact | Key Mitigations |
|--------|------------|--------|-----------------|
| **Spoofing** | Medium | High | mTLS, PASETO tokens, MFA, certificate pinning |
| **Tampering** | High | Critical | Immutable storage, Merkle trees, hash chains, WORM |
| **Repudiation** | Low | High | Signed audit logs, non-repudiation via digital signatures |
| **Information Disclosure** | Medium | High | Encryption at rest (AES-256), in transit (TLS 1.3), field-level encryption |
| **Denial of Service** | Medium | Medium | Rate limiting, circuit breakers, queue isolation, auto-scaling |
| **Elevation of Privilege** | Low | Critical | RBAC, ABAC, capability tokens, regular access reviews |

## Authentication Architecture

### Token Strategy

```
┌─────────────────────────────────────────────────────────────────┐
│                    AUTHENTICATION FLOW                          │
└─────────────────────────────────────────────────────────────────┘

User                          API Gateway                    Auth Service
  │                              │                              │
  ├──── POST /auth/login ──────►│                              │
  │◄──── 200 {access, refresh}──┤                              │
  │                              │                              │
  ├──── GET /api/... ──────────►│                              │
  │         (Authorization:      │                              │
  │          Bearer <access>)    │                              │
  │                              ├──── Validate Token ────────►│
  │                              │◄──── Claims + Permissions ───┤
  │                              │                              │
  │◄──── 200 OK ────────────────┤                              │
  │                              │                              │
  │         (access expired)     │                              │
  ├──── POST /auth/refresh ────►│                              │
  │         (refresh token)      │                              │
  │◄──── 200 {access, refresh}──┤                              │
```

### Token Specifications

| Token Type | Algorithm | Lifetime | Use Case |
|------------|-----------|----------|----------|
| **Access Token** | PASETO v4 (public-key) | 15 minutes | API authentication |
| **Refresh Token** | PASETO v4 (symmetric) | 30 days (rotating) | Session persistence |
| **MFA Challenge** | PASETO v4 (public-key) | 5 minutes | Step-up authentication |
| **Service Token** | PASETO v4 (public-key) | 1 hour | Service-to-service |
| **WebSocket Token** | PASETO v4 (public-key) | 1 hour | Real-time connections |

### PASETO Key Management

```yaml
# Key Rotation Policy
keys:
  access_token:
    algorithm: "Ed25519"
    rotation_interval: "90 days"
    grace_period: "7 days"
    storage: "HSM / AWS KMS / HashiCorp Vault"
  
  refresh_token:
    algorithm: "XChaCha20-Poly1305"
    rotation_interval: "30 days"
    grace_period: "1 day"
    storage: "Encrypted database (envelope encryption)"
  
  service_token:
    algorithm: "Ed25519"
    rotation_interval: "180 days"
    grace_period: "30 days"
    storage: "HSM / Vault"

# Key ID (kid) format: "trgd-{purpose}-{version}-{timestamp}"
# Example: "trgd-access-v3-20261201"
```

### Multi-Factor Authentication

```mermaid
flowchart TD
    A[Login Request] --> B{Password Valid?}
    B -->|No| C[Return 401]
    B -->|Yes| D{MFA Enabled?}
    D -->|No| E[Issue Access + Refresh Tokens]
    D -->|Yes| F[Issue MFA Challenge Token]
    F --> G[Prompt User for TOTP/WebAuthn]
    G --> H{Code Valid?}
    H -->|No| I[Return 401, Increment Counter]
    H -->|Yes| J[Issue Access + Refresh Tokens]
    I --> K{Attempts > 5?}
    K -->|Yes| L[Lock Account 15min]
    K -->|No| G
```

**Supported MFA Methods:**
- TOTP (RFC 6238) - Google Authenticator, Authy, etc.
- WebAuthn/FIDO2 - Hardware keys (YubiKey), platform authenticators
- Recovery codes - 10 single-use codes generated at enrollment

## Authorization Model

### RBAC + ABAC Hybrid

```mermaid
graph TD
    User[User] --> Roles[Roles]
    Roles --> Permissions[Permissions]
    User --> Attributes[User Attributes]
    Resource[Resource] --> Attributes
    Context[Request Context] --> Attributes
    
    Permissions --> Policy[Policy Engine]
    Attributes --> Policy
    Policy --> Decision[Allow/Deny]
```

### Role Definitions

| Role | Description | Default Permissions |
|------|-------------|---------------------|
| `tenant_admin` | Full tenant administration | All permissions within tenant |
| `security_analyst` | Evidence analysis & assessment | Read/write evidence, create assessments, run workflows |
| `senior_analyst` | Analyst + approval authority | Analyst + approve assessments, manage risk factors |
| `reviewer` | Human-in-the-loop review | Read cases/evidence, complete review tasks |
| `executive` | Read-only executive view | Read cases, assessments, reports |
| `collector` | Automated evidence submission | Submit evidence via collector API |
| `auditor` | Compliance & audit access | Read audit logs, export reports |

### Permission Format
```
<resource>.<action>[:<scope>]
```

Examples:
- `evidence.create` - Create evidence in any accessible case
- `evidence.read:own` - Read evidence in assigned cases only
- `assessment.approve` - Approve assessment versions
- `risk_factor.manage` - CRUD risk factor catalog
- `workflow.execute` - Trigger and manage workflows
- `audit_log.export` - Export audit log entries
- `tenant.settings` - Modify tenant configuration

### Policy Examples (Cedar-like)

```json
// User can read evidence if assigned to case or has analyst role
permit(
    principal == User::"{{user.id}}",
    action == Action::"evidence.read",
    resource == Evidence::"{{evidence.id}}"
) when {
    context.case_id in principal.assigned_case_ids ||
    principal.has_role("security_analyst") ||
    principal.has_role("senior_analyst")
};

// Only senior analysts can approve assessments
permit(
    principal,
    action == Action::"assessment.approve",
    resource == Assessment::"{{assessment.id}}"
) when {
    principal.has_role("senior_analyst") ||
    principal.has_role("tenant_admin")
};
```

## Data Protection

### Encryption at Rest

| Data Type | Algorithm | Key Management |
|-----------|-----------|----------------|
| PostgreSQL data files | AES-256-XTS (LUKS2) | OS disk encryption |
| Database columns (PII) | AES-256-GCM (pgcrypto) | Envelope encryption via Vault |
| MinIO objects | AES-256-SSE-S3 | MinIO KMS (HashiCorp Vault backend) |
| Redis persistence | AES-256-GCM | Redis ACL + TLS |
| Backups | AES-256-GCM | Separate backup encryption keys |

### Column-Level Encryption (PostgreSQL)

```sql
-- Enable pgcrypto
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- Encrypted columns use envelope encryption
-- Data Encryption Key (DEK) encrypted by Key Encryption Key (KEK) from Vault
CREATE TABLE users (
    id UUID PRIMARY KEY,
    email VARCHAR(255) NOT NULL,
    -- Encrypted PII
    ssn_enc BYTEA, -- encrypt(ssn, dek) where dek = decrypt(kek, vault)
    phone_enc BYTEA,
    -- Searchable hash for lookups
    email_hash CHAR(64) GENERATED ALWAYS AS (sha256(lower(email))) STORED
);

-- Index on hash for lookups without decrypting
CREATE INDEX idx_users_email_hash ON users(email_hash);
```

### Encryption in Transit

| Channel | Protocol | Configuration |
|---------|----------|---------------|
| Client ↔ API | TLS 1.3 | ECDHE-ECDSA-AES256-GCM-SHA384, HSTS, Certificate Transparency |
| API ↔ PostgreSQL | TLS 1.3 | `sslmode=verify-full`, client certificates |
| API ↔ Redis | TLS 1.3 | `redis://` with TLS, ACL authentication |
| API ↔ MinIO | TLS 1.3 | S3 API over HTTPS, signature v4 |
| Service ↔ Service | mTLS | SPIFFE/SPIRE workload identity |
| WebSocket | WSS (TLS 1.3) | Same as HTTPS, token in connection params |

### Key Hierarchy

```
Root CA (Offline, HSM)
    │
    ├── Intermediate CA (Online, Vault)
    │       │
    │       ├── API Server Cert (90 days, auto-renew)
    │       ├── Worker Cert (90 days, auto-renew)
    │       ├── PostgreSQL Cert (1 year)
    │       ├── Redis Cert (1 year)
    │       └── MinIO Cert (1 year)
    │
    ├── KEK (Key Encryption Key) - Vault Transit
    │       │
    │       ├── DEK: PostgreSQL Column Encryption (rotated 90 days)
    │       ├── DEK: MinIO SSE (rotated 90 days)
    │       ├── DEK: Backup Encryption (rotated 1 year)
    │       └── DEK: Audit Log Signing (rotated 30 days)
    │
    └── PASETO Signing Keys (Vault)
            ├── Access Token Keys (Ed25519, rotated 90 days)
            ├── Refresh Token Keys (XChaCha20, rotated 30 days)
            └── Service Token Keys (Ed25519, rotated 180 days)
```

## Evidence Integrity & Immutability

### Content Addressable Storage

```mermaid
flowchart LR
    A[Evidence File] --> B[SHA-256 Hash]
    B --> C{Hash Exists?}
    C -->|Yes| D[Deduplicate: Return Existing ID]
    C -->|No| E[Store in MinIO: objects/{hash[0:2]}/{hash[2:4]}/{hash}]
    E --> F[Create Evidence Record]
    F --> G[Compute Merkle Leaf]
    G --> H[Update Merkle Tree]
    H --> I[Sign Merkle Root]
    I --> J[Audit Log Entry]
```

### Merkle Tree for Batch Integrity

```python
# Merkle Tree Structure for Evidence Batches
class MerkleTree:
    def __init__(self, leaves: List[bytes]):
        self.leaves = [hashlib.sha256(leaf).digest() for leaf in leaves]
        self.root = self._build_tree(self.leaves)
    
    def _build_tree(self, nodes: List[bytes]) -> bytes:
        if len(nodes) == 1:
            return nodes[0]
        next_level = []
        for i in range(0, len(nodes), 2):
            left = nodes[i]
            right = nodes[i+1] if i+1 < len(nodes) else nodes[i]
            next_level.append(hashlib.sha256(left + right).digest())
        return self._build_tree(next_level)
    
    def get_proof(self, index: int) -> List[bytes]:
        # Returns sibling hashes for verification
        pass
    
    def verify_proof(self, leaf: bytes, proof: List[bytes], root: bytes) -> bool:
        # Verifies leaf belongs to tree with given root
        pass
```

### Audit Log Hash Chain

```sql
-- Each audit entry includes hash of previous entry
CREATE TABLE audit_log (
    id BIGSERIAL PRIMARY KEY,
    -- ... other columns ...
    previous_hash CHAR(64) NOT NULL,
    current_hash CHAR(64) NOT NULL,
    -- Hash = SHA256(previous_hash || event_type || event_id || payload_json || created_at)
);

-- Verification function
CREATE OR REPLACE FUNCTION verify_audit_chain(
    start_id BIGINT,
    end_id BIGINT
) RETURNS TABLE (
    id BIGINT,
    valid BOOLEAN,
    expected_hash CHAR(64),
    actual_hash CHAR(64)
) LANGUAGE plpgsql AS $$
DECLARE
    rec RECORD;
    prev_hash CHAR(64) := '0000000000000000000000000000000000000000000000000000000000000000';
BEGIN
    FOR rec IN SELECT * FROM audit_log WHERE id BETWEEN start_id AND end_id ORDER BY id
    LOOP
        -- Recompute hash
        -- Note: In production, use application-level verification
        EXIT WHEN rec.previous_hash != prev_hash;
        prev_hash := rec.current_hash;
    END LOOP;
    RETURN QUERY SELECT ...;
END;
$$;
```

## Network Security

### Network Segmentation

```
┌────────────────────────────────────────────────────────────────────┐
│                         INTERNET                                    │
└────────────────────────────────┬───────────────────────────────────┘
                                 │
                    ┌────────────▼────────────┐
                    │     WAF / DDoS Protection│
                    │   (Cloudflare / AWS WAF)  │
                    └────────────┬────────────┘
                                 │
                    ┌────────────▼────────────┐
                    │      DMZ / Public LB     │
                    │   (TLS Termination)      │
                    └────────────┬────────────┘
                                 │
        ┌────────────────────────┼────────────────────────┐
        │                        │                        │
┌───────▼────────┐      ┌───────▼────────┐      ┌───────▼────────┐
│  API Tier      │      │  Static Assets │      │  Webhook Ingress│
│  (Private Subnet)    │  (CDN/Object)  │      │  (Private Subnet)│
└───────┬────────┘      └────────────────┘      └───────┬────────┘
        │                                                │
        └────────────────────────┬───────────────────────┘
                                 │
                    ┌────────────▼────────────┐
                    │    Application Tier     │
                    │   (Private Subnet,      │
                    │    No Internet Egress)  │
                    └────────────┬────────────┘
                                 │
        ┌────────────────────────┼────────────────────────┐
        │                        │                        │
┌───────▼────────┐      ┌───────▼────────┐      ┌───────▼────────┐
│  Data Tier     │      │  Cache/Queue   │      │  Object Store  │
│  (PostgreSQL)  │      │  (Redis)       │      │  (MinIO)       │
│  Private Subnet│      │  Private Subnet│      │  Private Subnet│
└────────────────┘      └────────────────┘      └────────────────┘
```

### Firewall Rules (Default Deny)

| Source | Destination | Protocol | Port | Purpose |
|--------|-------------|----------|------|---------|
| Internet | WAF | HTTPS | 443 | Public API ingress |
| WAF | API LB | HTTPS | 443 | Load balanced API |
| API Tier | PostgreSQL | PostgreSQL | 5432 | Database access |
| API Tier | Redis | Redis TLS | 6380 | Cache/Queue |
| API Tier | MinIO | HTTPS | 9000 | Object storage |
| Worker Tier | PostgreSQL | PostgreSQL | 5432 | Background jobs |
| Worker Tier | Redis | Redis TLS | 6380 | Task queue |
| Worker Tier | MinIO | HTTPS | 9000 | Evidence processing |
| Monitoring | All Tiers | HTTPS | 443/9090/9100 | Metrics scrape |
| Admin Bastion | All Tiers | SSH | 22 | Emergency access |

## Application Security

### Input Validation & Sanitization

```python
# Pydantic models with strict validation
from pydantic import BaseModel, Field, validator
from typing import Annotated
import re

class EvidenceCreate(BaseModel):
    # Filename: alphanumeric, dots, dashes, underscores, max 255
    filename: Annotated[str, Field(
        pattern=r'^[\w\-. ]+$',
        max_length=255
    )]
    
    # MIME type from allowlist
    mime_type: Annotated[str, Field(
        pattern=r'^(application|image|text|message)/[\w\-.+]+$'
    )]
    
    # Size limit: 500MB default, configurable per tenant
    size_bytes: Annotated[int, Field(gt=0, le=524288000)]
    
    # Metadata: restricted keys, no scripts
    metadata: dict[str, str] = Field(default_factory=dict)
    
    @validator('metadata')
    def validate_metadata(cls, v):
        # Prevent prototype pollution, script injection
        forbidden_keys = {'__proto__', 'constructor', 'prototype', '<script'}
        for key in v:
            if any(f in key.lower() for f in forbidden_keys):
                raise ValueError(f'Forbidden metadata key: {key}')
            if len(key) > 100 or len(v[key]) > 1000:
                raise ValueError('Metadata key/value too long')
        return v

# File content validation (magic bytes)
ALLOWED_MAGIC_BYTES = {
    'application/pdf': [b'%PDF'],
    'image/png': [b'\x89PNG\r\n\x1a\n'],
    'image/jpeg': [b'\xff\xd8\xff'],
    'application/zip': [b'PK\x03\x04', b'PK\x05\x06', b'PK\x07\x08'],
    'text/csv': [],  # No magic bytes, validate structure
}

def validate_file_content(content: bytes, mime_type: str) -> bool:
    magic_bytes = ALLOWED_MAGIC_BYTES.get(mime_type, [])
    if not magic_bytes:
        return True  # No validation for types without magic bytes
    return any(content.startswith(mb) for mb in magic_bytes)
```

### Output Encoding & CSP

```python
# Content Security Policy
CSP_POLICY = """
    default-src 'self';
    script-src 'self' 'nonce-{nonce}';
    style-src 'self' 'nonce-{nonce}';
    img-src 'self' data: https:;
    font-src 'self';
    connect-src 'self' wss:;
    frame-ancestors 'none';
    base-uri 'self';
    form-action 'self';
    object-src 'none';
"""

# Response headers
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "X-XSS-Protection": "1; mode=block",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Cross-Origin-Embedder-Policy": "require-corp",
}
```

### SQL Injection Prevention

```python
# All queries use SQLAlchemy ORM / parameterized queries
# Raw SQL only via text() with bound parameters

# ✅ Safe
from sqlalchemy import text
result = await session.execute(
    text("SELECT * FROM evidence WHERE tenant_id = :tid AND status = :status"),
    {"tid": tenant_id, "status": "valid"}
)

# ✅ Safe (ORM)
evidence = await session.scalar(
    select(Evidence).where(
        Evidence.tenant_id == tenant_id,
        Evidence.status == "valid"
    )
)

# ❌ Never allowed
# f"SELECT * FROM evidence WHERE tenant_id = '{tenant_id}'"
```

### Rate Limiting

```python
# Tiered rate limiting
RATE_LIMITS = {
    # Auth endpoints - strict
    "auth:login": {"requests": 5, "window": "1m", "block": "15m"},
    "auth:register": {"requests": 3, "window": "1h", "block": "1h"},
    "auth:mfa": {"requests": 10, "window": "1m", "block": "15m"},
    
    # Evidence upload - generous for collectors
    "evidence:create": {"requests": 100, "window": "1m", "burst": 200},
    "evidence:batch": {"requests": 10, "window": "1m", "burst": 50},
    
    # Read operations - higher limits
    "api:read": {"requests": 1000, "window": "1m"},
    "api:write": {"requests": 100, "window": "1m"},
    
    # WebSocket connections
    "ws:connect": {"connections": 50, "window": "1m"},
}

# Implementation: Redis sliding window log
async def check_rate_limit(key: str, limit: int, window: int) -> bool:
    now = time.time()
    pipeline = redis.pipeline()
    pipeline.zremrangebyscore(key, 0, now - window)
    pipeline.zcard(key)
    pipeline.zadd(key, {str(now): now})
    pipeline.expire(key, window)
    results = await pipeline.execute()
    current = results[1]
    return current < limit
```

## Security Operations

### Vulnerability Management

| Process | Frequency | Tool |
|---------|-----------|------|
| Dependency scanning | Every commit | `pip-audit`, `safety`, `osv-scanner` |
| Container scanning | Every build | `trivy`, `grype` |
| SAST | Every PR | `semgrep`, `bandit` |
| DAST | Weekly | `OWASP ZAP` |
| Penetration testing | Quarterly | External firm |
| Threat modeling | Per feature | STRIDE + MITRE ATT&CK |

### Incident Response

```mermaid
flowchart TD
    A[Alert Triggered] --> B{Severity}
    B -->|Critical| C[Page On-Call + Security Team]
    B -->|High| D[Page On-Call]
    B -->|Medium| E[Create Ticket + Notify]
    B -->|Low| F[Log for Review]
    
    C --> G[Isolate Affected Systems]
    D --> G
    G --> H[Forensic Capture]
    H --> I[Eradicate Threat]
    I --> J[Recover Systems]
    J --> K[Post-Incident Review]
    K --> L[Update Defenses]
```

### Security Monitoring Rules

```yaml
# Key detection rules (Sigma/ElastAlert format)
rules:
  - name: "Multiple Failed Logins"
    condition: "count by user_ip where event_type='auth.failed' > 10 in 5m"
    severity: high
    mitre: "T1110.001"
  
  - name: "Privilege Escalation Attempt"
    condition: "event_type='rbac.role_assigned' AND actor != target AND new_role in ['tenant_admin', 'senior_analyst']"
    severity: critical
    mitre: "T1098"
  
  - name: "Bulk Evidence Access"
    condition: "count by user where event_type='evidence.read' > 100 in 1m"
    severity: medium
    mitre: "T1005"
  
  - name: "Audit Log Tampering"
    condition: "event_type='audit.log_verification_failed'"
    severity: critical
    mitre: "T1562.001"
  
  - name: "Unusual API Access Pattern"
    condition: "ml_anomaly on api.latency, api.status_codes by user"
    severity: medium
    mitre: "T1526"
```

## Compliance & Certifications

| Standard | Scope | Status | Evidence |
|----------|-------|--------|----------|
| SOC 2 Type II | Security, Availability, Confidentiality | In Progress | Audit logs, access controls, encryption |
| ISO 27001 | Information Security Management | Planned | ISMS documentation, risk assessment |
| NIST 800-53 | Federal Security Controls | Mapping | Control implementation matrix |
| GDPR | Data Protection | Compliant | DPIA, DPA, breach notification |
| FedRAMP | Cloud Security | Not Applicable | On-premise deployment |

## Secure Development Lifecycle

```mermaid
graph LR
    A[Requirements] --> B[Threat Model]
    B --> C[Design Review]
    C --> D[Implementation]
    D --> E[Code Review]
    E --> F[SAST/SCA]
    F --> G[Test]
    G --> H[DAST]
    H --> I[Deploy]
    I --> J[Monitor]
    J --> A
    
    style A fill:#e1f5fe
    style B fill:#fff3e0
    style C fill:#fff3e0
    style D fill:#e8f5e9
    style E fill:#e8f5e9
    style F fill:#ffebee
    style G fill:#e8f5e9
    style H fill:#ffebee
    style I fill:#f3e5f5
    style J fill:#f3e5f5
```

### Pre-Commit Hooks

```yaml
# .pre-commit-config.yaml
repos:
  - repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v4.5.0
    hooks:
      - id: detect-secrets
      - id: detect-private-key
      - id: check-merge-conflict
      - id: end-of-file-fixer
  
  - repo: https://github.com/pycqa/bandit
    rev: 1.7.5
    hooks:
      - id: bandit
        args: ["-r", ".", "-x", "tests/"]
  
  - repo: https://github.com/returntocorp/semgrep
    rev: v1.68.0
    hooks:
      - id: semgrep
        args: ["--config=auto", "--config=p/security-audit"]
  
  - repo: https://github.com/pycqa/isort
    rev: 5.13.2
    hooks:
      - id: isort
  
  - repo: https://github.com/psf/black
    rev: 23.12.1
    hooks:
      - id: black
```