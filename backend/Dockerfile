FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    MEDIA_DIR=/app/media

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Non-root user; /app/media (FileStore) and /data (legacy SQLite) stay writable.
# Named volumes mounted on these paths inherit this ownership on first use.
RUN useradd --uid 1000 --create-home app \
    && mkdir -p /app/media /data \
    && chown -R app:app /app/media /data
USER app

EXPOSE 8000

# PaaS platforms inject PORT. Keep 1 worker by default: low RAM, and reels run
# in in-process BackgroundTasks.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers ${WEB_CONCURRENCY:-1} --proxy-headers --forwarded-allow-ips='*'"]
