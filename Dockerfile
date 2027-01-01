FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APISCOPE_DB_PATH=/data/apiscope.db

WORKDIR /app

COPY pyproject.toml uv.lock README.md ./
COPY src ./src

RUN pip install --no-cache-dir uv && \
    uv sync --frozen --no-dev && \
    mkdir -p /data && \
    useradd --create-home --shell /bin/sh appuser && \
    chown -R appuser:appuser /app /data

USER appuser

EXPOSE 8000

CMD [".venv/bin/uvicorn", "apiscope.app:app", "--host", "0.0.0.0", "--port", "8000"]
