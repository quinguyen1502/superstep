# Backend API (FastAPI + LangGraph). Build context: ./backend
FROM python:3.12-slim AS builder
ENV PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1
# Fetch static Docker CLI (talks to mounted socket when import/Docker sandbox is enabled) and build the runtime venv.
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl \
    && rm -rf /var/lib/apt/lists/* \
    && arch="$(dpkg --print-architecture)" \
    && case "$arch" in amd64) darch=x86_64 ;; arm64) darch=aarch64 ;; *) echo "unsupported $arch" >&2; exit 1 ;; esac \
    && curl -fsSL "https://download.docker.com/linux/static/stable/${darch}/docker-27.5.1.tgz" \
       | tar -xz -C /usr/local/bin --strip-components=1 docker/docker \
    && chmod 755 /usr/local/bin/docker
WORKDIR /app
COPY pyproject.toml ./
COPY app ./app
# uv remains inside /opt/venv for the repo-import subprocess escape hatch.
RUN python -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir --prefer-binary uv -e ".[s3]" \
    && find /opt/venv -type d -name __pycache__ -exec rm -rf {} +

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    PATH="/opt/venv/bin:$PATH" \
    STUDIO_IMPORT_DIR=/data/imports STUDIO_SECRET_KEY_FILE=/data/secret.key STUDIO_DB=/data/studio.db STUDIO_STORAGE_FS_PATH=/data/storage
# git clones on the host (this image). The Docker CLI talks to a mounted socket when enabled.
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*
COPY --from=builder /usr/local/bin/docker /usr/local/bin/docker
COPY --from=builder /opt/venv /opt/venv
WORKDIR /app
COPY pyproject.toml alembic.ini ./
COPY app ./app
RUN useradd -m -u 10001 studio && mkdir -p /data && chown studio /data
USER studio
VOLUME /data
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=2).status==200 else 1)"
# Migrations (alembic upgrade head) + seed run on startup; keep one worker per container.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
