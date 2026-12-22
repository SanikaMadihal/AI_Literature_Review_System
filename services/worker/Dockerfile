FROM python:3.11-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

COPY pyproject.toml README.md ./
COPY services ./services
COPY shared ./shared
RUN pip install --no-cache-dir ".[ai,export]"

CMD ["celery", "-A", "services.worker.celery_app.app", "worker", "--loglevel=info"]
