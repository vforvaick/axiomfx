# Multi-stage Dockerfile for AxiomFX Trading System
# Production-optimized with security best practices

# Build stage - Install dependencies and compile if needed
FROM python:3.11-slim as builder

# Set build arguments
ARG PYTHON_VERSION=3.11
ARG BUILD_DATE
ARG VCS_REF
ARG VERSION=1.0.0

# Labels for metadata
LABEL org.opencontainers.image.created="${BUILD_DATE}" \
      org.opencontainers.image.authors="AxiomFX Team" \
      org.opencontainers.image.url="https://github.com/axiomfx/axiomfx" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.revision="${VCS_REF}" \
      org.opencontainers.image.title="AxiomFX Trading System" \
      org.opencontainers.image.description="Production-grade autonomous FX trading system"

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    gcc \
    g++ \
    curl \
    wget \
    git \
    libpq-dev \
    libta-lib0 \
    libta-lib-dev \
    && rm -rf /var/lib/apt/lists/*

# Create virtual environment
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy requirements and install Python dependencies
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --upgrade pip setuptools wheel && \
    pip install --no-cache-dir -r /tmp/requirements.txt

# Runtime stage - Minimal production image
FROM python:3.11-slim as production

# Install only runtime dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    libta-lib0 \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user for security
RUN groupadd -r axiomfx && useradd -r -g axiomfx axiomfx

# Copy virtual environment from builder
COPY --from=builder /opt/venv /opt/venv

# Set environment variables
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app \
    APP_HOME=/app

# Create app directory
WORKDIR $APP_HOME

# Copy application code
COPY --chown=axiomfx:axiomfx . $APP_HOME

# Create necessary directories
RUN mkdir -p /app/data /app/logs /app/config && \
    chown -R axiomfx:axiomfx /app

# Switch to non-root user
USER axiomfx

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
    CMD python -c "import sys; sys.exit(0)" || exit 1

# Default command (can be overridden)
CMD ["python", "-m", "core.paper_trading"]

# Development stage - Include dev tools
FROM production as development

# Switch back to root for installing dev tools
USER root

# Install development dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    vim \
    less \
    procps \
    && rm -rf /var/lib/apt/lists/*

# Install dev Python packages
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir \
    ipython \
    ipdb \
    pytest-watch \
    black \
    flake8 \
    mypy

# Switch back to axiomfx user
USER axiomfx

# Override command for development
CMD ["python", "-m", "pytest", "tests/", "-v", "--cov=."]
