# VaultRAG — Operational Runbook

## Document Control

| Field | Value |
|---|---|
| Document Title | VaultRAG — Operational Runbook |
| SDLC Phase | Step 7 — Operations |
| Version | 1.0 |
| Status | Draft |
| Date | 2026-11-06 |
| Owner | Raiyan Jiyon |

---

## 1. Overview

This runbook provides step-by-step operational procedures for running and maintaining the VaultRAG system. It covers routine operations, monitoring, incident response, and disaster recovery.

**Target Audience**: IT Operations / Platform Engineering / On-call engineers.

---

## 2. Service Inventory

| Service | Container Name | Technology | Critical |
|---|---|---|---|
| Backend API | `vaultrag-api-1` | FastAPI + Python | ✅ Yes |
| Frontend | `vaultrag-frontend-1` | Nginx + React | ✅ Yes |
| PostgreSQL | `vaultrag-postgres-1` | PostgreSQL 16 | ✅ Yes |
| Qdrant | `vaultrag-qdrant-1` | Qdrant | ✅ Yes |
| Elasticsearch | `vaultrag-elasticsearch-1` | Elasticsearch 8.x | ✅ Yes |
| Ollama | `vaultrag-ollama-1` | Ollama LLM runtime | ⚠️ Degraded (no AI answers) if down |

**Single Point of Failure Note**: v0.1 is a single-node deployment. All services must be healthy for full functionality.

---

## 3. Routine Operations

### 3.1 Starting the System

```bash
cd /opt/vaultrag/deploy   # Adjust path to your deployment directory

# Start all services
docker compose up -d

# Verify all services are healthy (allow 90s for ES to start)
docker compose ps

# Expected: all services show "healthy" or "running"
```

**Startup Sequence** (automatic via Docker healthchecks):
```
postgres → healthy
qdrant → healthy
elasticsearch → healthy (slowest; allow 60-90 seconds)
ollama → started
api → healthy (waits for all above)
frontend → starts (waits for api)
```

---

### 3.2 Stopping the System

```bash
# Graceful stop (preserves data)
docker compose down

# Stop and remove volumes (WARNING: destroys all data — use only to wipe dev environment)
docker compose down -v
```

---

### 3.3 Restarting a Single Service

```bash
# Restart only the API (e.g., after config change)
docker compose restart api

# Restart with rebuild (e.g., after code deployment)
docker compose up -d --no-deps --build api
```

---

### 3.4 Checking Service Health

```bash
# Check all container statuses
docker compose ps

# Check API health endpoint
curl -s http://localhost:8000/health | python3 -m json.tool

# Check full readiness (all dependencies)
curl -s http://localhost:8000/ready | python3 -m json.tool

# Check PostgreSQL
docker compose exec postgres pg_isready -U vaultrag_user

# Check Elasticsearch
curl -s http://localhost:9200/_cluster/health | python3 -m json.tool

# Check Qdrant
curl -s http://localhost:6333/healthz

# Check Ollama
curl -s http://localhost:11434/api/tags | python3 -m json.tool
```

**Expected `/ready` response (all healthy)**:
```json
{
  "status": "ready",
  "checks": {
    "postgres": "healthy",
    "qdrant": "healthy",
    "elasticsearch": "healthy",
    "ollama": "healthy"
  }
}
```

---

### 3.5 Viewing Logs

```bash
# All services (follow)
docker compose logs -f

# Specific service
docker compose logs -f api
docker compose logs -f elasticsearch

# Last 100 lines
docker compose logs --tail=100 api

# Since a specific time
docker compose logs --since="2026-11-06T10:00:00" api

# Export to file for analysis
docker compose logs api > /tmp/api-$(date +%Y%m%d_%H%M).log
```

**Key log patterns to watch**:

| Pattern | Severity | Action |
|---|---|---|
| `ERROR` | High | Investigate immediately |
| `PII_LEAK_DETECTED` | Critical | Escalate immediately (security incident) |
| `latency_ms > 5000` | High | Check LLM and retrieval performance |
| `connection_error` | High | Check dependent service health |
| `auth_failure` | Medium | Check for brute-force patterns |

---

### 3.6 Database Operations

#### Run Migrations

```bash
# Apply all pending migrations
docker compose exec api alembic upgrade head

# Check current migration version
docker compose exec api alembic current

# View migration history
docker compose exec api alembic history

# Rollback last migration (use with caution!)
docker compose exec api alembic downgrade -1
```

#### Access PostgreSQL Shell

```bash
docker compose exec postgres psql -U vaultrag_user -d vaultrag
```

**Useful queries**:
```sql
-- Check document counts by status
SELECT status, COUNT(*) FROM documents GROUP BY status;

-- Recent audit events
SELECT actor_email, action_type, timestamp
FROM audit_events
ORDER BY timestamp DESC
LIMIT 20;

-- Redaction statistics
SELECT entity_type, COUNT(*) as count
FROM redaction_logs
GROUP BY entity_type
ORDER BY count DESC;
```

---

### 3.7 Pulling an LLM Model

```bash
# Pull the default model
docker compose exec ollama ollama pull llama3.1:8b

# List available models
docker compose exec ollama ollama list

# Remove a model (to free disk space)
docker compose exec ollama ollama rm mistral:7b
```

---

## 4. Deployment Operations

### 4.1 Deploying a New Version

```bash
# 1. Pull latest code
cd /opt/vaultrag
git pull origin main

# 2. Build updated images
cd deploy
docker compose build api frontend

# 3. Run new migrations (if any)
docker compose exec api alembic upgrade head

# 4. Apply rolling update (API + Frontend only; DB and indexes stay up)
docker compose up -d --no-deps api frontend

# 5. Verify health
docker compose ps
curl -s http://localhost:8000/health
curl -s http://localhost:8000/ready

# 6. Smoke test: submit a test query
curl -s -X POST http://localhost:8000/api/v1/query \
  -H "Authorization: Bearer <admin_token>" \
  -H "Content-Type: application/json" \
  -d '{"query": "What is the system health?"}' | python3 -m json.tool
```

### 4.2 Rollback a Deployment

```bash
# Rollback to previous Docker image (if tagged)
docker compose stop api frontend
docker tag vaultrag-api:previous vaultrag-api:latest
docker compose up -d --no-deps api frontend

# If migrations were applied, rollback:
docker compose exec api alembic downgrade -1
```

---

## 5. Backup Procedures

### 5.1 PostgreSQL Backup (Run Daily via Cron)

```bash
#!/bin/bash
# /opt/vaultrag/scripts/backup_postgres.sh
set -euo pipefail

BACKUP_DIR="/opt/vaultrag/backups/postgres"
DATE=$(date +%Y%m%d_%H%M%S)
FILENAME="${BACKUP_DIR}/vaultrag_${DATE}.sql.gz"

mkdir -p "$BACKUP_DIR"

docker compose -f /opt/vaultrag/deploy/docker-compose.yml exec -T postgres \
  pg_dump -U vaultrag_user vaultrag \
  | gzip > "$FILENAME"

echo "Backup created: $FILENAME ($(du -h "$FILENAME" | cut -f1))"

# Rotate: keep only last 30 backups
ls -t "$BACKUP_DIR"/vaultrag_*.sql.gz | tail -n +31 | xargs -r rm
```

```bash
# Add to cron (run daily at 2 AM)
0 2 * * * /opt/vaultrag/scripts/backup_postgres.sh >> /var/log/vaultrag-backup.log 2>&1
```

### 5.2 Qdrant Backup

```bash
#!/bin/bash
# /opt/vaultrag/scripts/backup_qdrant.sh
BACKUP_DIR="/opt/vaultrag/backups/qdrant"
DATE=$(date +%Y%m%d_%H%M%S)

mkdir -p "$BACKUP_DIR"

# Create snapshot
SNAPSHOT_NAME=$(curl -s -X POST "http://localhost:6333/collections/vaultrag_chunks/snapshots" \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['result']['name'])")

echo "Created snapshot: $SNAPSHOT_NAME"

# Download snapshot
curl -s "http://localhost:6333/collections/vaultrag_chunks/snapshots/$SNAPSHOT_NAME" \
  -o "${BACKUP_DIR}/qdrant_${DATE}.snapshot"

echo "Backup saved: ${BACKUP_DIR}/qdrant_${DATE}.snapshot"
```

### 5.3 Restore PostgreSQL

```bash
# Stop API to prevent writes during restore
docker compose stop api

# Restore database
gunzip -c /opt/vaultrag/backups/postgres/vaultrag_20261106_020000.sql.gz \
  | docker compose exec -T postgres psql -U vaultrag_user vaultrag

# Restart API
docker compose start api

# Verify
curl -s http://localhost:8000/ready
```

### 5.4 Restore Qdrant

```bash
# Upload snapshot
curl -X POST "http://localhost:6333/collections/vaultrag_chunks/snapshots/upload" \
  -H "Content-Type: multipart/form-data" \
  -F "snapshot=@/opt/vaultrag/backups/qdrant/qdrant_20261106.snapshot"
```

---

## 6. Incident Response

### 6.1 Severity Levels

| Severity | Description | Response Time | Examples |
|---|---|---|---|
| **P1 — Critical** | System down or PII leakage detected | Immediate | API down, PII found in ES/Qdrant |
| **P2 — High** | Major feature broken | < 1 hour | Queries returning 500, auth broken |
| **P3 — Medium** | Degraded performance | < 4 hours | Queries > 5s, ES slow |
| **P4 — Low** | Minor issue | Next business day | Analytics not loading |

---

### 6.2 Runbooks by Incident Type

---

#### INC-001: API Service Down

**Symptoms**: `GET /health` returns non-200; Frontend shows connection error.

```bash
# 1. Check container status
docker compose ps api

# 2. View recent logs
docker compose logs --tail=100 api

# 3. Check if it crashed (exit code)
docker inspect vaultrag-api-1 | grep '"ExitCode"'

# 4. Restart
docker compose restart api

# 5. If restart fails, check dependencies
docker compose ps   # Are postgres, qdrant, elasticsearch healthy?

# 6. Rebuild and restart if image issue
docker compose up -d --no-deps --build api

# 7. Check logs after restart
docker compose logs -f api
```

---

#### INC-002: PostgreSQL Unavailable

**Symptoms**: `/ready` shows `postgres: unhealthy`; API returns 500 on data operations.

```bash
# 1. Check postgres status
docker compose ps postgres

# 2. View postgres logs
docker compose logs --tail=100 postgres

# 3. Check disk space (most common cause)
df -h
docker system df

# 4. If disk full: clean up logs/unused images
docker system prune -f
# If not enough: expand disk and restart

# 5. Restart postgres
docker compose restart postgres

# 6. Wait for readiness
watch docker compose exec postgres pg_isready -U vaultrag_user

# 7. Run post-recovery checks
docker compose exec postgres psql -U vaultrag_user vaultrag -c "\dt"
docker compose exec api alembic current
```

---

#### INC-003: Elasticsearch Unavailable

**Symptoms**: `/ready` shows `elasticsearch: unhealthy`; keyword search failing.

```bash
# 1. Check ES status
docker compose ps elasticsearch
docker compose logs --tail=100 elasticsearch

# 2. Common causes:
# a) Insufficient memory — check heap settings
docker stats vaultrag-elasticsearch-1

# b) Disk watermark exceeded
curl -s http://localhost:9200/_cluster/health | python3 -m json.tool
curl -s http://localhost:9200/_cat/nodes?h=heap.percent,disk.used_percent

# 3. Fix disk watermark (temporary)
curl -X PUT "http://localhost:9200/_cluster/settings" \
  -H "Content-Type: application/json" \
  -d '{"transient": {"cluster.routing.allocation.disk.watermark.flood_stage": "99%"}}'

# 4. Restart
docker compose restart elasticsearch

# 5. Verify index health
curl -s http://localhost:9200/_cat/indices/vaultrag_chunks?v
```

---

#### INC-004: Qdrant Unavailable

**Symptoms**: `/ready` shows `qdrant: unhealthy`; semantic search failing.

```bash
# 1. Check Qdrant
docker compose ps qdrant
docker compose logs --tail=100 qdrant

# 2. Restart
docker compose restart qdrant

# 3. Verify collection exists
curl -s http://localhost:6333/collections | python3 -m json.tool

# 4. If collection missing (data loss scenario), restore from backup
# See Section 5.4

# 5. If restored from backup, re-index from postgres chunks
# (Use the admin re-index command if implemented)
docker compose exec api python -m app.cli reindex-qdrant
```

---

#### INC-005: LLM (Ollama) Unavailable

**Symptoms**: Queries return 503 or "LLM unavailable"; retrieval still works but no AI answer.

**Impact**: Users cannot get AI answers, but the system degrades gracefully.

```bash
# 1. Check Ollama
docker compose ps ollama
docker compose logs --tail=100 ollama

# 2. Verify model is loaded
curl -s http://localhost:11434/api/tags | python3 -m json.tool

# 3. If model not loaded (after restart), pull it
docker compose exec ollama ollama pull llama3.1:8b

# 4. Restart Ollama
docker compose restart ollama

# 5. Test inference
curl -s http://localhost:11434/api/generate \
  -d '{"model": "llama3.1:8b", "prompt": "ping", "stream": false}'
```

---

#### INC-006: 🔴 CRITICAL — Suspected PII Leakage

**Symptoms**: PII detected in Elasticsearch or Qdrant; raw PII visible in logs; user reports seeing sensitive data.

> **This is a P1 Security Incident. Escalate immediately to the security team and DPO.**

```bash
# STEP 1: CONTAIN — Immediately restrict access
# Option A: Take the query endpoint offline
docker compose stop api

# Option B: Block only external traffic (Nginx)
docker compose exec frontend nginx -s stop

# STEP 2: ASSESS — Determine scope of leakage
# Check Elasticsearch for PII patterns
curl -X GET "http://localhost:9200/vaultrag_chunks/_search" \
  -H "Content-Type: application/json" \
  -d '{"query": {"regexp": {"text_redacted": ".*@.*\\..*"}}, "size": 10}'

# Check Qdrant payload for raw names (use scroll API)
curl "http://localhost:6333/collections/vaultrag_chunks/points/scroll" \
  -H "Content-Type: application/json" \
  -d '{"limit": 100, "with_payload": true}'

# STEP 3: IDENTIFY — Which documents caused the leakage
# Check redaction_logs for the affected document IDs
docker compose exec postgres psql -U vaultrag_user vaultrag \
  -c "SELECT document_id, entity_type, COUNT(*) FROM redaction_logs GROUP BY document_id, entity_type LIMIT 20;"

# Check audit_events for the uploader
docker compose exec postgres psql -U vaultrag_user vaultrag \
  -c "SELECT actor_email, action_type, timestamp, request_metadata FROM audit_events WHERE action_type='DOCUMENT_UPLOAD' ORDER BY timestamp DESC LIMIT 10;"

# STEP 4: REMEDIATE
# Delete affected document from all stores
docker compose exec api python -m app.cli delete-document-hard --document-id <UUID>

# STEP 5: VERIFY — Confirm PII removed
curl -X GET "http://localhost:9200/vaultrag_chunks/_search" \
  -d '{"query": {"match": {"text_redacted": "<known_pii_string>"}}}'

# STEP 6: RESTORE service (after verification)
docker compose start api

# STEP 7: POST-INCIDENT — Document timeline, root cause, remediation
# File incident report within 24 hours
# GDPR: if EU personal data was exposed, DPO must assess 72-hour notification requirement
```

---

#### INC-007: High Query Latency (> 3s p95)

**Symptoms**: Users report slow responses; latency metrics above threshold.

```bash
# 1. Check which component is slow (use structured logs)
docker compose logs api | grep latency_ms | python3 -c "
import sys, json
for line in sys.stdin:
    try:
        data = json.loads(line)
        if data.get('latency_ms', 0) > 3000:
            print(data)
    except: pass
"

# 2. Check LLM latency specifically
curl -o /dev/null -w "%{time_total}" -s -X POST http://localhost:11434/api/generate \
  -d '{"model": "llama3.1:8b", "prompt": "Hello", "stream": false}'

# 3. Check Elasticsearch performance
curl -s http://localhost:9200/_nodes/stats/jvm | python3 -m json.tool | grep heap_used_percent

# 4. Check system resources
docker stats --no-stream

# 5. Common fixes:
# a) High CPU: consider reducing top_k from 20 to 10
# b) Ollama overloaded: reduce concurrent requests
# c) ES heap exhausted: increase ES_JAVA_OPTS
# d) Qdrant slow: check vector index optimization
docker compose exec qdrant curl -s http://localhost:6333/collections/vaultrag_chunks | python3 -m json.tool
```

---

## 7. Scheduled Maintenance

### 7.1 Daily Tasks (Automated via Cron)

```bash
# /etc/cron.d/vaultrag
0 2 * * * root /opt/vaultrag/scripts/backup_postgres.sh
30 2 * * * root /opt/vaultrag/scripts/backup_qdrant.sh
0 3 * * * root /opt/vaultrag/scripts/rotate_logs.sh
```

### 7.2 Weekly Tasks (Manual)

```bash
# Check disk usage
df -h
docker system df -v

# Review audit logs for anomalies
docker compose exec postgres psql -U vaultrag_user vaultrag \
  -c "SELECT action_type, COUNT(*), COUNT(*) FILTER (WHERE NOT success) as failures FROM audit_events WHERE timestamp > NOW() - INTERVAL '7 days' GROUP BY action_type;"

# Check for failed document ingestions
docker compose exec postgres psql -U vaultrag_user vaultrag \
  -c "SELECT filename, error_message, upload_ts FROM documents WHERE status='failed' AND upload_ts > NOW() - INTERVAL '7 days';"
```

### 7.3 Monthly Tasks (Manual)

```bash
# Update container images (test in staging first)
docker compose pull
docker compose build

# Rotate JWT secret (requires all users to re-login)
# 1. Generate new secret
openssl rand -hex 32   # → new_secret

# 2. Update .env
sed -i 's/JWT_SECRET_KEY=.*/JWT_SECRET_KEY=new_secret/' /opt/vaultrag/deploy/.env

# 3. Restart API
docker compose restart api

# Review and purge old documents (per retention policy)
# Documents older than 3 years
docker compose exec postgres psql -U vaultrag_user vaultrag \
  -c "SELECT COUNT(*), MIN(upload_ts) FROM documents WHERE upload_ts < NOW() - INTERVAL '3 years';"
```

---

## 8. Performance Tuning

### 8.1 Elasticsearch Memory

```yaml
# docker-compose.yml — increase ES heap for large indexes
elasticsearch:
  environment:
    - ES_JAVA_OPTS=-Xms2g -Xmx4g   # Recommended: 50% of host RAM, max 32GB
```

### 8.2 Ollama Concurrency

```bash
# Check current Ollama queue
curl -s http://localhost:11434/api/ps | python3 -m json.tool

# If overloaded, consider reducing max_tokens in API config
# Or deploy vLLM with GPU for higher throughput
```

### 8.3 PostgreSQL Connection Pool

```python
# app/core/database.py — tune for your workload
engine = create_async_engine(
    settings.database_url,
    pool_size=10,          # Base connections
    max_overflow=20,       # Additional connections under load
    pool_pre_ping=True,    # Verify connections before use
    pool_recycle=3600,     # Recycle connections after 1 hour
)
```

---

## 9. Admin CLI Reference

```bash
# Create admin user
docker compose exec api python -m app.cli create-admin --email admin@company.com --password <pass>

# Reindex all documents (after redaction model update)
docker compose exec api python -m app.cli reindex-all

# Reindex specific document
docker compose exec api python -m app.cli reindex-document --document-id <UUID>

# Hard delete document (removes from all stores)
docker compose exec api python -m app.cli delete-document-hard --document-id <UUID>

# Export audit log to CSV
docker compose exec api python -m app.cli export-audit --from 2026-01-01 --to 2026-12-31 --output /tmp/audit.csv

# Check redaction stats
docker compose exec api python -m app.cli redaction-stats
```

---

## 10. Contact and Escalation

| Role | Contact | Escalate For |
|---|---|---|
| System Owner | Raiyan Jiyon | Architecture decisions, P1 security incidents |
| IT Operations | ops@company.com | Service outages, infrastructure issues |
| Security / CISO | security@company.com | Suspected PII leakage (INC-006), security incidents |
| Data Protection Officer | dpo@company.com | GDPR implications, confirmed data breaches |

**GDPR Reminder**: If a personal data breach is confirmed, the DPO must assess whether supervisory authority notification is required within **72 hours** of discovery (GDPR Article 33).
