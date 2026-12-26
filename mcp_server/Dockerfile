# Build context: repository root
# docker build -f mcp_server/Dockerfile -t twiggy-genie-mcp .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONPATH=/app \
    MCP_HOST=0.0.0.0 \
    PORT=8001

WORKDIR /app

RUN addgroup --system appgroup && adduser --system --ingroup appgroup appuser

COPY mcp_server/requirements.txt /app/mcp_server/requirements.txt
RUN pip install --upgrade pip && pip install -r /app/mcp_server/requirements.txt

COPY mcp_server /app/mcp_server

RUN chown -R appuser:appgroup /app
USER appuser

EXPOSE 8001

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import os, urllib.request; port = os.getenv('PORT') or os.getenv('MCP_PORT', '8001'); urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=3)"

CMD ["python", "-m", "mcp_server.app.server"]
