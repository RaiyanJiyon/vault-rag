# VaultRAG Deployment Guide

This guide describes the Docker Compose deployment defined in [`deploy/docker-compose.yml`](../deploy/docker-compose.yml). It is intended for a single host and is suitable for development or a private, trusted network. The Compose file binds published ports to `127.0.0.1`; it does not configure public HTTPS or a production reverse proxy.

## Requirements

- Docker Engine or Docker Desktop with Docker Compose v2.
- 8 GB RAM and 20 GB free disk as a practical minimum; 16 GB RAM and more disk are recommended for Elasticsearch and Ollama.
- Network access on first setup to download images, packages, the spaCy model, and the Ollama model.

## First deployment

From the repository root:

```bash
cp .env.example .env
```

Edit `.env`. Set a strong URL-safe `POSTGRES_PASSWORD` (for example, `openssl rand -hex 24`), update the password in `DATABASE_URL` to match, and set `JWT_SECRET_KEY` to a random value of at least 32 bytes (`openssl rand -hex 32` is suitable). Do not commit `.env`. The Compose command below passes it explicitly for variable interpolation; Compose also loads it into the API and migration containers. The containers override service URLs and the database URL to use the internal Compose network.

Build and start the full stack:

```bash
docker compose --env-file .env -f deploy/docker-compose.yml --profile fullstack up -d --build
docker compose --env-file .env -f deploy/docker-compose.yml ps
```

Wait until the backing services are healthy and the `migrate` container exits successfully. Then fetch the configured model and create the first admin account:

```bash
docker compose --env-file .env -f deploy/docker-compose.yml exec ollama ollama pull llama3.2:3b
docker compose --env-file .env -f deploy/docker-compose.yml exec api /app/.venv/bin/python -m app.cli create-admin
```

The admin command asks for credentials interactively and only creates an account when the database has no users. Sign in at <http://localhost:5173>. API docs are available at <http://localhost:8001/docs> in development mode. The `/ready` endpoint checks PostgreSQL, Qdrant, and Elasticsearch; it does not check the Ollama model.

## Services and local ports

| Service | Host address | Purpose |
|---|---|---|
| Frontend | `http://localhost:5173` | Nginx-served web app |
| API | `http://localhost:8001` | FastAPI, health endpoints, and docs |
| PostgreSQL | `localhost:5432` | Relational data |
| Qdrant | `localhost:6333` / `localhost:6334` | Vector search |
| Elasticsearch | `localhost:9200` | Keyword search |
| Ollama | `localhost:11434` | Local model runtime |

All published ports bind to loopback. For access from another machine, put a properly secured reverse proxy in front of the app and change the bind configuration deliberately. The shipped Nginx config provides the frontend and API proxy but does not provide TLS termination.

## Configuration notes

- `POSTGRES_PASSWORD` is required by Compose and must match the password in the root `DATABASE_URL` for local backend development. The full-stack services construct their internal database URL from the PostgreSQL variables.
- `JWT_SECRET_KEY` must be at least 32 bytes and must not remain the example placeholder.
- `ALLOWED_ORIGINS` must include the browser origin used to access the UI. The example allows localhost Vite development.
- The default model is `llama3.2:3b`. If `OLLAMA_MODEL` is changed, pull that model instead.
- Compose startup downloads service images but does not automatically download an Ollama model.

## Operations

Run Compose commands from the repository root and include the same `--env-file` and `-f` options:

```bash
docker compose --env-file .env -f deploy/docker-compose.yml logs -f
docker compose --env-file .env -f deploy/docker-compose.yml ps
docker compose --env-file .env -f deploy/docker-compose.yml down
```

`down` preserves named volumes. `down -v` deletes databases, indexes, uploads, and downloaded Ollama models.

For incident checks, migration details, and recovery notes, see the [operational runbook](runbook.md).
