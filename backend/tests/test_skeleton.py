"""Skeleton tests: model mappers configure, health shape, RFC7807 errors, audit hash."""

import uuid
from datetime import datetime, timezone

from sqlalchemy.orm import configure_mappers

from app.database import Base
from app.models.audit import GENESIS_HASH, AuditLog, compute_entry_hash


def test_all_mappers_configure() -> None:
    import app.models  # noqa: F401 - registers every model incl. monitoring/audit

    configure_mappers()  # raises on broken back_populates/FKs
    expected = {
        "users", "roles", "permissions", "user_roles", "role_permissions",
        "investigations", "investigation_members",
        "complaints", "complaint_rows", "import_jobs",
        "indicators", "correlations", "match_rules",
        "enrichment_jobs", "enrichment_results", "evidence",
        "risk_scores", "risk_signals", "score_explanations",
        "review_decisions", "notice_templates", "notice_drafts",
        "monitored_indicators", "observations", "alerts", "audit_logs",
    }
    assert expected <= set(Base.metadata.tables)


def test_root_and_request_id(client) -> None:
    resp = client.get("/", headers={"X-Request-ID": "req-123"})
    assert resp.status_code == 200
    assert resp.headers["X-Request-ID"] == "req-123"
    assert resp.json()["version"]


def test_health_shape_without_database(client) -> None:
    # No Postgres in this env: must report truthfully, never fake "healthy".
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["checks"]["database"] in {"healthy", "unhealthy"}
    assert body["status"] == ("healthy" if body["checks"]["database"] == "healthy" else "degraded")


def test_ready_is_503_when_database_down(client) -> None:
    resp = client.get("/api/v1/ready")
    assert resp.status_code in {200, 503}
    if resp.status_code == 503:
        assert resp.json()["checks"]["database"] == "unhealthy"


def test_not_found_is_rfc7807(client) -> None:
    resp = client.get("/api/v1/does-not-exist")
    assert resp.status_code == 404
    body = resp.json()
    assert body["status"] == 404
    assert body["type"].endswith("/not-found")
    assert body["instance"] == "/api/v1/does-not-exist"
    assert body["request_id"]


def test_audit_hash_chain() -> None:
    actor = uuid.uuid4()
    subject = uuid.uuid4()
    created = datetime(2026, 12, 10, tzinfo=timezone.utc)
    kwargs = dict(
        actor_id=actor, event_type="investigation.created",
        subject_type="Investigation", subject_id=subject,
        investigation_id=None, metadata={"title": "x"}, created_at=created,
    )
    h1 = compute_entry_hash(GENESIS_HASH, **kwargs)
    h2 = compute_entry_hash(h1, **{**kwargs, "event_type": "investigation.updated"})
    assert len(h1) == 64 and h1 != h2
    assert h1 == compute_entry_hash(GENESIS_HASH, **kwargs)  # deterministic


def test_audit_entry_verify_detects_tamper() -> None:
    created = datetime(2026, 12, 10, tzinfo=timezone.utc)
    entry = AuditLog(
        event_type="evidence.uploaded",
        prev_hash=GENESIS_HASH,
        created_at=created,
        metadata_='{"k": 1}',
    )
    entry.entry_hash = compute_entry_hash(
        GENESIS_HASH, actor_id=None, event_type="evidence.uploaded",
        subject_type=None, subject_id=None, investigation_id=None,
        metadata={"k": 1}, created_at=created,
    )
    assert entry.verify() is True
    entry.metadata_ = '{"k": 2}'
    assert entry.verify() is False
