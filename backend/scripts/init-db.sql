-- TRACEGRID Database Initialization Script
-- This script runs on first PostgreSQL container startup

-- Create extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";
CREATE EXTENSION IF NOT EXISTS "btree_gin";
CREATE EXTENSION IF NOT EXISTS "btree_gist";

-- Create schemas
CREATE SCHEMA IF NOT EXISTS tracegrid;
CREATE SCHEMA IF NOT EXISTS audit;

-- Set search path
ALTER DATABASE tracegrid SET search_path = tracegrid, public;

-- Create custom types
CREATE TYPE tracegrid.organization_status AS ENUM ('active', 'inactive', 'suspended', 'pending_verification');
CREATE TYPE tracegrid.user_role AS ENUM ('owner', 'admin', 'analyst', 'viewer', 'api_user');
CREATE TYPE tracegrid.user_status AS ENUM ('active', 'inactive', 'pending', 'locked', 'deleted');
CREATE TYPE tracegrid.asset_type AS ENUM ('domain', 'subdomain', 'ip_address', 'cidr', 'asn', 'certificate', 'technology', 'service', 'email', 'phone', 'person', 'organization', 'code_repo', 'cloud_bucket', 'database', 'api_endpoint');
CREATE TYPE tracegrid.asset_status AS ENUM ('discovered', 'verified', 'monitored', 'ignored', 'false_positive', 'decommissioned');
CREATE TYPE tracegrid.severity_level AS ENUM ('critical', 'high', 'medium', 'low', 'info');
CREATE TYPE tracegrid.finding_status AS ENUM ('open', 'in_progress', 'resolved', 'false_positive', 'risk_accepted', 'wont_fix');
CREATE TYPE tracegrid.scan_type AS ENUM ('dns', 'whois', 'ssl', 'port', 'web', 'api', 'cloud', 'code', 'passive', 'active');
CREATE TYPE tracegrid.scan_status AS ENUM ('pending', 'running', 'completed', 'failed', 'cancelled', 'partial');
CREATE TYPE tracegrid.relationship_type AS ENUM ('contains', 'hosts', 'resolves_to', 'uses', 'depends_on', 'related_to', 'owned_by', 'managed_by', 'certified_by', 'signed_by');
CREATE TYPE tracegrid.alert_severity AS ENUM ('critical', 'high', 'medium', 'low', 'info');
CREATE TYPE tracegrid.alert_status AS ENUM ('new', 'acknowledged', 'investigating', 'resolved', 'dismissed');
CREATE TYPE tracegrid.notification_channel AS ENUM ('email', 'webhook', 'slack', 'pagerduty', 'teams');
CREATE TYPE tracegrid.export_format AS ENUM ('json', 'csv', 'excel', 'pdf', 'graphml', 'gexf');
CREATE TYPE tracegrid.export_status AS ENUM ('pending', 'processing', 'completed', 'failed');

-- Grant permissions
GRANT USAGE ON SCHEMA tracegrid TO tracegrid;
GRANT USAGE ON SCHEMA audit TO tracegrid;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA tracegrid TO tracegrid;
GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA audit TO tracegrid;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA tracegrid TO tracegrid;
GRANT ALL PRIVILEGES ON ALL SEQUENCES IN SCHEMA audit TO tracegrid;

-- Set default privileges for future objects
ALTER DEFAULT PRIVILEGES IN SCHEMA tracegrid GRANT ALL ON TABLES TO tracegrid;
ALTER DEFAULT PRIVILEGES IN SCHEMA tracegrid GRANT ALL ON SEQUENCES TO tracegrid;
ALTER DEFAULT PRIVILEGES IN SCHEMA audit GRANT ALL ON TABLES TO tracegrid;
ALTER DEFAULT PRIVILEGES IN SCHEMA audit GRANT ALL ON SEQUENCES TO tracegrid;

-- Create audit trigger function
CREATE OR REPLACE FUNCTION audit.audit_trigger_function()
RETURNS TRIGGER AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO audit.log (table_name, operation, new_data, changed_by, changed_at)
        VALUES (TG_TABLE_NAME, TG_OP, row_to_json(NEW), current_user, now());
        RETURN NEW;
    ELSIF TG_OP = 'UPDATE' THEN
        INSERT INTO audit.log (table_name, operation, old_data, new_data, changed_by, changed_at)
        VALUES (TG_TABLE_NAME, TG_OP, row_to_json(OLD), row_to_json(NEW), current_user, now());
        RETURN NEW;
    ELSIF TG_OP = 'DELETE' THEN
        INSERT INTO audit.log (table_name, operation, old_data, changed_by, changed_at)
        VALUES (TG_TABLE_NAME, TG_OP, row_to_json(OLD), current_user, now());
        RETURN OLD;
    END IF;
    RETURN NULL;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

-- Create updated_at trigger function
CREATE OR REPLACE FUNCTION tracegrid.update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql SECURITY DEFINER;

-- Create audit.log table
CREATE TABLE IF NOT EXISTS audit.log (
    id BIGSERIAL PRIMARY KEY,
    table_name VARCHAR(255) NOT NULL,
    operation VARCHAR(10) NOT NULL,
    old_data JSONB,
    new_data JSONB,
    changed_by VARCHAR(255),
    changed_at TIMESTAMPTZ DEFAULT now()
);

CREATE INDEX idx_audit_log_table_name ON audit.log(table_name);
CREATE INDEX idx_audit_log_changed_at ON audit.log(changed_at DESC);
CREATE INDEX idx_audit_log_changed_by ON audit.log(changed_by);