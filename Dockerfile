FROM python:3.12-slim

WORKDIR /app
COPY . /app

ENV PYTHONUNBUFFERED=1 \
    STRICT_AUTH=1 \
    PROD_DEFAULT_PASSWORD=BeijingAI@2026 \
    PORT=8765

RUN python scripts/build_standalone_html.py

EXPOSE 8765
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8765/api/v1/health')" || exit 1

CMD ["python", "scripts/live_sync_server.py", "--host", "0.0.0.0", "--port", "8765", "--strict-auth"]
