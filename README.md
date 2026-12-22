# Literature Intelligence Platform

An in-progress literature-review system that combines a FastAPI service, a Streamlit dashboard, background processing, paper search, local language models, and graph/vector storage. It can ingest PDFs and bibliographic metadata, analyze available paper text, retrieve relevant passages, generate review sections, and export reviews to DOCX or PDF.

> **Implementation status:** some workflows are partial. In particular, OpenAlex and arXiv ingestion currently retrieves metadata only, citation/reference extraction is not connected to the `Paper` model, and the research-gap endpoint returns example data. See [Known limitations](#known-limitations) before relying on results.

## Problem and motivation

Literature reviews require gathering publications, comparing findings, tracing relationships, and synthesizing evidence. This project provides a local-first technical foundation for those steps: its configured LLM runs through Ollama, while paper records, embeddings, and graph data use self-managed services. Generated text should be checked against the cited source papers; the application does not independently validate scientific claims.

## Features present in the code

- Upload PDFs through the API or dashboard; parse through GROBID with a PyMuPDF fallback.
- Retrieve bibliographic metadata from OpenAlex and arXiv.
- Store paper/review records in PostgreSQL, text vectors in ChromaDB, and citation graph data in Neo4j.
- Search using semantic, keyword, or hybrid API endpoints.
- Analyze citation graphs with NetworkX and render interactive graphs with PyVis.
- Analyze paper text with Ollama; generate and revise review sections using a prompt-based quality-check loop.
- Discover topics with BERTopic when available, with a TF-IDF/KMeans implementation used for small corpora or BERTopic failures.
- Export generated reviews to DOCX and PDF.
- Schedule ingestion, embedding, analysis, review generation, and export tasks through Celery and Redis.

These are code capabilities, not claims of measured quality or complete end-to-end reliability. The limits below are material.

## Architecture

```mermaid
flowchart LR
    Browser[Browser] --> UI[Streamlit dashboard]
    UI --> API[FastAPI REST API]
    API --> PG[(PostgreSQL)]
    API --> VDB[(ChromaDB HTTP service)]
    API --> GRAPH[(Neo4j)]
    API --> Q[Redis broker]
    Q --> WORKER[Celery worker]
    WORKER --> PDF[PDF upload]
    PDF --> GROBID[GROBID parser]
    GROBID -. fallback .-> MUPDF[PyMuPDF parser]
    WORKER --> SOURCES[OpenAlex / arXiv]
    WORKER --> PG
    WORKER --> VDB
    WORKER --> GRAPH
    WORKER --> EMBED[BGE-M3 via SentenceTransformers]
    WORKER --> OLLAMA[Ollama / Llama 3.1]
    API --> REVIEW[Review retrieval and API responses]
    VDB --> REVIEW
    GRAPH --> REVIEW
    PG --> REVIEW
    REVIEW --> OLLAMA
    REVIEW --> EXPORT[PDF / DOCX exporters]
    EXPORT --> OUT[(Shared exports volume)]
    OUT --> API
```

### Processing flow

1. A PDF upload or an OpenAlex/arXiv request is accepted by FastAPI and queued in Redis for a Celery worker.
2. For a PDF, the worker attempts GROBID parsing and falls back to PyMuPDF if GROBID fails. External catalog clients currently create metadata-only `Paper` records.
3. The worker saves the paper record to PostgreSQL and dispatches embedding, graph, and paper-analysis tasks.
4. When text is available, it is split into overlapping word windows, embedded with BGE-M3, and upserted to ChromaDB. Citation relationships are written to Neo4j only when reference identifiers are present.
5. Review generation retrieves matching chunks and available analysis, graph, topic, and gap context, asks Ollama to generate the requested sections, runs a prompt-based review check, then saves the review and schedules exports.

The diagram describes the configured components. The incomplete ingestion/reference flows listed under [Known limitations](#known-limitations) mean not every route necessarily supplies all of that context.

## Technology and model stack

| Area | Technology | Role |
| --- | --- | --- |
| API | FastAPI, Pydantic, Uvicorn | REST endpoints and request/response validation |
| Dashboard | Streamlit | Upload, search, analysis, review, and export pages |
| Background work | Celery, Redis | Asynchronous task queue and result backend |
| Relational storage | PostgreSQL (`asyncpg`) | Paper records, analyses, reviews, and related metadata |
| Vector storage | ChromaDB | Persistent text-chunk embedding index |
| Graph storage | Neo4j | Citation and author graph adapter |
| PDF parsing | GROBID, PyMuPDF | Structured parsing service and local fallback |
| Catalogs | OpenAlex API, arXiv API | Bibliographic metadata retrieval |
| Text generation | Ollama; default model `llama3.1:8b` | Paper analysis and review section generation |
| Embeddings | `BAAI/bge-m3` through SentenceTransformers | Local query and document embeddings |
| Topics | BERTopic; TF-IDF/KMeans fallback | Topic/theme analysis |
| Graph analytics | NetworkX, PyVis | Centrality/community analysis and HTML graph visualization |
| Exports | python-docx, ReportLab | DOCX and PDF report creation |

The BGE-M3 model is obtained by SentenceTransformers on first use and may require a Hugging Face download. Ollama models must be pulled separately. No cloud LLM provider is configured. OpenAlex/arXiv requests do not require API keys in the current clients.

## Repository layout

```text
.
├── services/
│   ├── api/
│   │   ├── application/       # DTOs and use cases
│   │   ├── domain/            # Entities and repository/service interfaces
│   │   ├── infrastructure/    # Databases, models, parsers, clients, exporters
│   │   └── presentation/      # FastAPI routers, middleware, exception handling
│   ├── dashboard/             # Streamlit app and pages
│   └── worker/                # Celery app and background tasks
├── shared/                    # Settings, logging, errors, utilities, events
├── tests/
│   ├── unit/
│   └── integration/
├── scripts/                   # Import smoke test and source inspection helpers
├── docs/
│   ├── adr/                   # Architecture decision records
│   ├── API.md
│   ├── ARCHITECTURE.md
│   └── DEPLOYMENT.md
├── data/                      # Local runtime state; not a bundled research corpus
├── exports/                   # Generated documents (local/runtime)
├── docker-compose.yml
├── docker-compose.prod.yml
└── pyproject.toml
```

The code is arranged in clean-architecture-style layers, although some application use cases directly import infrastructure classes. It is not a multi-agent system: Celery tasks are asynchronous workers, not autonomous AI agents.

## Requirements and installation

### Prerequisites

- Python 3.11.
- Docker Engine and Docker Compose v2 for the containerized stack.
- Sufficient disk, memory, and CPU for ChromaDB, BGE-M3, and the selected Ollama model. Model requirements depend on the model and quantization; no fixed performance benchmark is provided.

### Containerized setup (PowerShell)

```powershell
Copy-Item .env.example .env
# Edit .env and replace each credential placeholder with a private value.
docker compose up --build -d
docker compose exec ollama ollama pull llama3.1:8b
docker compose ps
```

The Compose services share the uploaded-PDF and export paths between API and worker containers. ChromaDB `1.5.9` is available on host port `8001` and to the app containers at `chromadb:8000`; the API uses host port `8000`, and the dashboard uses `8501`.

Open:

- Dashboard: <http://localhost:8501>
- API root: <http://localhost:8000/api/v1>
- OpenAPI UI: <http://localhost:8000/api/v1/docs>

Useful service logs:

```powershell
docker compose logs -f api worker
docker compose logs -f ollama
```

The deployment assumes the development `.env` values for external service URLs are for local processes. Compose supplies the appropriate service DNS names inside containers.

### Local Python setup

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev,dashboard,ai,export]"
Copy-Item .env.example .env
```

Edit `.env` for your local PostgreSQL, Redis, Neo4j, GROBID, and Ollama addresses. To use the ChromaDB service in Compose from a local process, set `CHROMA_HOST=localhost` and `CHROMA_PORT=8001`; otherwise, leave `CHROMA_HOST` empty to use the persistent local directory. Start the local API with:

```powershell
.\.venv\Scripts\python.exe -m uvicorn services.api.main:app --reload --host 0.0.0.0 --port 8000
```

Start the dashboard in another terminal with:

```powershell
$env:API_BASE_URL = "http://localhost:8000/api/v1"
.\.venv\Scripts\streamlit.exe run services/dashboard/app.py --server.port 8501
```

## Configuration

`.env.example` documents the application settings. Copy it to `.env` and keep `.env` private. The application requires `SECRET_KEY`, `DATABASE_URL`, `REDIS_URL`, `NEO4J_URI`, `NEO4J_PASSWORD`, `CHROMA_DB_DIR`, `GROBID_URL`, and `OLLAMA_URL`. `NEO4J_USER` defaults to `neo4j`.

| Variable | Purpose |
| --- | --- |
| `APP_ENV`, `APP_DEBUG`, `APP_HOST`, `APP_PORT`, `LOG_LEVEL` | API/runtime settings |
| `SECRET_KEY` | Required application secret; use a private random value |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Compose PostgreSQL container setup |
| `DATABASE_URL` | PostgreSQL connection URL for local processes |
| `REDIS_URL` | Redis broker/result backend |
| `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD` | Neo4j connection |
| `CHROMA_DB_DIR` | Persistent local Chroma directory |
| `CHROMA_HOST`, `CHROMA_PORT` | Optional Chroma HTTP connection; an unset or empty host selects local persistence |
| `CHROMA_COLLECTION_NAME` | Chroma collection (default `papers`) |
| `GROBID_URL` | GROBID service URL |
| `OLLAMA_URL`, `OLLAMA_MODEL` | Ollama endpoint and model (default `llama3.1:8b`) |
| `BERTOPIC_MODEL_DIR` | Local topic-model state directory |
| `EXPORT_DIR` | Generated PDF/DOCX output directory |
| `API_BASE_URL` | Dashboard-to-API URL; Compose sets its internal URL |

Do not put real keys, credentials, or private papers in the repository. OpenAlex and arXiv clients currently use public endpoints without credentials.

## Ingestion, retrieval, and analysis

### Ingestion and metadata

- **PDF upload:** accepted at `POST /api/v1/papers/upload`; the API writes the PDF to a temporary path, then the worker parses it using GROBID with PyMuPDF fallback.
- **OpenAlex:** `POST /api/v1/papers/fetch/openalex` accepts a query or DOI and currently stores metadata, not a downloaded full-text PDF.
- **arXiv:** `POST /api/v1/papers/fetch/arxiv` accepts a query or arXiv identifier and currently stores feed metadata, not paper full text.
- Tasks report status through `GET /api/v1/jobs/{job_id}`.

The current PDF parser extracts title, abstract, publication metadata, and body text but does not fill authors or references in the `Paper` entity. The catalog clients likewise leave `full_text` empty. As a result, embedding and downstream analyses that require full text may not run for catalog-only records.

### Search and review generation

Search routes are `POST /api/v1/search/semantic`, `/keyword`, and `/hybrid`. Semantic search embeds the query with BGE-M3 and queries ChromaDB; keyword search queries paper metadata; hybrid search combines their scores.

Review generation is requested through `POST /api/v1/reviews/generate`; the worker retrieves relevant chunks and available context, asks the configured Ollama model to draft each requested section, and submits the draft to a prompt-based consistency/citation check. If the check reports issues, affected sections are regenerated. This is a prompt workflow, not an independent evaluator or a guarantee of factual/citation accuracy. Completed documents are written to `EXPORT_DIR` and can be fetched at `/api/v1/exports/{review_id}/docx` and `/pdf`.

### Topic and citation analysis

- Topic discovery uses BERTopic for larger corpora when it works. For corpora under ten texts, or when BERTopic fails, the service uses scikit-learn TF-IDF plus KMeans.
- Citation endpoints expose graph traversal and NetworkX metrics, but useful citation results depend on actual citation edges being present.
- `/api/v1/analysis/gaps` currently returns hard-coded example `ResearchGap` objects. It does not run corpus analysis.
- `ExtractMetadataUseCase` and `DetectGapsUseCase` exist in the source but are not wired into API routes or worker tasks.

## API and storage

The API exposes paper ingestion/list/detail/delete and analysis endpoints, semantic/keyword/hybrid search, trend/theme/citation analysis, reviews, job status, and document downloads. The interactive OpenAPI page is available at `/api/v1/docs` when running. See [the API reference](docs/API.md) for additional endpoint detail.

PostgreSQL repository code creates tables for papers, paper analyses, reviews, and research gaps; author repositories manage authors and paper-author links; topic discovery creates `themes` and `paper_themes`. There are no formal schema migration files in the project. Neo4j stores graph nodes/edges, while ChromaDB stores chunk text and embeddings. Tests use the repository's SQLite fallback in an isolated temporary directory.

## Outputs, evaluation, and screenshots

PDF and DOCX reviews are generated under `exports/` by default (or `EXPORT_DIR`). No research papers, notebooks, model checkpoints, screenshots, benchmark results, or evaluation metrics are bundled with this checkout. The repository therefore makes no performance or research-quality claims.

## Future improvements

The following are possible follow-up tasks, not implemented features: acquire full text from supported sources, extract and persist author/reference metadata from PDFs, connect the existing metadata and gap-analysis use cases, add schema migrations and API access control, and evaluate generated reviews against a documented research-quality protocol.

## Validation

Run the unit tests:

```powershell
.\.venv\Scripts\python.exe -m pytest tests\unit -q
```

Run the integration tests (their SQLite database is created in a temporary directory):

```powershell
.\.venv\Scripts\python.exe -m pytest tests\integration -q
```

Run the import smoke check:

```powershell
.\.venv\Scripts\python.exe scripts\smoke_imports.py
```

Integration tests mock external services; passing them does not validate live PostgreSQL, Neo4j, ChromaDB, Ollama, GROBID, OpenAlex, or arXiv behavior.

## Known limitations

- OpenAlex and arXiv retrieve metadata, not full-text papers. Their records have no full text for the embedding pipeline.
- PDF parsing does not currently populate author/reference information into the `Paper` entity; citation extraction and graph population are consequently incomplete.
- `/api/v1/analysis/gaps` returns hard-coded example gaps.
- `ExtractMetadataUseCase` and `DetectGapsUseCase` are not connected to the API task flow.
- Review generation may proceed with missing retrieval context and relies on generated text plus prompt-based quality checks; verify claims and citations against original sources.
- Some layers directly depend on infrastructure modules; there are no formal DB migrations, authentication, authorization, or production hardening controls.
- Docker Compose starts single-node backing services; resource usage and model download/runtime requirements vary by machine.
- The repository's `docker-compose.prod.yml` is a resource-configured Compose variant, not a complete hardened production deployment (for example, it does not configure a reverse proxy or TLS).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Please keep changes scoped, add or adjust focused tests, and do not commit local data, `.env`, model caches, or generated exports.

## Architecture and deployment references

- [Architecture details](docs/ARCHITECTURE.md)
- [API reference](docs/API.md)
- [Deployment notes](docs/DEPLOYMENT.md)
- [Architecture decision records](docs/adr/)

There is no `LICENSE` file in this repository. No license is asserted here.

## Acknowledgements and references

This project integrates open-source tools and public research metadata services. See the respective upstream documentation and model page for their licenses, terms, and citation requirements:

- [FastAPI](https://fastapi.tiangolo.com/), [Streamlit](https://docs.streamlit.io/), and [Celery](https://docs.celeryq.dev/)
- [OpenAlex API](https://docs.openalex.org/) and [arXiv API](https://info.arxiv.org/help/api/index.html)
- [GROBID](https://grobid.readthedocs.io/) and [Ollama](https://ollama.com/)
- [BAAI/bge-m3 model](https://huggingface.co/BAAI/bge-m3) and [BERTopic](https://maartengr.github.io/BERTopic/)
- [ChromaDB](https://docs.trychroma.com/) and [Neo4j](https://neo4j.com/docs/)
