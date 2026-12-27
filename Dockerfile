# Stage 1: build the React frontend
FROM node:22-alpine AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# Stage 2: the FastAPI backend, serving the built frontend
FROM python:3.13-slim
WORKDIR /app
COPY backend/pyproject.toml backend/
COPY backend/devhub backend/devhub
RUN pip install --no-cache-dir ./backend && rm -rf backend/build
COPY --from=frontend /build/dist /app/frontend/dist

ENV HUB_CONFIG=/config/hub.yaml \
    HUB_DB_PATH=/data/hub.db \
    HUB_STATIC_DIR=/app/frontend/dist \
    DEVHUB_NO_GH_CLI=1
RUN useradd --system --uid 10001 devhub && mkdir -p /data && chown devhub /data
USER devhub
EXPOSE 8770
CMD ["python", "-m", "devhub", "--host", "0.0.0.0", "--port", "8770"]
