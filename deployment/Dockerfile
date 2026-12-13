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
COPY .env.example ./.env

ENV PYTHONPATH=/app/backend
ENV NEXUS_HOST=0.0.0.0
ENV NEXUS_PORT=8000

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
