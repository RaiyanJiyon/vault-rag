# VaultRAG Operational Runbook

Run the commands in this guide from the repository root. The Compose project file is `deploy/docker-compose.yml`; include both `--env-file .env` and `-f deploy/docker-compose.yml` so Compose reads the intended root configuration.

## Start and stop

```bash
docker compose --env-file .env -f deploy/docker-compose.yml --profile fullstack up -d
docker compose --env-file .env -f deploy/docker-compose.yml ps
```

The full stack starts PostgreSQL, Qdrant, Elasticsearch, Ollama, migrations, API, and frontend. First-time setup also requires pulling the model and creating the initial admin; see the [deployment guide](deployment.md).

```bash
# Stop containers and retain data volumes
docker compose --env-file .env -f deploy/docker-compose.yml down

# Destructive: remove databases, indexes, uploads, and model data
docker compose --env-file .env -f deploy/docker-compose.yml down -v
```

## Health and logs

```bash
docker compose --env-file .env -f deploy/docker-compose.yml ps
curl -fsS http://localhost:8000/health
curl -fsS http://localhost:8000/ready
curl -fsS http://localhost:8000/metrics | head
docker compose --env-file .env -f deploy/docker-compose.yml logs -f api
```

`/health` checks that the API process responds. `/ready` checks PostgreSQL, Qdrant, and Elasticsearch. It does not check whether the configured Ollama model has been downloaded. For service logs, replace `api` with `frontend`, `postgres`, `qdrant`, `elasticsearch`, `ollama`, or `migrate`.

The host ports are frontend `5173`, API `8000`, PostgreSQL `5432`, Qdrant `6333` and `6334`, Elasticsearch `9200`, and Ollama `11434`. The Compose file binds these to localhost.

## Common operations

```bash
# Rebuild and restart app containers after pulling code changes
docker compose --env-file .env -f deploy/docker-compose.yml --profile fullstack up -d --build

# Pull or list the default model
docker compose --env-file .env -f deploy/docker-compose.yml exec ollama ollama pull llama3.2:3b
docker compose --env-file .env -f deploy/docker-compose.yml exec ollama ollama list

# Check/apply migrations
docker compose --env-file .env -f deploy/docker-compose.yml exec api /app/.venv/bin/alembic current
docker compose --env-file .env -f deploy/docker-compose.yml exec api /app/.venv/bin/alembic upgrade head
```

To create the first administrator, run `docker compose --env-file .env -f deploy/docker-compose.yml exec api /app/.venv/bin/python -m app.cli create-admin`. It prompts for credentials and refuses to run once any user exists. The app has no public registration endpoint.

## Troubleshooting

- **A service stays unhealthy:** inspect `docker compose ... logs <service>` and `docker compose ... ps`. Elasticsearch may take longer on its first start and needs enough host memory.
- **API is unhealthy:** check `api` and `migrate` logs, then confirm PostgreSQL, Qdrant, and Elasticsearch are healthy. `/ready` reports dependency status.
- **Queries fail to generate answers:** confirm the Ollama container is running and the configured model appears in `ollama list`; pull it if missing.
- **Login fails on a fresh database:** run the initial-admin command above. If the database already contains users, use an existing admin account to create or manage accounts through the app.
- **Changed environment values do not take effect:** recreate the relevant containers with `docker compose ... up -d`; changing `POSTGRES_PASSWORD` does not change the password in an already initialized PostgreSQL volume.

## Data and recovery

Compose named volumes hold PostgreSQL data, Qdrant data, Elasticsearch indexes, uploaded files, and Ollama models. Back up the volumes using a host-appropriate backup process before upgrades or recovery work. Do not use `down -v` unless intentionally deleting all stored data.

The app does not currently provide the CLI actions for bulk reindexing, hard deletion, or audit export. Use the documented API/UI operations that exist, and take backups before manual data repair.
