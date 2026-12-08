FROM node:22-alpine AS frontend-builder
WORKDIR /frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    RAID_ENV=production \
    RAID_VAULT_PATH=/vault

RUN groupadd --gid 10001 appgroup && \
    useradd --uid 10001 --gid appgroup --shell /usr/sbin/nologin --create-home appuser

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=appuser:appgroup storage/ ./storage/
COPY --chown=appuser:appgroup config.yaml ./
COPY --from=frontend-builder --chown=appuser:appgroup /frontend/dist ./frontend/dist

RUN mkdir -p /vault && chown -R appuser:appgroup /vault && chmod 700 /vault

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')" || exit 1

CMD ["uvicorn", "storage.api:create_app_from_env", "--factory", "--host", "0.0.0.0", "--port", "8000"]
