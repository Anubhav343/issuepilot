# syntax=docker/dockerfile:1

FROM python:3.12-slim-trixie AS base
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp \
    PATH="/opt/venv/bin:$PATH"
RUN useradd --system --uid 10001 --no-create-home --shell /usr/sbin/nologin issuepilot
WORKDIR /app

FROM base AS venv
RUN python -m venv /opt/venv

FROM venv AS api-deps
COPY requirements-base.txt requirements-api.txt ./
RUN pip install --no-cache-dir -r requirements-api.txt

FROM venv AS worker-deps
COPY requirements-base.txt requirements-worker.txt ./
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.11.0 \
    && pip install --no-cache-dir -r requirements-worker.txt

FROM worker-deps AS embedder
ARG EMBEDDER_REVISION=5c38ec7c405ec4b44b94cc5a9bb96e735b38267a
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('BAAI/bge-small-en-v1.5', revision='$EMBEDDER_REVISION').save('/opt/embedder')" \
    && chmod -R a+rX /opt/embedder

FROM base AS api
COPY --from=api-deps /opt/venv /opt/venv
COPY alembic.ini ./
COPY alembic ./alembic
COPY services ./services
USER issuepilot
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=5s --start-period=30s --retries=5 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=3)"]
# Only this container migrates, so two containers never run alembic at once.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn services.webhook.app:create_app --factory --host 0.0.0.0 --port 8000"]

FROM base AS worker
ENV EMBEDDER_MODEL_DIR=/opt/embedder \
    LABELER_MODEL_DIR=/app/models/labeler \
    HF_HUB_OFFLINE=1
COPY --from=worker-deps /opt/venv /opt/venv
COPY --from=embedder /opt/embedder /opt/embedder
COPY ml ./ml
COPY services ./services
COPY models/labeler ./models/labeler
USER issuepilot
# Proves Redis is reachable, not that the worker loop is alive.
HEALTHCHECK --interval=10s --timeout=5s --start-period=60s --retries=5 \
    CMD ["python", "-c", "import os, redis; redis.Redis.from_url(os.environ['REDIS_URL'], socket_connect_timeout=3).ping()"]
CMD ["python", "-m", "services.worker.run"]
