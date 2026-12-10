# Multi-stage Dockerfile for code2doc
# Stage 1: Build dependencies
FROM python:3.12-slim as builder

WORKDIR /app

# Install system dependencies for building
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Copy and install Python dependencies
COPY pyproject.toml ./
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -e .

# Stage 2: Runtime with pandoc and document processing tools
FROM python:3.12-slim as runtime

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    pandoc \
    poppler-utils \
    pngquant \
    git \
    curl \
    # WeasyPrint dependencies
    libpango-1.0-0 \
    libpangocairo-1.0-0 \
    libgdk-pixbuf2.0-0 \
    libffi-dev \
    shared-mime-info \
    # Additional fonts for PDF generation
    fonts-liberation \
    fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/*

# Copy Python packages from builder
COPY --from=builder /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

# Create non-root user
RUN useradd -m -s /bin/bash code2doc && \
    mkdir -p /workspace && \
    chown -R code2doc:code2doc /workspace

# Copy application code
COPY --chown=code2doc:code2doc . /app
WORKDIR /app

# Install application
RUN pip install --no-cache-dir -e .

# Switch to non-root user
USER code2doc

# Set working directory
WORKDIR /workspace

# Default command
ENTRYPOINT ["code2doc"]
CMD ["--help"]

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD code2doc --version || exit 1

# Labels
LABEL maintainer="code2doc team" \
      version="0.1.0" \
      description="Code to document pipeline - sync PRD and manuals from code repositories"
