# TRACEGRID Backend Dockerfile
# Multi-stage build for production optimization

# Base stage - common dependencies
FROM python:3.11-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONFAULTHANDLER=1 \
    PYTHONHASHSEED=random \
    PIP_NO_CACHE_DIR=off \
    PIP_DISABLE_PIP_VERSION_CHECK=on \
    PIP_DEFAULT_TIMEOUT=100 \
    POETRY_VERSION=1.8.2

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    libffi-dev \
    libssl-dev \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user
RUN groupadd -r tracegrid && useradd -r -g tracegrid -d /app -s /sbin/nologin tracegrid

WORKDIR /app

# Builder stage - install dependencies
FROM base AS builder

# Install Poetry
RUN pip install --no-cache-dir poetry==$POETRY_VERSION

# Copy dependency files
COPY pyproject.toml ./

# Configure poetry to not create virtual env
RUN poetry config virtualenvs.create false

# Install dependencies
RUN poetry install --only=main --no-interaction --no-ansi

# Production stage
FROM base AS production

# Copy installed packages from builder
COPY --from=builder /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

# Install runtime dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    poppler-utils \
    && rm -rf /var/lib/apt/lists/*

# Create app directory and set ownership
RUN mkdir -p /app /var/log/tracegrid /tmp/tracegrid-exports && \
    chown -R tracegrid:tracegrid /app /var/log/tracegrid /tmp/tracegrid-exports

# Copy application code
COPY --chown=tracegrid:tracegrid . .

# Switch to non-root user
USER tracegrid

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# Expose port
EXPOSE 8000

# Default command (overridden by docker-compose)
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]


# Development stage
FROM base AS development

# Install Poetry
RUN pip install --no-cache-dir poetry==$POETRY_VERSION

# Copy dependency files
COPY pyproject.toml ./

# Configure poetry
RUN poetry config virtualenvs.create false

# Install all dependencies (including dev)
RUN poetry install --no-interaction --no-ansi

# Install runtime dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    poppler-utils \
    && rm -rf /var/lib/apt/lists/*

# Create app directory and set ownership
RUN mkdir -p /app /var/log/tracegrid /tmp/tracegrid-exports && \
    chown -R tracegrid:tracegrid /app /var/log/tracegrid /tmp/tracegrid-exports

# Copy application code
COPY --chown=tracegrid:tracegrid . .

# Switch to non-root user
USER tracegrid

# Expose port
EXPOSE 8000

# Default command for development with auto-reload
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]