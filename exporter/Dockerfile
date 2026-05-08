# =============================================================================
# K8s Monitor Custom Exporter - Multi-stage Docker Build
# =============================================================================
# Stage 1: Builder - install dependencies and prepare the environment
# Stage 2: Runtime - minimal image with only the application code
#
# Build:  docker build -t k8s-monitor/custom-exporter:1.0.0 .
# Run:    docker run -p 8080:8080 k8s-monitor/custom-exporter:1.0.0
# =============================================================================

# ---------------------------------------------------------------------------
# Stage 1: Builder
# ---------------------------------------------------------------------------
FROM python:3.11-slim AS builder

# Security: Create non-root user
RUN groupadd --gid 1000 exporter && \
    useradd --uid 1000 --gid exporter --shell /bin/false --create-home exporter

WORKDIR /build

# Install build dependencies
RUN apt-get update && \
    apt-get install -y --no-install-recommends gcc python3-dev && \
    rm -rf /var/lib/apt/lists/*

# Copy and install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt

# ---------------------------------------------------------------------------
# Stage 2: Runtime
# ---------------------------------------------------------------------------
FROM python:3.11-slim AS runtime

LABEL maintainer="k8s-monitor"
LABEL app="custom-exporter"
LABEL version="1.0.0"

# Security: Create non-root user
RUN groupadd --gid 1000 exporter && \
    useradd --uid 1000 --gid exporter --shell /bin/false --create-home exporter

WORKDIR /app

# Copy only installed packages from builder
COPY --from=builder /root/.local /home/exporter/.local
ENV PATH=/home/exporter/.local/bin:$PATH

# Copy application source code
COPY src/ ./src/

# Set proper ownership
RUN chown -R exporter:exporter /app /home/exporter

# Switch to non-root user
USER exporter

# Expose metrics port
EXPOSE 8080

# Health check
HEALTHCHECK --interval=15s --timeout=5s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8080/health')" || exit 1

# Run the exporter
ENTRYPOINT ["python", "-m", "src.exporter"]
