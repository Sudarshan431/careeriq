FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 \
    HF_HOME=/app/.cache/huggingface

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends build-essential libpq-dev curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install -r requirements.txt

# NLP assets are fetched at build time (not per request). If these fail the app degrades gracefully, but fail loudly here.
RUN python -m spacy download en_core_web_sm
RUN python -c "import nltk; nltk.download('punkt')"

COPY app ./app
COPY alembic ./alembic
COPY alembic.ini .
COPY scripts ./scripts
COPY models ./models
# NOTE: no .env is baked into the image. Configuration comes from the environment (see .env.production.example).

RUN useradd --create-home appuser && mkdir -p /app/data/resumes /app/.cache && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 CMD curl -fsS http://localhost:8000/health/live || exit 1

# Migrations are NOT run here: with several replicas that races. Run `alembic upgrade head` as a one-shot job
# (see the `migrate` service in docker-compose.prod.yml) before starting/rolling the app.
ENV WEB_CONCURRENCY=2 FORWARDED_ALLOW_IPS=127.0.0.1
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers ${WEB_CONCURRENCY} --proxy-headers --forwarded-allow-ips=${FORWARDED_ALLOW_IPS}"]
