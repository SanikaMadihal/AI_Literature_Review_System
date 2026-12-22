# Architecture

## Components

The repository separates the application into API, dashboard, and worker processes. The API is FastAPI; the browser UI is Streamlit; long-running ingestion, embedding, analysis, review, and export work is dispatched through Celery using Redis.

```mermaid
flowchart LR
    User[User] --> Dashboard[Streamlit dashboard]
    Dashboard --> API[FastAPI]
    API --> Postgres[(PostgreSQL)]
    API --> Chroma[(ChromaDB)]
    API --> Neo4j[(Neo4j)]
    API --> Redis[(Redis)]
    Redis --> Worker[Celery worker]
    Worker --> PDF[PDF upload]
    PDF --> GROBID[GROBID]
    GROBID -. fallback .-> MuPDF[PyMuPDF]
    Worker --> Catalogs[OpenAlex / arXiv]
    Worker --> Postgres
    Worker --> Chroma
    Worker --> Neo4j
    Worker --> Embeddings[BGE-M3 / SentenceTransformers]
    Worker --> LLM[Ollama]
    Worker --> Export[PDF / DOCX]
```

In Compose, API and worker connect to ChromaDB 1.5.9 over HTTP and share upload, export, and BERTopic state volumes. Outside Compose, `ChromaVectorRepository` uses a local persistent Chroma directory unless `CHROMA_HOST` is set. PostgreSQL, Redis, Neo4j, GROBID, and Ollama addresses are configured through `shared.config.Settings`.

## Code organization

- `services/api/domain`: Pydantic domain entities and repository/service interfaces.
- `services/api/application`: DTOs and use cases.
- `services/api/infrastructure`: PostgreSQL/Neo4j/Chroma repositories, GROBID/PyMuPDF parsers, OpenAlex/arXiv clients, model integrations, analytics, and exporters.
- `services/api/presentation`: FastAPI routes, middleware, and exception handlers.
- `services/worker`: Celery app and task orchestration.
- `services/dashboard`: Streamlit app, pages, and API client.
- `shared`: configuration, logging, errors, retry, events, and general utilities.
- `tests`: unit and integration tests; integration test storage is isolated in a temporary directory.

The directory layout follows clean-architecture conventions, but some use cases import concrete infrastructure classes directly. There are no separate autonomous agents; Celery tasks are asynchronous jobs.

## Data flow

1. The API receives PDF, OpenAlex, or arXiv ingestion requests and queues work in Celery.
2. PDF uploads are parsed by GROBID with PyMuPDF fallback. Catalog clients retrieve bibliographic metadata only.
3. The worker persists a paper to PostgreSQL and dispatches embedding, graph, and LLM analysis tasks.
4. Text chunks are embedded by BGE-M3 and stored in ChromaDB. Graph records are sent to Neo4j when relevant IDs exist.
5. Review generation retrieves available chunks and other stored context, prompts Ollama for requested sections, checks the draft with a second prompt, persists the result, and schedules PDF/DOCX generation.

This is the intended/configured flow, subject to limitations below. In particular, catalog records currently have no full text, and PDF parsing does not populate authors or references into `Paper`; citation edges may therefore be absent.

## AI and analysis components

- Ollama uses `OLLAMA_MODEL` (default `llama3.1:8b`) for paper analysis and review text generation.
- SentenceTransformers loads `BAAI/bge-m3` for local document/query embeddings.
- Topic discovery uses BERTopic when the corpus has at least ten texts and model execution succeeds. The fallback uses scikit-learn TF-IDF and KMeans.
- NetworkX computes graph metrics; PyVis renders the graph.
- `/api/v1/analysis/gaps` returns static example gap objects. The separate `DetectGapsUseCase` is not wired to that endpoint. `ExtractMetadataUseCase` is likewise not part of the API/worker flow.

## Persistence

PostgreSQL tables are created by repository code for papers, analyses, reviews, research gaps, authors, and paper-author links. Topic discovery creates `themes` and `paper_themes`. No database migration system is present. ChromaDB stores chunk text and vectors; Neo4j stores graph nodes and relationships. Compose volumes retain the service data and share required file paths between app containers.

`data/chromadb/`, `data/bertopic/`, `exports/`, `.env`, SQLite test DBs, and caches are local runtime state and are excluded from version control. There is no bundled paper corpus or model checkpoint.

## Runtime endpoints

- FastAPI: host port `8000`, OpenAPI UI at `/api/v1/docs`.
- Streamlit: host port `8501`.
- ChromaDB HTTP: host port `8001`, app network port `8000`.
- PostgreSQL, Redis, Neo4j, GROBID, and Ollama use their standard local development ports as defined in Compose.

The production Compose file adds resource limits but is not, by itself, a hardened production deployment; configure authentication, network restrictions, secrets management, backups, and TLS at the deployment boundary.
