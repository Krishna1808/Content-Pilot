FROM node:22-bookworm-slim AS web
WORKDIR /workspace
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
ENV NEXT_PUBLIC_SAME_ORIGIN=1 NEXT_TELEMETRY_DISABLED=1
RUN npm run build
CMD ["npm","start","--","--hostname","0.0.0.0"]

FROM python:3.12-slim AS api
WORKDIR /workspace
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/ ./
RUN mkdir -p memory outputs backups && chown -R 10001:10001 /workspace
USER 10001
CMD ["python","-m","uvicorn","main:app","--host","0.0.0.0","--port","8000","--workers","1"]
