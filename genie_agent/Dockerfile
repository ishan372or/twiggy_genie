# Build context: repository root
# docker build -f genie_agent/Dockerfile -t twiggy-genie-agent .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app \
    PORT=8002

WORKDIR /app

RUN addgroup --system appgroup && adduser --system --ingroup appgroup appuser

COPY genie_agent/requirements.txt /app/genie_agent/requirements.txt
RUN pip install --upgrade pip && pip install -r /app/genie_agent/requirements.txt

COPY genie_agent /app/genie_agent

RUN chown -R appuser:appgroup /app
USER appuser

EXPOSE 8002

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import os, urllib.request; port = os.getenv('PORT', '8002'); urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=3)"

CMD ["sh", "-c", "exec uvicorn genie_agent.app.main:app --host 0.0.0.0 --port ${PORT:-8002}"]
