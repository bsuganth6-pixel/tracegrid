# TRACEGRID Architecture Documentation

## Overview

TRACEGRID is a locally deployable, investigator-controlled cybercrime intelligence platform that processes cybercrime complaint datasets, extracts digital indicators, correlates information across cases, collects permitted passive intelligence, evaluates explainable risks, generates evidence-backed investigation reports, and supports authorised human review.

## Architecture Style

**Modular Event-Driven Monolith** - A single deployable unit with well-defined internal service boundaries communicating via async message passing (Celery/Redis) and synchronous REST APIs.

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         TRACEGRID MONOLITH                                   │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │                     PRESENTATION LAYER (React/Next.js)              │    │
│  │  Dashboard │ Investigation │ Import │ Indicators │ Graph │ Reports │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│                                    │                                        │
│                                    ▼                                        │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │                      APPLICATION LAYER (FastAPI)                    │    │
│  │  Auth │ RBAC │ Cases │ Import │ Review │ Notifications │ Reports │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
│                                    │                                        │
│              ┌─────────────────────┼─────────────────────┐                 │
│              ▼                     ▼                     ▼                 │
│  ┌───────────────────┐  ┌───────────────────┐  ┌───────────────────┐      │
│  │  INTELLIGENCE     │  │      AI           │  │    DATA           │      │
│  │  LAYER            │  │    LAYER          │  │    LAYER          │      │
│  │  • Parser         │  │  • Supervisor     │  │  • PostgreSQL     │      │
│  │  • Extractor      │  │  • Specialists    │  │  • MinIO          │      │
│  │  • Classifier     │  │  • Orchestration  │  │  • Redis          │      │
│  │  • Correlator     │  │  • Structured     │  │  • Celery         │      │
│  │  • Enrichment     │  │    Output         │  │  • Audit Log      │      │
│  │  • Risk Scoring   │  │                   │  │                   │      │
│  └───────────────────┘  └───────────────────┘  └───────────────────┘      │
│                                    │                                        │
│                                    ▼                                        │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │                      SECURITY LAYER                                 │    │
│  │  RBAC │ Input Validation │ Network Isolation │ Evidence Integrity │    │
│  │  AI Permissions │ Audit Logging │ Secrets Management               │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────────────────────┘
```

## Technology Stack

### Backend
| Component | Technology | Version | Purpose |
|-----------|------------|---------|---------|
| API Framework | FastAPI | 0.109+ | Async REST API with OpenAPI |
| ORM | SQLAlchemy | 2.0+ | Async database operations |
| Database | PostgreSQL | 16+ | Primary data store with JSONB |
| Cache/Queue | Redis | 7.2+ | Caching, pub/sub, Celery broker |
| Task Queue | Celery | 5.3+ | Background job processing |
| Auth | PASETO + JWT | - | Stateless authentication |
| Validation | Pydantic | 2.5+ | Request/response validation |
| AI Runtime | Ollama | Latest | Local LLM inference |
| Orchestration | LangGraph | 0.0.40+ | Agent workflow orchestration |

### Frontend
| Component | Technology | Version | Purpose |
|-----------|------------|---------|---------|
| Framework | Next.js | 14.2+ | React framework with App Router |
| Language | TypeScript | 5.4+ | Type-safe development |
| Styling | Tailwind CSS | 3.4+ | Utility-first CSS |
| UI Components | Radix UI + shadcn/ui | Latest | Accessible primitives |
| State Management | TanStack Query | 5.28+ | Server state management |
| Graph Visualization | Cytoscape.js | 3.30+ | Entity relationship graphs |
| Forms | React Hook Form + Zod | Latest | Form validation |

### Infrastructure
| Component | Technology | Purpose |
|-----------|------------|---------|
| Containerization | Docker + Docker Compose | Local development & deployment |
| Reverse Proxy | Nginx | TLS termination, routing |
| Object Storage | MinIO | S3-compatible evidence storage |
| Local LLM | Ollama | Air-gapped AI inference |

## Core Principles

### 1. Evidence First
Every intelligence claim must be traceable to an original complaint, observation, approved intelligence provider, or collected artifact. Never fabricate evidence.

### 2. Human-in-the-Loop
AI may extract, correlate, classify, recommend, and explain. Only authorised human investigators can approve operational decisions. No automatic criminality determination, suspect identity attribution, or legal notice issuance.

### 3. Local-First Architecture
Raw complaint information remains within the authorised local environment. Use local AI inference by default. Never transmit sensitive complaint records to public LLM APIs.

### 4. Security by Design
Treat every uploaded file, URL, website response, external API response, and AI-generated output as untrusted.

### 5. Explainability
Every risk score must show its contributing evidence and calculation. Risk and confidence are different measurements.

### 6. Reproducibility
Every import, enrichment job, risk assessment, and human decision must have a traceable identifier and timestamp.

### 7. Production Engineering
Strict schemas, type checking, database migrations, automated tests, structured logging, clear exception handling, and documented interfaces.

### 8. No Fake Completion
A button must perform its actual function. An API response must reflect actual processing. A dashboard metric must come from real persisted data.

## Data Flow Overview

### Phase A: Investigator Authentication
```
Login → Token Validation → Permission Check → Dashboard Metrics → Audit Log
```

### Phase B: Investigation Creation
```
Create Investigation → Assign Reference → Set Status → Assign Team → Add Docs → History
```

### Phase C: NCRP Data Ingestion
```
File Upload → Signature Verification → MIME/Extension Validation → Size/Row Limits
    → Structure Validation → Header Recognition → Row Validation → Duplicate Detection
    → SHA-256 Calculation → Artifact Preservation → Import Job → Status Updates
```

### Phase D: Indicator Extraction
```
Complaint Text → URL/Domain/Handle/UPI Extraction → Canonicalization → Normalization
    → Public Suffix List → Duplicate Detection → Format Validation → Source Mapping
    → Provenance Tracking
```

### Phase E: Fraud Classification
```
Complaint Text + Indicators + History → Text Cleaning → Deterministic Rules
    → Pattern Detection → Local NLP → Confidence Calibration → Category Suggestion
    → Human Confirmation
```

### Phase F: Cross-Case Correlation
```
Indicators → Exact Match → Canonical URL Match → Domain Similarity
    → Look-alike Domain → Handle Match → UPI Match → Infrastructure → Temporal
    → Relationship Graph
```

### Phase G: Passive Intelligence Enrichment
```
Indicators → DNS/RDAP/SSL/Threat Intel Connectors → Structured Results
    → Provider Metadata → Success/Failure Tracking → Partial Failure Handling
```

### Phase H: Safe Website Capture
```
URL → Allowlist Check → IP Classification → DNS Rebinding Defense
    → Redirect Validation → Network Isolation → Disposable Browser
    → Screenshot + Metadata → Untrusted Evidence Storage
```

### Phase I: Evidence Management
```
Evidence → SHA-256 Hash → Storage Key → Collector Version → Provenance
    → Verification Status → Integrity Service → Tamper-Evident Audit
```

### Phase J: Risk Scoring
```
Signals → Weighted Calculation → Severity Adjustment → Reliability Adjustment
    → Freshness Adjustment → 0-100 Score → Bands (Low/Medium/High/Critical)
    → Explanation Generation
```

### Phase K: Investigator Review
```
Evidence + Indicators + Correlations + Enrichment + Risk Score
    → Review Workspace → Accept/Reject/Modify/Request Analysis
    → Decision Record → Audit Trail
```

### Phase L: Notice Drafting
```
Verified Evidence → Template → Draft Notice → Investigation Reference
    → Evidence References → Legal Template → Requested Action
    → Approval Workflow → Human + Legal Review
```

### Phase M: Continuous Monitoring
```
Registered Indicators → Scheduled Observation → DNS/Cert/Content Changes
    → New Complaint Associations → Timestamped Observations → Alerts
```

### Phase N: Reporting
```
Investigation Data → Templates → PDF/CSV/XLSX → Source References
    → Timestamps → Formula Injection Protection
```

## Database Schema Overview

### Core Entities
- **Users** - Investigators with RBAC roles/permissions
- **Investigations** - Case containers with status, priority, team
- **Complaints** - NCRP-style complaint records with rows
- **Indicators** - URLs, domains, handles, UPIs, IPs, emails, phones
- **Correlations** - Cross-case indicator relationships
- **Enrichment** - Passive intelligence results from providers
- **Evidence** - Immutable artifacts with chain of custody
- **Risk Scores** - Deterministic 0-100 scores with explanations
- **Reviews** - Human approval workflows
- **Notices** - Section 79(3)(b) draft notices
- **Monitoring** - Scheduled indicator observations
- **Audit Log** - Tamper-evident event store

### Key Relationships
```
Investigation 1:N Complaint
Investigation 1:N Indicator
Investigation 1:N Correlation
Investigation 1:N EnrichmentJob
Investigation 1:N Evidence
Investigation 1:N RiskScore
Investigation 1:N ReviewDecision
Investigation 1:N NoticeDraft
Investigation 1:N MonitoredIndicator

Complaint 1:N ComplaintRow
Complaint 1:N Indicator
Complaint 1:N Evidence

Indicator 1:N Correlation (both directions)
Indicator 1:N EnrichmentResult
Indicator 1:N Evidence
Indicator 1:N RiskSignal
Indicator 1:N MonitoredIndicator

RiskScore 1:N RiskSignal
RiskScore 1:N ScoreExplanation

EnrichmentJob 1:N EnrichmentResult
```

## Security Boundaries

```
┌─────────────────────────────────────────────────────────────────────┐
│                      TRUST ZONE: INTERNAL                            │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐              │
│  │ Application  │  │  Database    │  │   Message    │              │
│  │  Services    │  │  Cluster     │  │    Bus       │              │
│  └──────────────┘  └──────────────┘  └──────────────┘              │
└─────────────────────────────────────────────────────────────────────┘
                              │
                    ┌─────────┴─────────┐
                    ▼                   ▼
           ┌─────────────────┐   ┌─────────────────┐
           │  DMZ: API GW    │   │  DMZ: Static    │
           │  (WAF, TLS)     │   │  Assets (CDN)   │
           └─────────────────┘   └─────────────────┘
                    │                   │
                    ▼                   ▼
           ┌─────────────────────────────────────────┐
           │           TRUST ZONE: EXTERNAL          │
           │  Users, Integrations, Collectors        │
           └─────────────────────────────────────────┘
```

## Deployment Architecture

### Development (Docker Compose)
```yaml
Services:
  - postgres:16-alpine (port 5432)
  - redis:7-alpine (port 6379)
  - minio:latest (ports 9000, 9001)
  - ollama:latest (port 11434)
  - backend: FastAPI (port 8000)
  - celery-worker: Background tasks
  - celery-beat: Scheduled tasks
  - nginx: Reverse proxy (ports 80, 443)
  - frontend: Next.js (port 3000)
```

### Production (Kubernetes)
- **API**: 3+ replicas, HPA based on CPU/queue depth
- **Workers**: KEDA autoscaling based on queue depth
- **PostgreSQL**: Primary + 2 replicas, PgBouncer pooling
- **Redis**: Cluster mode or Sentinel
- **MinIO**: Distributed mode (4+ nodes)
- **Monitoring**: Prometheus + Grafana + Loki + Tempo

## Configuration Management

All configuration via environment variables with Pydantic Settings:
- `.env` for local development
- Kubernetes secrets for production
- Feature flags for gradual rollout
- No hardcoded secrets in code

## Observability

- **Metrics**: Prometheus exporters on all services
- **Logging**: Structured JSON logs via structlog
- **Tracing**: OpenTelemetry (planned)
- **Alerting**: Alertmanager with webhook integrations
- **Audit**: Immutable append-only log with hash chaining

## Current Implementation Status

### Completed (from audit)
- ✅ Database models (14 model files covering all core entities)
- ✅ Configuration management with Pydantic Settings
- ✅ Database setup with SQLAlchemy async + Alembic ready
- ✅ Docker Compose with all services
- ✅ Multi-stage Dockerfile (base/builder/production/development)
- ✅ Database initialization script with extensions
- ✅ Comprehensive documentation (8 markdown files)
- ✅ Frontend package.json with all dependencies
- ✅ TypeScript config with strict mode
- ✅ Tailwind config with design system

### In Progress / Missing
- ❌ FastAPI application entry point (`app/main.py`)
- ❌ API route definitions (`app/api/v1/`)
- ❌ Pydantic schemas (`app/schemas/`)
- ❌ Core business logic services
- ❌ Celery app and task definitions
- ❌ Authentication/authorization implementation
- ❌ Alembic migrations
- ❌ Frontend application code (pages, components)
- ❌ Test suite
- ❌ CI/CD pipeline

## Next Steps

1. **Create FastAPI application structure** - main.py, routing, middleware
2. **Implement authentication & RBAC** - PASETO tokens, permissions
3. **Build API endpoints** - CRUD for all entities
4. **Create Celery tasks** - ingestion, extraction, enrichment, scoring
5. **Implement indicator extraction pipeline** - regex + LLM hybrid
6. **Build correlation engine** - exact/fuzzy matching algorithms
7. **Develop risk scoring engine** - deterministic weighted calculation
8. **Create frontend pages** - dashboard, investigation, import, graph
9. **Add comprehensive test coverage** - unit, integration, E2E
10. **Set up CI/CD** - GitHub Actions with quality gates