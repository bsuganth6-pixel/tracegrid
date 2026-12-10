# TRACEGRID System Design

## Component Diagram

```mermaid
C4Component
title System Component Diagram - TRACEGRID

Container_Boundary(c0, "TRACEGRID Monolith") {
    Container(api, "FastAPI Application", "Python 3.11+", "REST API, WebSocket, OpenAPI")
    Container(worker, "Celery Workers", "Python 3.11+", "Background task processing")
    Container(scheduler, "Celery Beat", "Python 3.11+", "Periodic task scheduling")
}

ContainerDb(pg, "PostgreSQL 16", "Primary Database", "ACID, JSONB, Partitioning, pgvector")
ContainerDb(redis, "Redis 7.2", "Cache & Message Bus", "Pub/Sub, Streams, Sorted Sets")
ContainerDb(minio, "MinIO", "Object Storage", "S3-compatible, Evidence artifacts")

Container(ext_collector, "External Collectors", "Various", "Scheduled evidence collection")
Container(user, "Analyst/Executive", "Web Browser", "React SPA Dashboard")
Container(ext_sys, "External Systems", "REST/gRPC", "SIEM, Ticketing, Threat Intel")

Rel(user, api, "HTTPS/WS", "Dashboard, API")
Rel(api, pg, "SQL/asyncpg", "Read/Write")
Rel(api, redis, "Redis Protocol", "Cache, Pub/Sub, Queue")
Rel(api, minio, "S3 API", "Evidence upload/download")
Rel(worker, pg, "SQL/asyncpg", "Read/Write")
Rel(worker, redis, "Redis Protocol", "Task queue, results")
Rel(worker, minio, "S3 API", "Evidence processing")
Rel(scheduler, redis, "Redis Protocol", "Schedule triggers")
Rel(ext_collector, api, "HTTPS", "Evidence submission")
Rel(api, ext_sys, "HTTPS", "Integrations")
```

## Sequence Diagrams

### Evidence Ingestion Sequence

```mermaid
sequenceDiagram
    participant Client
    participant API as FastAPI
    participant Validator as Validation Service
    participant Hasher as Crypto Service
    participant Storage as MinIO
    participant DB as PostgreSQL
    participant Index as Search Index
    participant Audit as Audit Log
    participant Queue as Celery Queue
    participant Worker as Background Worker

    Client->>API: POST /api/v1/evidence (multipart)
    API->>Validator: Validate format, size, type
    Validator-->>API: ValidationResult
    alt Invalid
        API-->>Client: 400 Bad Request
    else Valid
        API->>Hasher: Compute SHA-256
        Hasher-->>API: Content Hash
        API->>Storage: PUT object (hash as key)
        Storage-->>API: Stored confirmation
        API->>DB: INSERT evidence_record
        DB-->>API: Evidence ID
        API->>Index: Index metadata
        API->>Audit: Append ingestion event
        API->>Queue: Enqueue metadata_extraction
        API-->>Client: 201 Created {evidence_id, hash}
        Worker->>Queue: Dequeue metadata_extraction
        Worker->>Storage: GET object
        Worker->>Worker: Extract metadata (EXIF, text, etc.)
        Worker->>DB: UPDATE evidence_record metadata
        Worker->>Index: Update full-text index
        Worker->>Audit: Append extraction event
    end
```

### Risk Assessment Calculation Sequence

```mermaid
sequenceDiagram
    participant Trigger as Scheduler/API
    participant AssessmentSvc as Risk Assessment Service
    participant FactorCatalog as Risk Factor Catalog
    participant EvidenceRepo as Evidence Repository
    participant Scorer as Scoring Engine
    participant DB as PostgreSQL
    participant Audit as Audit Log
    participant Notifier as Notification Service

    Trigger->>AssessmentSvc: Calculate assessment(case_id)
    AssessmentSvc->>FactorCatalog: Get active factors for case type
    FactorCatalog-->>AssessmentSvc: List[RiskFactor]
    AssessmentSvc->>EvidenceRepo: Get linked evidence(case_id)
    EvidenceRepo-->>AssessmentSvc: List[Evidence]
    loop For each RiskFactor
        AssessmentSvc->>Scorer: Evaluate(factor, evidence)
        Scorer-->>AssessmentSvc: FactorScore {value, confidence, evidence_refs}
    end
    AssessmentSvc->>Scorer: Aggregate(factor_scores, weights)
    Scorer-->>AssessmentSvc: AggregateScore {score, confidence_interval, breakdown}
    AssessmentSvc->>DB: INSERT assessment_version
    DB-->>AssessmentSvc: Assessment ID
    AssessmentSvc->>Audit: Append assessment_calculated event
    AssessmentSvc->>Notifier: Emit assessment_completed
    Notifier-->>WebSocket Clients: Real-time update
    AssessmentSvc-->>Trigger: AssessmentResult
```

### Workflow Execution Sequence

```mermaid
sequenceDiagram
    participant Assessment as Assessment Service
    participant WorkflowEngine as Workflow Engine
    participant TaskQueue as Celery
    participant Assignee as Analyst/Reviewer
    participant API as FastAPI
    participant DB as PostgreSQL
    participant Audit as Audit Log
    participant Notifier as Notification Service

    Assessment->>WorkflowEngine: Trigger workflow(assessment_id, type)
    WorkflowEngine->>DB: CREATE workflow_instance
    WorkflowEngine->>DB: CREATE initial_task (state=PENDING)
    WorkflowEngine->>TaskQueue: Enqueue task_assignment
    TaskQueue->>Assignee: Notification (email/push/WS)
    Assignee->>API: GET /tasks/{id}
    API-->>Assignee: Task details + evidence + assessment
    Assignee->>API: POST /tasks/{id}/decision {decision, rationale}
    API->>DB: UPDATE task (state=COMPLETED, decision, rationale)
    API->>Audit: Append task_decision event
    API->>WorkflowEngine: Signal task_complete(task_id, decision)
    WorkflowEngine->>WorkflowEngine: Evaluate transitions
    alt Next Task Exists
        WorkflowEngine->>DB: CREATE next_task
        WorkflowEngine->>TaskQueue: Enqueue task_assignment
        TaskQueue->>NextAssignee: Notification
    else Workflow Complete
        WorkflowEngine->>DB: UPDATE workflow_instance (state=COMPLETED)
        WorkflowEngine->>Audit: Append workflow_completed event
        WorkflowEngine->>Notifier: Emit workflow_completed
    end
```

## State Machines

### Evidence Lifecycle

```mermaid
stateDiagram-v2
    [*] --> UPLOADED: POST /evidence
    UPLOADED --> VALIDATING: Validation queued
    VALIDATING --> VALID: Format/structure OK
    VALIDATING --> REJECTED: Validation failed
    VALID --> STORED: Written to MinIO
    STORED --> INDEXED: Metadata extracted + indexed
    INDEXED --> LINKED: Associated with case
    LINKED --> ARCHIVED: Retention policy met
    REJECTED --> [*]: Cleanup
    ARCHIVED --> [*]: Purged (legal hold check)
    
    note right of VALIDATING: Async via Celery
    note right of STORED: Immutable write
    note right of INDEXED: Full-text + vector
```

### Assessment Version State

```mermaid
stateDiagram-v2
    [*] --> DRAFT: Created
    DRAFT --> CALCULATING: Triggered
    CALCULATING --> CALCULATED: Scoring complete
    CALCULATED --> REVIEW_PENDING: Workflow triggered
    REVIEW_PENDING --> IN_REVIEW: Assignee claimed
    IN_REVIEW --> APPROVED: Human approved
    IN_REVIEW --> REJECTED: Human rejected
    IN_REVIEW --> REVISED: New evidence added
    APPROVED --> FINALIZED: Signed off
    REJECTED --> DRAFT: Recalculation triggered
    REVISED --> CALCULATING: Auto-recalculate
    FINALIZED --> SUPERSEDED: New version created
    SUPERSEDED --> [*]: Archived
```

### Workflow Task State

```mermaid
stateDiagram-v2
    [*] --> PENDING: Workflow enters state
    PENDING --> ASSIGNED: Assignee designated
    ASSIGNED --> CLAIMED: User claims task
    CLAIMED --> IN_PROGRESS: User starts work
    IN_PROGRESS --> COMPLETED: Decision submitted
    IN_PROGRESS --> ESCALATED: SLA breach
    IN_PROGRESS --> REASSIGNED: Delegated
    ESCALATED --> ASSIGNED: New assignee
    REASSIGNED --> CLAIMED: New user claims
    COMPLETED --> [*]: Transition evaluated
    
    note right of ESCALATED: Timer-based trigger
    note right of COMPLETED: Triggers next state
```

## Data Models

### Core Entity Relationship Diagram

```mermaid
erDiagram
    TENANT ||--o{ USER : contains
    TENANT ||--o{ CASE : owns
    TENANT ||--o{ EVIDENCE : owns
    TENANT ||--o{ RISK_FACTOR : defines
    TENANT ||--o{ WORKFLOW_DEFINITION : owns
    
    USER ||--o{ CASE : assigned
    USER ||--o{ TASK : assigned
    USER ||--o{ AUDIT_LOG : performs
    
    CASE ||--o{ CASE_EVIDENCE : links
    CASE ||--o{ ASSESSMENT : has
    CASE ||--o{ WORKFLOW_INSTANCE : executes
    
    EVIDENCE ||--o{ CASE_EVIDENCE : linked
    EVIDENCE ||--o{ EVIDENCE_VERSION : versions
    EVIDENCE ||--o{ ASSESSMENT_EVIDENCE : referenced
    
    ASSESSMENT ||--o{ ASSESSMENT_VERSION : versions
    ASSESSMENT_VERSION ||--o{ FACTOR_SCORE : contains
    ASSESSMENT_VERSION ||--o{ ASSESSMENT_EVIDENCE : references
    
    RISK_FACTOR ||--o{ FACTOR_SCORE : scored
    RISK_FACTOR ||--o{ FACTOR_DEPENDENCY : depends_on
    
    WORKFLOW_DEFINITION ||--o{ WORKFLOW_INSTANCE : instantiates
    WORKFLOW_DEFINITION ||--o{ WORKFLOW_STATE : defines
    WORKFLOW_INSTANCE ||--o{ TASK : creates
    WORKFLOW_STATE ||--o{ WORKFLOW_TRANSITION : transitions
    
    TASK ||--o{ TASK_HISTORY : tracks
    TASK ||--o{ TASK_COMMENT : has
```

### Key Table Schemas

#### Tenants
```sql
CREATE TABLE tenants (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(255) NOT NULL,
    slug VARCHAR(100) UNIQUE NOT NULL,
    settings JSONB NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    deleted_at TIMESTAMPTZ
);
CREATE INDEX idx_tenants_slug ON tenants(slug);
CREATE INDEX idx_tenants_deleted ON tenants(deleted_at) WHERE deleted_at IS NOT NULL;
```

#### Users & Roles
```sql
CREATE TABLE users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    email VARCHAR(255) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    full_name VARCHAR(255),
    role VARCHAR(50) NOT NULL DEFAULT 'analyst', -- admin, analyst, reviewer, executive
    is_active BOOLEAN NOT NULL DEFAULT true,
    mfa_enabled BOOLEAN NOT NULL DEFAULT false,
    mfa_secret VARCHAR(255),
    last_login_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE UNIQUE INDEX idx_users_tenant_email ON users(tenant_id, email) WHERE is_active;
CREATE INDEX idx_users_tenant ON users(tenant_id);
```

#### Evidence
```sql
CREATE TABLE evidence (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    case_id UUID REFERENCES cases(id) ON DELETE SET NULL,
    content_hash CHAR(64) NOT NULL, -- SHA-256 hex
    merkle_root CHAR(64), -- For batch integrity
    original_filename VARCHAR(512),
    mime_type VARCHAR(100),
    size_bytes BIGINT NOT NULL,
    storage_path VARCHAR(1024) NOT NULL, -- MinIO object path
    metadata JSONB NOT NULL DEFAULT '{}', -- Extracted metadata
    source_type VARCHAR(50), -- upload, collector, api, email
    source_reference VARCHAR(512), -- Collector ID, email message-id, etc.
    status VARCHAR(30) NOT NULL DEFAULT 'uploaded', -- uploaded, validating, valid, rejected, archived
    uploaded_by UUID NOT NULL REFERENCES users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    archived_at TIMESTAMPTZ
);
CREATE UNIQUE INDEX idx_evidence_hash ON evidence(content_hash);
CREATE INDEX idx_evidence_tenant ON evidence(tenant_id);
CREATE INDEX idx_evidence_case ON evidence(case_id);
CREATE INDEX idx_evidence_status ON evidence(status);
CREATE INDEX idx_evidence_created ON evidence(created_at DESC);
CREATE INDEX idx_evidence_source ON evidence(source_type, source_reference);
```

#### Evidence Versions (Immutability)
```sql
CREATE TABLE evidence_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    evidence_id UUID NOT NULL REFERENCES evidence(id) ON DELETE CASCADE,
    version_number INTEGER NOT NULL,
    content_hash CHAR(64) NOT NULL,
    storage_path VARCHAR(1024) NOT NULL,
    metadata JSONB NOT NULL DEFAULT '{}',
    change_reason VARCHAR(500),
    created_by UUID NOT NULL REFERENCES users(id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (evidence_id, version_number)
);
CREATE INDEX idx_evidence_versions_evidence ON evidence_versions(evidence_id);
```

#### Cases
```sql
CREATE TABLE cases (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    case_number VARCHAR(50) NOT NULL,
    title VARCHAR(500) NOT NULL,
    description TEXT,
    case_type VARCHAR(50), -- incident, threat, vulnerability, compliance
    severity VARCHAR(20), -- critical, high, medium, low, info
    status VARCHAR(30) NOT NULL DEFAULT 'open', -- open, triage, investigating, review, closed
    priority INTEGER DEFAULT 0,
    assignee_id UUID REFERENCES users(id) ON DELETE SET NULL,
    reporter_id UUID REFERENCES users(id) ON DELETE SET NULL,
    opened_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    closed_at TIMESTAMPTZ,
    sla_due_at TIMESTAMPTZ,
    tags TEXT[],
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (tenant_id, case_number)
);
CREATE INDEX idx_cases_tenant ON cases(tenant_id);
CREATE INDEX idx_cases_status ON cases(status);
CREATE INDEX idx_cases_assignee ON cases(assignee_id);
CREATE INDEX idx_cases_opened ON cases(opened_at DESC);
CREATE INDEX idx_cases_sla ON cases(sla_due_at) WHERE sla_due_at IS NOT NULL;
CREATE INDEX idx_cases_tags ON cases USING GIN(tags);
```

#### Risk Factors
```sql
CREATE TABLE risk_factors (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    code VARCHAR(50) NOT NULL, -- e.g., "EXFILTRATION_VOLUME"
    name VARCHAR(255) NOT NULL,
    description TEXT,
    category VARCHAR(50), -- technical, operational, strategic
    data_type VARCHAR(30) NOT NULL, -- numeric, boolean, categorical, textual
    weight NUMERIC(5,2) NOT NULL DEFAULT 1.00, -- 0.01 - 100.00
    min_value NUMERIC,
    max_value NUMERIC,
    thresholds JSONB, -- {warning: 50, critical: 80}
    evaluation_logic JSONB NOT NULL, -- DSL for evidence evaluation
    is_active BOOLEAN NOT NULL DEFAULT true,
    version INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (tenant_id, code, version)
);
CREATE INDEX idx_risk_factors_tenant ON risk_factors(tenant_id);
CREATE INDEX idx_risk_factors_active ON risk_factors(is_active) WHERE is_active;
CREATE INDEX idx_risk_factors_category ON risk_factors(category);
```

#### Assessments
```sql
CREATE TABLE assessments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    case_id UUID NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    current_version_id UUID REFERENCES assessment_versions(id),
    status VARCHAR(30) NOT NULL DEFAULT 'draft', -- draft, calculating, calculated, review, approved, finalized
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_assessments_tenant ON assessments(tenant_id);
CREATE INDEX idx_assessments_case ON assessments(case_id);
CREATE INDEX idx_assessments_status ON assessments(status);
```

#### Assessment Versions
```sql
CREATE TABLE assessment_versions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    assessment_id UUID NOT NULL REFERENCES assessments(id) ON DELETE CASCADE,
    version_number INTEGER NOT NULL,
    aggregate_score NUMERIC(5,2) NOT NULL, -- 0.00 - 100.00
    confidence_lower NUMERIC(5,2) NOT NULL,
    confidence_upper NUMERIC(5,2) NOT NULL,
    confidence_level NUMERIC(3,2) NOT NULL DEFAULT 0.95, -- e.g., 0.95 for 95%
    scoring_model_version VARCHAR(50) NOT NULL, -- e.g., "v1.2.0"
    factor_weights JSONB NOT NULL, -- Snapshot of weights at calculation time
    calculation_inputs_hash CHAR(64) NOT NULL, -- Hash of all inputs for reproducibility
    calculated_by VARCHAR(50) NOT NULL, -- 'system', 'user:{id}', 'scheduled'
    calculated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    approved_by UUID REFERENCES users(id),
    approved_at TIMESTAMPTZ,
    UNIQUE (assessment_id, version_number)
);
CREATE INDEX idx_assessment_versions_assessment ON assessment_versions(assessment_id);
CREATE INDEX idx_assessment_versions_calculated ON assessment_versions(calculated_at DESC);
```

## API Endpoint Structure

```mermaid
graph TD
    API[/api/v1/] --> Auth[/auth/]
    API --> Tenants[/tenants/]
    API --> Users[/users/]
    API --> Evidence[/evidence/]
    API --> Cases[/cases/]
    API --> Assessments[/assessments/]
    API --> RiskFactors[/risk-factors/]
    API --> Workflows[/workflows/]
    API --> Tasks[/tasks/]
    API --> Reports[/reports/]
    API --> Audit[/audit/]
    API --> Health[/health/]
    
    Auth --> Login[POST /login]
    Auth --> Refresh[POST /refresh]
    Auth --> Logout[POST /logout]
    Auth --> MFA[POST /mfa/*]
    
    Evidence --> List[GET /]
    Evidence --> Create[POST /]
    Evidence --> Get[GET /{id}]
    Evidence --> Download[GET /{id}/download]
    Evidence --> Versions[GET /{id}/versions]
    Evidence --> Link[POST /{id}/link]
    Evidence --> Unlink[DELETE /{id}/link]
    
    Cases --> List[GET /]
    Cases --> Create[POST /]
    Cases --> Get[GET /{id}]
    Cases --> Update[PATCH /{id}]
    Cases --> Evidence[GET /{id}/evidence]
    Cases --> Assessments[GET /{id}/assessments]
    Cases --> Workflows[GET /{id}/workflows]
    Cases --> Summary[GET /{id}/summary]
    
    Assessments --> List[GET /]
    Assessments --> Create[POST /]
    Assessments --> Get[GET /{id}]
    Assessments --> Versions[GET /{id}/versions]
    Assessments --> Calculate[POST /{id}/calculate]
    Assessments --> Approve[POST /{id}/approve]
    
    Workflows --> Definitions[GET/POST /definitions]
    Workflows --> Instances[GET/POST /instances]
    Workflows --> InstanceGet[GET /instances/{id}]
    Workflows --> InstanceState[GET /instances/{id}/state]
    
    Tasks --> List[GET /]
    Tasks --> Get[GET /{id}]
    Tasks --> Claim[POST /{id}/claim]
    Tasks --> Decision[POST /{id}/decision]
    Tasks --> Reassign[POST /{id}/reassign]
    Tasks --> Comments[GET/POST /{id}/comments]
```

## Integration Points

### External Collector Interface
```mermaid
sequenceDiagram
    participant Collector as External Collector
    participant API as TRACEGRID API
    participant Queue as Celery Queue
    participant Worker as Ingestion Worker
    
    Collector->>API: POST /collectors/{collector_id}/evidence (batch)
    API->>API: Validate collector credentials
    API->>Queue: Enqueue batch_ingestion (priority: high)
    API-->>Collector: 202 Accepted {batch_id}
    Worker->>Queue: Dequeue batch_ingestion
    loop For each evidence item
        Worker->>Worker: Process item (hash, store, index)
        Worker->>Audit: Log ingestion
    end
    Worker->>API: POST /collectors/{collector_id}/callback (results)
```

### SIEM Integration
```mermaid
sequenceDiagram
    participant SIEM as SIEM Platform
    participant Webhook as TRACEGRID Webhook
    participant API as TRACEGRID API
    participant Queue as Celery Queue
    
    SIEM->>Webhook: POST /webhooks/siem {alert_id, evidence_refs}
    Webhook->>API: Validate signature, rate limit
    API->>Queue: Enqueue siem_correlation
    API-->>SIEM: 200 OK
    Worker->>Queue: Dequeue siem_correlation
    Worker->>API: Fetch evidence by refs
    Worker->>API: Create/link case
    Worker->>API: Trigger assessment
```