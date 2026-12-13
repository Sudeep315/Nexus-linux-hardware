# Stage 1: Build React + TypeScript frontend
FROM node:20-slim AS frontend-builder

WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: FastAPI backend + Linux hardware inspection runtime
FROM python:3.12-slim

WORKDIR /app

# Install read-only Linux hardware inspection tools
RUN apt-get update && apt-get install -y --no-install-recommends \
    pciutils \
    dmidecode \
    lm-sensors \
    util-linux \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY backend ./backend
COPY --from=frontend-builder /frontend/dist ./frontend/dist
COPY .env.example ./.env

RUN useradd -m -u 10001 nexus \
    && mkdir -p /app/data \
    && chown -R nexus:nexus /app

USER nexus

ENV PYTHONPATH=/app/backend
ENV NEXUS_ENV=production
ENV NEXUS_HOST=0.0.0.0
ENV PORT=8000

EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
