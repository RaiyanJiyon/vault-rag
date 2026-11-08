# VaultRAG — Deployment Guide

## Document Control

| Field | Value |
|---|---|
| Document Title | VaultRAG — Deployment Guide |
| SDLC Phase | Step 7 — Deployment |
| Version | 1.0 |
| Status | Draft |
| Date | 2026-11-06 |
| Owner | Raiyan Jiyon |

---

## 1. Overview

This document covers the deployment of VaultRAG v0.1 using **Docker Compose** on a customer-controlled Linux host. All services run in an isolated Docker network with no dependency on external internet services for core functionality.

### Services Overview

| Service | Image | Port (internal) | Port (host) |
|---|---|---|---|
| `frontend` | Custom (Nginx + React build) | 80 | 80 / 443 |
| `api` | Custom (FastAPI + Uvicorn) | 8000 | 8000 (optional) |
| `postgres` | `postgres:16-alpine` | 5432 | — |
| `qdrant` | `qdrant/qdrant:latest` | 6333/6334 | — |
| `elasticsearch` | `elasticsearch:8.14.0` | 9200 | — |
| `ollama` | `ollama/ollama:latest` | 11434 | — |

---

## 2. Prerequisites

### 2.1 Host Requirements

| Resource | Minimum | Recommended |
|---|---|---|
| CPU | 4 cores | 8+ cores |
| RAM | 8 GB | 16+ GB |
| Disk | 40 GB | 100+ GB (for documents + models) |
| OS | Ubuntu 22.04 LTS | Ubuntu 24.04 LTS |
| Docker | 24.0+ | Latest stable |
| Docker Compose | 2.24+ | Latest stable |
| GPU | Optional | NVIDIA GPU (for fast LLM inference) |

### 2.2 Software Requirements

Install Docker Engine and Docker Compose plugin:

```bash
# Install Docker (Ubuntu)
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker $USER
newgrp docker

# Verify
docker --version        # Docker version 24+
docker compose version  # Docker Compose version 2.x
```

For GPU support (optional — NVIDIA only):
```bash
# Install NVIDIA Container Toolkit
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey | sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
# Follow NVIDIA docs for complete setup
```

---

## 3. Configuration

### 3.1 Environment Variables

Copy the example environment file and fill in values:

```bash
cp deploy/.env.example deploy/.env
```

**`deploy/.env.example`**:
```env
# ============================================================
# VaultRAG — Environment Configuration
# NEVER commit .env to version control
# ============================================================

# --- PostgreSQL ---
POSTGRES_DB=vaultrag
POSTGRES_USER=vaultrag_user
POSTGRES_PASSWORD=CHANGE_ME_STRONG_PASSWORD
DATABASE_URL=postgresql+asyncpg://vaultrag_user:CHANGE_ME_STRONG_PASSWORD@postgres:5432/vaultrag

# --- JWT ---
JWT_SECRET_KEY=CHANGE_ME_GENERATE_WITH_openssl_rand_-hex_32
JWT_ALGORITHM=HS256
JWT_ACCESS_TOKEN_EXPIRE_MINUTES=1440

# --- Qdrant ---
QDRANT_HOST=qdrant
QDRANT_PORT=6333
QDRANT_COLLECTION=vaultrag_chunks

# --- Elasticsearch ---
ELASTICSEARCH_URL=http://elasticsearch:9200
ELASTICSEARCH_INDEX=vaultrag_chunks
# Optional: set ES user/password if security enabled
# ELASTICSEARCH_USERNAME=elastic
# ELASTICSEARCH_PASSWORD=CHANGE_ME

# --- Ollama ---
OLLAMA_HOST=http://ollama:11434
OLLAMA_MODEL=llama3.1:8b

# --- Embedding ---
EMBEDDING_MODEL=all-MiniLM-L6-v2

# --- PII Redaction ---
REDACTION_CONFIDENCE_THRESHOLD=0.80

# --- File Upload ---
MAX_FILE_SIZE_BYTES=52428800

# --- Application ---
APP_ENV=production
LOG_LEVEL=INFO
SECRET_KEY=CHANGE_ME_GENERATE_WITH_openssl_rand_-hex_32
CORS_ORIGINS=["https://your-domain.internal"]

# --- TLS (for Nginx) ---
TLS_CERT_PATH=/etc/ssl/certs/vaultrag.crt
TLS_KEY_PATH=/etc/ssl/private/vaultrag.key
```

> **Security**: Generate strong secrets:
> ```bash
> openssl rand -hex 32   # For JWT_SECRET_KEY and SECRET_KEY
> openssl rand -base64 24  # For DB passwords
> ```

---

## 4. Docker Compose Configuration

### 4.1 `docker-compose.yml`

```yaml
version: "3.9"

services:

  # ── Frontend (Nginx + React Build) ──────────────────────────
  frontend:
    build:
      context: ../frontend
      dockerfile: Dockerfile
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ${TLS_CERT_PATH}:/etc/ssl/certs/vaultrag.crt:ro
      - ${TLS_KEY_PATH}:/etc/ssl/private/vaultrag.key:ro
    depends_on:
      api:
        condition: service_healthy
    networks:
      - vaultrag_net
    restart: unless-stopped

  # ── Backend API (FastAPI) ────────────────────────────────────
  api:
    build:
      context: ../backend
      dockerfile: Dockerfile
    env_file: .env
    depends_on:
      postgres:
        condition: service_healthy
      qdrant:
        condition: service_healthy
      elasticsearch:
        condition: service_healthy
      ollama:
        condition: service_started
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
      interval: 30s
      timeout: 10s
      retries: 5
      start_period: 30s
    networks:
      - vaultrag_net
    restart: unless-stopped
    volumes:
      - upload_tmp:/tmp/vaultrag/uploads

  # ── PostgreSQL ───────────────────────────────────────────────
  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_DB: ${POSTGRES_DB}
      POSTGRES_USER: ${POSTGRES_USER}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD}
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER} -d ${POSTGRES_DB}"]
      interval: 10s
      timeout: 5s
      retries: 5
    networks:
      - vaultrag_net
    restart: unless-stopped

  # ── Qdrant (Vector Database) ─────────────────────────────────
  qdrant:
    image: qdrant/qdrant:latest
    volumes:
      - qdrant_data:/qdrant/storage
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:6333/healthz"]
      interval: 10s
      timeout: 5s
      retries: 5
    networks:
      - vaultrag_net
    restart: unless-stopped

  # ── Elasticsearch ─────────────────────────────────────────────
  elasticsearch:
    image: elasticsearch:8.14.0
    environment:
      - discovery.type=single-node
      - xpack.security.enabled=false   # Enable for production with TLS
      - ES_JAVA_OPTS=-Xms1g -Xmx2g
    volumes:
      - es_data:/usr/share/elasticsearch/data
    healthcheck:
      test: ["CMD-SHELL", "curl -s http://localhost:9200/_cluster/health | grep -q '\"status\":\"green\"\\|\"status\":\"yellow\"'"]
      interval: 30s
      timeout: 10s
      retries: 10
      start_period: 60s
    networks:
      - vaultrag_net
    restart: unless-stopped
    ulimits:
      memlock:
        soft: -1
        hard: -1

  # ── Ollama (Local LLM Runtime) ────────────────────────────────
  ollama:
    image: ollama/ollama:latest
    volumes:
      - ollama_models:/root/.ollama
    networks:
      - vaultrag_net
    restart: unless-stopped
    # Uncomment for GPU support:
    # deploy:
    #   resources:
    #     reservations:
    #       devices:
    #         - driver: nvidia
    #           count: 1
    #           capabilities: [gpu]

volumes:
  postgres_data:
  qdrant_data:
  es_data:
  ollama_models:
  upload_tmp:

networks:
  vaultrag_net:
    driver: bridge
    internal: false   # Set true to fully isolate from host network (requires outbound proxy for model pull)
```

---

## 5. Deployment Steps

### 5.1 First-Time Deployment

```bash
# 1. Clone the repository
git clone https://github.com/your-org/vault-rag-core.git
cd vault-rag-core/deploy

# 2. Configure environment
cp .env.example .env
# Edit .env with your values (secrets, passwords, domain)
nano .env

# 3. Build all images
docker compose build

# 4. Start all services (detached)
docker compose up -d

# 5. Wait for health checks to pass (allow ~90 seconds for ES to initialize)
docker compose ps

# 6. Run database migrations
docker compose exec api alembic upgrade head

# 7. Download the LLM model (required before first query)
docker compose exec ollama ollama pull llama3.1:8b

# 8. Create the initial admin user
docker compose exec api python -m app.cli create-admin \
  --email admin@company.com \
  --password CHANGE_ME_ADMIN_PASSWORD

# 9. Verify the deployment
curl http://localhost:8000/health
curl http://localhost:8000/ready
```

### 5.2 TLS/HTTPS Setup

Place your TLS certificate and private key at the paths referenced in `.env`:

```bash
# Self-signed (development only)
openssl req -x509 -nodes -days 365 -newkey rsa:4096 \
  -keyout /etc/ssl/private/vaultrag.key \
  -out /etc/ssl/certs/vaultrag.crt \
  -subj "/CN=vaultrag.internal"

# Production: use your corporate CA or Let's Encrypt (internal ACME)
```

**Nginx TLS configuration** (`frontend/nginx.conf`):
```nginx
server {
    listen 80;
    server_name vaultrag.internal;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl;
    server_name vaultrag.internal;

    ssl_certificate     /etc/ssl/certs/vaultrag.crt;
    ssl_certificate_key /etc/ssl/private/vaultrag.key;
    ssl_protocols       TLSv1.3;
    ssl_ciphers         ECDHE-ECDSA-AES256-GCM-SHA384:ECDHE-RSA-AES256-GCM-SHA384;
    ssl_prefer_server_ciphers on;

    # Security headers
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
    add_header X-Frame-Options DENY always;
    add_header X-Content-Type-Options nosniff always;
    add_header Content-Security-Policy "default-src 'self'; script-src 'self'; connect-src 'self';" always;

    location / {
        root /usr/share/nginx/html;
        try_files $uri $uri/ /index.html;
    }

    location /api/ {
        proxy_pass http://api:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # SSE streaming support
        proxy_buffering off;
        proxy_cache off;
        proxy_read_timeout 300s;
    }
}
```

---

## 6. Updating the Application

### 6.1 Rolling Update (Zero-downtime)

```bash
# 1. Pull latest code
git pull origin main

# 2. Build updated images
docker compose build api frontend

# 3. Run any new migrations
docker compose exec api alembic upgrade head

# 4. Restart services (rolling — API restarts while DB and indexes remain up)
docker compose up -d --no-deps api frontend

# 5. Verify health
docker compose ps
curl http://localhost:8000/health
```

### 6.2 Full Stack Update

```bash
docker compose pull           # Update base images
docker compose build          # Rebuild custom images
docker compose down           # Stop all services
docker compose up -d          # Restart all services
docker compose exec api alembic upgrade head
```

---

## 7. Backup Procedures

### 7.1 PostgreSQL Backup

```bash
# Daily backup (add to cron)
docker compose exec postgres pg_dump \
  -U ${POSTGRES_USER} ${POSTGRES_DB} \
  | gzip > backups/postgres_$(date +%Y%m%d_%H%M%S).sql.gz

# Restore
gunzip -c backups/postgres_20261106_120000.sql.gz \
  | docker compose exec -T postgres psql -U ${POSTGRES_USER} ${POSTGRES_DB}
```

### 7.2 Qdrant Backup

```bash
# Create snapshot
curl -X POST "http://localhost:6333/collections/vaultrag_chunks/snapshots"

# List snapshots
curl "http://localhost:6333/collections/vaultrag_chunks/snapshots"

# Download snapshot
curl "http://localhost:6333/collections/vaultrag_chunks/snapshots/{snapshot_name}" \
  -o backups/qdrant_$(date +%Y%m%d).snapshot
```

### 7.3 Elasticsearch Backup

```bash
# Register backup repository (using local path)
curl -X PUT "http://localhost:9200/_snapshot/backup_repo" \
  -H 'Content-Type: application/json' \
  -d '{"type": "fs", "settings": {"location": "/mnt/es-backup"}}'

# Create snapshot
curl -X PUT "http://localhost:9200/_snapshot/backup_repo/snapshot_$(date +%Y%m%d)"
```

---

## 8. Monitoring and Observability

### 8.1 Health Check Endpoints

| Endpoint | Description |
|---|---|
| `GET /health` | Basic liveness (200 = alive) |
| `GET /ready` | Dependency readiness (checks all services) |

### 8.2 Log Collection

All services log to stdout/stderr (Docker log driver):

```bash
# View API logs
docker compose logs -f api

# View all logs
docker compose logs -f

# Export logs for analysis
docker compose logs api --since 1h > api-logs.txt
```

For production, configure the Docker log driver to ship to your SIEM or log aggregator:

```yaml
# docker-compose.yml logging config
services:
  api:
    logging:
      driver: "json-file"
      options:
        max-size: "100m"
        max-file: "10"
```

### 8.3 Resource Monitoring

```bash
# Real-time resource usage
docker stats

# Disk usage by volume
docker system df -v
```

---

## 9. Security Hardening Checklist

Before going to production, verify:

- [ ] All passwords and secrets in `.env` are strong and unique (not from `.env.example`)
- [ ] `.env` file has restricted permissions: `chmod 600 deploy/.env`
- [ ] TLS 1.3 is configured and HTTP redirects to HTTPS
- [ ] Elasticsearch security (`xpack.security.enabled=true`) is configured for production
- [ ] Docker network uses `internal: true` if outbound access is not needed
- [ ] Uploaded files are stored in an ephemeral volume (not on the host FS accessible to other processes)
- [ ] PostgreSQL is not exposed to the host (`ports` section removed for postgres in compose file)
- [ ] Qdrant is not exposed to the host
- [ ] Ollama is not exposed to the host
- [ ] Nginx security headers are configured (CSP, HSTS, X-Frame-Options)
- [ ] Log rotation is configured to prevent disk exhaustion
- [ ] Backup procedures are tested and verified

---

## 10. Scaling Considerations (Phase 2)

| Bottleneck | Phase 2 Solution |
|---|---|
| LLM throughput | Switch to vLLM with GPU; horizontal scaling via load balancer |
| Document ingestion | Celery + Redis task queue for async parallel ingestion workers |
| Qdrant search | Qdrant cluster mode with replication |
| Elasticsearch | Multi-node cluster with dedicated data/master nodes |
| API server | Multiple API replicas behind Nginx upstream |
| Orchestration | Migrate Docker Compose to Kubernetes (Helm charts) |
