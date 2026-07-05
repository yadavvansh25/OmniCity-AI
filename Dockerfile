# ═══════════════════════════════════════════════════════
# OmniCity AI — Dockerfile
# Multi-stage build for minimal production image
# ═══════════════════════════════════════════════════════

FROM python:3.12-slim AS base

# System dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Create non-root user for security
RUN groupadd -r omnicityai && useradd -r -g omnicityai omnicityai

WORKDIR /app

# ── Install Python deps first (layer cache) ──────────────────
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

# ── Copy application code ────────────────────────────────────
COPY backend/ ./backend/

# Set ownership
RUN chown -R omnicityai:omnicityai /app
USER omnicityai

# Cloud Run injects PORT env var (default 8080)
ENV PORT=8080
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

EXPOSE 8080

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
    CMD curl -f http://localhost:${PORT}/health || exit 1

CMD ["sh", "-c", "uvicorn backend.main:app --host 0.0.0.0 --port ${PORT} --workers 2 --log-level info"]
