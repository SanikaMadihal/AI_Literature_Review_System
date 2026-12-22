# Deployment

## Local container stack

1. Copy `.env.example` to `.env` and replace the credential placeholders. Keep `.env` out of version control.
2. Start the stack from the project root:

   ```powershell
   docker compose up --build -d
   ```

3. Pull the default Ollama model:

   ```powershell
   docker compose exec ollama ollama pull llama3.1:8b
   ```

4. Check service state and logs:

   ```powershell
   docker compose ps
   docker compose logs -f api worker
   ```

The API is at `http://localhost:8000`, the dashboard at `http://localhost:8501`, and the ChromaDB HTTP service at `http://localhost:8001`. Within the Compose network, the API and worker use `chromadb:8000`. The Compose configuration shares the upload, export, and topic-model directories between API and worker containers and persists Ollama and database service data in named volumes.

The main API health endpoint is `GET /api/v1/healthz`; interactive API documentation is at `/api/v1/docs`.

## Production Compose variant

`docker-compose.prod.yml` sets `APP_ENV=production` and resource limits. Start it with:

```powershell
docker compose -f docker-compose.prod.yml up --build -d
```

This file is only a Compose variant; it does not supply TLS, a reverse proxy, API authentication, secret-manager integration, database backup automation, or high availability. Do not expose its service ports to untrusted networks without adding those controls.

Before deployment:

- Supply unique database credentials and a random `SECRET_KEY` using a secret manager or protected environment.
- Restrict database, Redis, graph, vector, GROBID, and Ollama ports to trusted networks.
- Configure TLS and access control at a reverse proxy or platform ingress.
- Back up PostgreSQL and the persistent ChromaDB/Neo4j/Ollama volumes using a tested recovery process.
- Confirm available disk, RAM, and CPU for the selected LLM and the BGE-M3 model download.
- Review model and dataset licensing and applicable research-data policies.

## Local Python processes

Install project packages and extras in a Python 3.11 environment:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev,dashboard,ai,export]"
```

With supporting services running, start the API using:

```powershell
.\.venv\Scripts\python.exe -m uvicorn services.api.main:app --reload --host 0.0.0.0 --port 8000
```

Set `API_BASE_URL=http://localhost:8000/api/v1` before launching the Streamlit dashboard. For local Chroma persistence, leave `CHROMA_HOST` unset; to use the Compose Chroma service, set `CHROMA_HOST=localhost` and `CHROMA_PORT=8001`.

## Service and state notes

- OpenAlex and arXiv use public endpoints and currently fetch metadata rather than full text.
- GROBID, Ollama, PostgreSQL, Redis, and Neo4j must be reachable for the corresponding operations.
- The BGE-M3 model is downloaded on first embed use by SentenceTransformers; BERTopic may persist model state under `BERTOPIC_MODEL_DIR`.
- PDF uploads are written to a temporary directory and are not currently cleaned up by the task flow.
- Review exports are generated under `EXPORT_DIR` and need a persistent/shared path when API and worker run in separate containers.
- The repository does not include schema migrations; table creation is performed in repository/use-case code.

## Health and testing

The API reports status at `/api/v1/healthz`. This endpoint checks application configuration, not the health of all dependent services. Run automated checks locally with:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\unit -q
.\.venv\Scripts\python.exe -m pytest tests\integration -q
```

Tests use mocks for external services and a temporary SQLite database; they do not replace deployment smoke tests against live services.
